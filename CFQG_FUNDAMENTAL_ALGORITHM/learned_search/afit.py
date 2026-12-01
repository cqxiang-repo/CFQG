"""Pointwise Action–Family Interaction Transformer."""
from dataclasses import dataclass
from hashlib import sha256
import json
from math import sqrt
from time import perf_counter

import torch
from torch import nn
from torch.nn import functional as F

from .config import require_asset


@dataclass
class Prediction:
    novelty: torch.Tensor
    overlap: torch.Tensor
    family_mask: torch.Tensor


class AFIT(nn.Module):
    def __init__(self, embedding_dim, hidden=128, heads=4, ffn=256, head_width=128, dropout=0.1):
        super().__init__()
        self.action_fields = nn.ModuleList(nn.Linear(embedding_dim, hidden) for _ in range(4))
        self.field_embedding = nn.Parameter(torch.randn(4, hidden) * 0.02)
        self.action_token = nn.Parameter(torch.randn(hidden) * 0.02)
        self.action_fusion = nn.TransformerEncoderLayer(hidden, heads, ffn, dropout,
                                                        activation="gelu", batch_first=True)
        self.meta_projection = nn.Linear(2, hidden)
        self.action_norm = nn.LayerNorm(hidden)
        self.family_encoder = nn.Sequential(nn.Linear(embedding_dim, hidden), nn.LayerNorm(hidden))
        self.empty_family = nn.Parameter(torch.randn(hidden) * 0.02)
        self.cross = nn.MultiheadAttention(hidden, heads, dropout=dropout, batch_first=True)
        self.cross_norm = nn.LayerNorm(hidden)
        self.cross_ffn = nn.Sequential(nn.Linear(hidden, ffn), nn.GELU(), nn.Dropout(dropout),
                                       nn.Linear(ffn, hidden))
        self.output_norm = nn.LayerNorm(hidden)
        self.overlap_head = nn.Sequential(nn.Linear(4 * hidden, head_width), nn.GELU(),
                                          nn.Dropout(dropout), nn.Linear(head_width, 1))
        self.novel_head = nn.Sequential(nn.Linear(2 * hidden + 4, head_width), nn.GELU(),
                                        nn.Dropout(dropout), nn.Linear(head_width, 1))

    def encode_actions(self, blocks, meta):
        b, n, fields, _ = blocks.shape
        if fields != 4 or meta.shape != (b, n, 2):
            raise ValueError("Expected four action fields and two numeric features")
        inputs = torch.stack([layer(blocks[:, :, i]) for i, layer in enumerate(self.action_fields)], dim=2)
        direction = inputs + self.field_embedding
        token = self.action_token.expand(b, n, 1, -1)
        sequence = torch.cat((token, direction), dim=2).flatten(0, 1)
        fused = self.action_fusion(sequence)[:, 0].unflatten(0, (b, n))
        return self.action_norm(fused + self.meta_projection(meta))

    def forward(self, action_tokens, families, meta, family_mask, *, projected=False):
        a = self.encode_actions(action_tokens, meta)
        if family_mask.dtype != torch.bool or families.shape[:2] != family_mask.shape:
            raise ValueError("Expected boolean family mask aligned with families")
        inputs = families.masked_fill(~family_mask[..., None], 0)
        f = inputs if projected else self.family_encoder(inputs)
        f = f.masked_fill(~family_mask[..., None], 0)
        empty = ~family_mask.any(dim=1, keepdim=True)
        b, n, d = a.shape
        m = f.size(1)
        keys = torch.cat((f, self.empty_family.expand(b, 1, d)), dim=1)
        key_mask = ~torch.cat((family_mask, empty), dim=1)
        interaction, _ = self.cross(a, keys, keys, key_padding_mask=key_mask, need_weights=False)
        h = self.cross_norm(a + interaction)
        h = self.output_norm(h + self.cross_ffn(h))
        pair_a = a.unsqueeze(2).expand(-1, -1, m, -1)
        pair_f = f.unsqueeze(1).expand(-1, n, -1, -1)
        pair = torch.cat((pair_a, pair_f, pair_a * pair_f, (pair_a - pair_f).abs()), dim=-1)
        overlap_logits = self.overlap_head(pair).squeeze(-1).masked_fill(~family_mask[:, None], 0)
        overlap = overlap_logits.sigmoid().masked_fill(~family_mask[:, None], 0)
        padded = F.pad(overlap, (0, 1))
        count = family_mask.sum(dim=-1, keepdim=True)
        metrics = torch.stack((padded.amax(dim=-1), padded.sum(dim=-1) / count.clamp_min(1),
                               count.log1p().expand(-1, n),
                               empty.to(a.dtype).expand(-1, n)), dim=-1)
        novel_logits = self.novel_head(torch.cat((a, h, metrics), dim=-1)).squeeze(-1)
        return Prediction(novel_logits, overlap_logits, family_mask)


def pointwise_loss(prediction, novelty_labels, overlap_labels, action_mask, overlap_weight):
    action = action_mask & torch.isfinite(novelty_labels)
    label = novelty_labels.masked_fill(~action, 0)
    novel = F.binary_cross_entropy_with_logits(prediction.novelty, label, reduction="none")
    novel = novel.masked_fill(~action, 0).sum() / action.sum().clamp_min(1)
    mask = prediction.family_mask[:, None] & action[..., None] & torch.isfinite(overlap_labels)
    overlaps = F.binary_cross_entropy_with_logits(prediction.overlap,
                                                 overlap_labels.masked_fill(~mask, 0), reduction="none")
    count = mask.sum(dim=-1)
    per_action = overlaps.masked_fill(~mask, 0).sum(dim=-1) / count.clamp_min(1)
    overlap = per_action.sum() / (count > 0).sum().clamp_min(1)
    return novel + overlap_weight * overlap, novel, overlap


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def action_texts(claim, action):
    node = json_text({k: action[k] for k in ("node", "kind", "roles", "source")})
    path = "ROOT" if len(action["path"]) == 1 else json_text([
        {k: value for k, value in part.items() if k != "node_id"} for part in action["path"]])
    return claim, node, json_text(action["relation_definition"]), path


def family_text(family):
    return json_text({k: family[k] for k in ("canonical_target", "episode_scope", "probe_mode", "condition")})


def action_meta(action):
    return (action["atomic_depth"] / action["depth_limit"], action["attempt_count"] / action["attempt_limit"])


class TextEncoder:
    """Frozen E5 with normalized, attention-masked mean pooling."""
    def __init__(self, settings):
        from transformers import AutoModel, AutoTokenizer

        cfg = settings.data["assets"]["encoder"]
        self.device = torch.device(settings.data["assets"]["device"])
        self.prefix, self.max_length, self.batch_size = cfg["prefix"], cfg["max_length"], cfg["batch_size"]
        path = require_asset(settings, "encoder")
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        self.model = AutoModel.from_pretrained(path, local_files_only=True).to(self.device).eval()
        self.model.requires_grad_(False)
        self.dim = self.model.config.hidden_size
        self.tokens = 0
        self.identity = {k: cfg[k] for k in ("repo", "revision", "prefix", "max_length")}

    @torch.inference_mode()
    def __call__(self, texts):
        result = []
        self.tokens = 0
        for chunk in range(0, len(texts), self.batch_size):
            inputs = self.tokenizer([self.prefix + s for s in texts[chunk:chunk+self.batch_size]],
                                    padding=True, truncation=True, max_length=self.max_length,
                                    return_tensors="pt").to(self.device)
            mask = inputs["attention_mask"]
            self.tokens += int(mask.sum())
            h = self.model(**inputs).last_hidden_state
            pooled = (h * mask.unsqueeze(-1)).sum(dim=1) / mask.sum(dim=1, keepdim=True).clamp_min(1)
            result.append(F.normalize(pooled, dim=-1).cpu())
        return torch.cat(result)


class MockEncoder:
    def __init__(self, dim):
        self.dim, self.tokens = dim, 0
        self.identity = {"repo": "synthetic_hash_vectors", "dim": dim}

    def __call__(self, texts):
        self.tokens = 0
        rows = []
        for text in texts:
            generator = torch.Generator().manual_seed(int.from_bytes(sha256(text.encode()).digest()[:8], "little"))
            rows.append(torch.randn(self.dim, generator=generator))
        return F.normalize(torch.stack(rows), dim=-1)


class EmbeddingCache:
    def __init__(self, encoder):
        self.encoder = encoder
        self.vectors = {}
        self.trace = None

    def prime(self, texts):
        missing = list(dict.fromkeys(t for t in texts if t not in self.vectors))
        if missing:
            start = perf_counter()
            values = self.encoder(missing)
            if self.trace:
                self.trace.event("local_inference", stage="text_encoder", elapsed_seconds=perf_counter()-start,
                                 input_tokens=self.encoder.tokens, output_tokens=None, text_count=len(missing))
            self.vectors.update(zip(missing, values, strict=True))

    def get(self, texts):
        self.prime(texts)
        if not texts:
            return torch.empty((0, self.encoder.dim))
        return torch.stack([self.vectors[t] for t in texts])


def make_encoder(settings, mock):
    return MockEncoder(settings.data["afit"]["mock_embedding_dim"]) if mock else TextEncoder(settings)


def model_kwargs(settings, encoder):
    cfg = settings.data["afit"]
    return {"embedding_dim": encoder.dim, **{k: cfg[k] for k in
            ("hidden", "heads", "ffn", "head_width", "dropout")}}


class ActionScorer:
    def __init__(self, model, encoder, chunk_size):
        self.model = model.eval()
        self.cache = EmbeddingCache(encoder)
        self.projected_families = {}
        self.device = next(model.parameters()).device
        self.chunk_size, self.trace, self.identity = chunk_size, None, None

    @torch.inference_mode()
    def score(self, pool, claim, actions, families):
        if not pool:
            return []
        self.cache.trace = self.trace
        blocks = [t for a in actions for t in action_texts(claim, a)]
        texts = [family_text(f) for f in families]
        self.cache.prime(blocks + texts)
        encoded = self.cache.get(blocks).reshape(len(pool), 4, -1).to(self.device)
        start = perf_counter()
        missing = list(dict.fromkeys(t for t in texts if t not in self.projected_families))
        if missing:
            projected = self.model.family_encoder(self.cache.get(missing).to(self.device))
            self.projected_families.update(zip(missing, projected, strict=True))
        vectors = (torch.stack([self.projected_families[t] for t in texts]) if texts
                   else encoded.new_empty((0, self.model.empty_family.numel())))
        mask = torch.ones((1, len(families)), device=self.device, dtype=torch.bool)
        meta = torch.tensor([action_meta(a) for a in actions], device=self.device)
        directions = (F.normalize(encoded[:, 1:3], dim=-1).flatten(1) / sqrt(2)).tolist()
        scores = []
        for at in range(0, len(pool), self.chunk_size):
            end = at + self.chunk_size
            prediction = self.model(encoded[None, at:end], vectors[None], meta[None, at:end],
                                    mask, projected=True)
            for i, (novel, overlap) in enumerate(zip(prediction.novelty[0].sigmoid().tolist(),
                        prediction.overlap[0].sigmoid().tolist(), strict=True), at):
                scores.append({"action": list(pool[i]), "novelty": novel, "overlap": overlap,
                               "direction": directions[i]})
        if self.trace:
            self.trace.event("local_inference", stage="afit", elapsed_seconds=perf_counter()-start,
                             input_tokens=None, output_tokens=None, action_count=len(pool),
                             family_count=len(families))
        return scores
