"""Train, resume, evaluate and restore AFIT from independently produced data."""
import math
import os
from pathlib import Path
from random import seed
from time import perf_counter

import torch
from torch.nn.utils.rnn import pad_sequence
from torch.utils.data import DataLoader, Dataset

from cfqg.action_outcomes import read_jsonl
from cfqg.utils import digest, read_json, write_json, write_jsonl

from .afit import (AFIT, ActionScorer, EmbeddingCache, action_meta, action_texts, family_text,
                   make_encoder, model_kwargs, pointwise_loss)
from .contracts import DATA_CONTRACTS
from .data import PARTITIONS, source_hash, validate_sample
from .outputs import csv_rows, report


class ActionDataset(Dataset):
    def __init__(self, path, cache):
        rows = read_jsonl(path)
        if not rows or any(not validate_sample(row) for row in rows):
            raise ValueError(f"Expected reliably labeled examples at {path}")
        self.rows, self.cache = rows, cache
        self.texts = [(action_texts(r["claim"], r["action"]),
                       [family_text(f) for f in r["families_before"]]) for r in rows]
        cache.prime(t for parts in self.texts for items in parts for t in items)

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        row = self.rows[i]
        action, families = self.texts[i]
        return (self.cache.get(action)[None], self.cache.get(families),
                torch.tensor([action_meta(row["action"])], dtype=torch.float32),
                float(row["labels"]["new_family"]), torch.tensor(row["labels"]["overlap"], dtype=torch.float32),
                row["sample_id"])


def collate_actions(batch):
    actions, families, metas, novel, overlap, ids = zip(*batch, strict=True)
    padded = pad_sequence(families, batch_first=True)
    size = torch.tensor([f.size(0) for f in families])
    mask = torch.arange(padded.size(1))[None, :] < size[:, None]
    return (torch.stack(actions), padded, torch.stack(metas), mask,
            torch.tensor(novel)[:, None], pad_sequence(overlap, batch_first=True, padding_value=math.nan)[:, None],
            list(ids))


def binary_metrics(probs, labels, bins=10):
    if not labels:
        return {"count": 0, "positive_rate": None, "auroc": None, "auprc": None,
                "brier": None, "ece": None, "f1": None}
    n, pos = len(labels), sum(labels)
    ranked = sorted(zip(probs, labels), reverse=True)
    tp = fp = 0
    auc, ap = 0.0, 0.0
    at = 0
    while at < n:
        stop = at + 1
        while stop < n and ranked[stop][0] == ranked[at][0]:
            stop += 1
        true = sum(y for _, y in ranked[at:stop])
        false = stop-at-true
        auc += false * (tp + true/2)
        tp, fp = tp+true, fp+false
        ap += true * tp / (tp+fp)
        at = stop
    correct = sum(p >= 0.5 and y == 1 for p, y in zip(probs, labels, strict=True))
    opt = sum(p >= 0.5 for p in probs)
    bucket = [[] for _ in range(bins)]
    for p, y in zip(probs, labels, strict=True):
        bucket[min(int(p*bins), bins-1)].append((p, y))
    return {"count": n, "positive_rate": pos/n,
            "auroc": auc/(pos*(n-pos)) if 0 < pos < n else None,
            "auprc": ap/pos if pos else None, "brier": sum((p-y)**2 for p, y in ranked)/n,
            "ece": sum(abs(sum(p-y for p, y in b)) for b in bucket)/n,
            "f1": 2*correct/(opt+pos) if opt+pos else 0.0}


def run_epoch(model, loader, device, weight, optimizer=None):
    training = optimizer is not None
    model.train(training)
    main_total = overlap_total = 0.0
    count = overlap_actions = 0
    primary_p, primary_y, aux_p, aux_y, aux_f1, predictions = [], [], [], [], [], []
    for batch in loader:
        action, family, meta, mask, y, m = [x.to(device) for x in batch[:-1]]
        with torch.set_grad_enabled(training):
            out = model(action, family, meta, mask)
            loss, main, aux = pointwise_loss(out, y, m, torch.ones_like(y, dtype=torch.bool), weight)
            if training:
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                optimizer.step()
        p, f = out.novelty.detach().sigmoid().cpu(), out.overlap.detach().sigmoid().cpu()
        current_count = len(y)
        current_aux = int(mask.any(dim=-1).sum())
        main_total += float(main.detach()) * current_count
        overlap_total += float(aux.detach()) * current_aux
        count, overlap_actions = count+current_count, overlap_actions+current_aux
        for i, sid in enumerate(batch[-1]):
            probability, target = float(p[i, 0]), int(y[i, 0])
            scores = f[i, 0, mask[i].cpu()].tolist()
            labels = m[i, 0, mask[i]].int().tolist()
            primary_p.append(probability)
            primary_y.append(target)
            aux_p.extend(scores)
            aux_y.extend(labels)
            if labels:
                aux_f1.append(binary_metrics(scores, labels)["f1"])
            if not training:
                predictions.append({"sample_id": sid, "novelty_probability": probability, "label": target,
                                    "overlap_probabilities": scores, "overlap_labels": labels})
    main = main_total / count
    aux = overlap_total / max(1, overlap_actions)
    metrics = {"loss": main+weight*aux, "novelty_loss": main, "overlap_loss": aux,
               "novelty": binary_metrics(primary_p, primary_y),
               "overlap": {**binary_metrics(aux_p, aux_y), "macro_action_f1":
                           sum(aux_f1)/len(aux_f1) if aux_f1 else None}}
    return metrics, predictions


def seed_all(value):
    seed(value)
    torch.manual_seed(value)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(value)


def atomic_checkpoint(path, data):
    temp = path.with_suffix(".tmp")
    torch.save(data, temp)
    os.replace(temp, path)


def read_checkpoint(path, device):
    return torch.load(path, map_location=device, weights_only=True)


def load_data_manifest(settings, dataset, mock, *, saved_pilot=False):
    manifest = read_json(dataset / "dataset_manifest.json")
    mode = "mock" if mock else "real"
    if manifest["mode"] != mode:
        raise ValueError("Data mode differs from the selected config")
    if saved_pilot and manifest.get("purpose") != "pilot_development":
        raise ValueError("--saved-pilot requires a dataset marked pilot_development")
    if not saved_pilot and manifest["environment_version"] != settings.environment(mock):
        raise ValueError("Data mode or environment differs from the selected config")
    if manifest.get("data_contracts") != DATA_CONTRACTS or set(manifest["split_sha256"]) != set(PARTITIONS):
        raise ValueError("Incompatible dataset contracts or incomplete split hashes")
    for split, expected in manifest["split_sha256"].items():
        path = dataset / f"{split}.jsonl"
        if source_hash(path) != expected:
            raise ValueError(f"Dataset partition hash mismatch: {split}")
        if saved_pilot:
            rows = read_jsonl(path)
            if not rows or any(row.get("mode") != mode or
                               row.get("environment_version") != manifest["environment_version"] or
                               not validate_sample(row) for row in rows):
                raise ValueError(f"Saved pilot partition contains mixed environments or invalid samples: {split}")
    return manifest


def training_loop(settings, dataset, output, mock, resume=False, *, saved_pilot=False):
    timer = perf_counter()
    data = load_data_manifest(settings, dataset, mock, saved_pilot=saved_pilot)
    cfg = settings.data["train"]
    device = torch.device(settings.data["assets"]["device"])
    value = settings.data["seed"]
    seed_all(value)
    print(f"[AFIT] 数据集 {dataset.name} 已校验，正在准备本地文本编码，设备 {device}。", flush=True)
    encoder = make_encoder(settings, mock)
    cache = EmbeddingCache(encoder)
    train = ActionDataset(dataset / "train.jsonl", cache)
    val = ActionDataset(dataset / "validation.jsonl", cache)
    print(f"[AFIT] 训练 {len(train)} 条，验证 {len(val)} 条，最多 {cfg['epochs']} 轮。", flush=True)
    generator = torch.Generator().manual_seed(value)
    loader = DataLoader(train, batch_size=cfg["batch_size"], shuffle=True,
                        generator=generator, collate_fn=collate_actions)
    val_loader = DataLoader(val, batch_size=cfg["batch_size"], collate_fn=collate_actions)
    kwargs = model_kwargs(settings, encoder)
    model = AFIT(**kwargs).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg["lr"], weight_decay=cfg["weight_decay"])
    lr = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=cfg["epochs"])
    control = {"architecture": kwargs, "encoder": encoder.identity, "mode": data["mode"],
               "environment_version": data["environment_version"], "dataset_version": data["version"],
               "data_contracts": data["data_contracts"],
               "dataset_manifest_sha256": source_hash(dataset / "dataset_manifest.json"),
               "config": cfg, "seed": value, "code": settings.code}
    if saved_pilot:
        control["saved_pilot"] = True
    start, best, stale, history = 0, math.inf, 0, []
    if resume:
        saved = read_checkpoint(output / "last.pt", device)
        if saved["control"] != control:
            raise ValueError("Resume requires unchanged configuration, source and data")
        model.load_state_dict(saved["model"])
        opt.load_state_dict(saved["optimizer"])
        lr.load_state_dict(saved["scheduler"])
        generator.set_state(saved["loader_rng"].cpu())
        torch.set_rng_state(saved["cpu_rng"].cpu())
        if device.type == "cuda":
            torch.cuda.set_rng_state_all([x.cpu() for x in saved["cuda_rng"]])
        start, best, stale, history = saved["epoch"], saved["best"], saved["stale"], saved["history"]
    write_json(output / "training_manifest.json", control)
    for epoch in range(start, cfg["epochs"]):
        if stale >= cfg["patience"]:
            break
        t = perf_counter()
        train_metrics, _ = run_epoch(model, loader, device, cfg["overlap_weight"], opt)
        val_metrics, _ = run_epoch(model, val_loader, device, cfg["overlap_weight"])
        history.append({"epoch": epoch+1, "lr": opt.param_groups[0]["lr"],
                        "train": train_metrics, "validation": val_metrics,
                        "elapsed_seconds": perf_counter()-t})
        if not math.isfinite(val_metrics["loss"]):
            raise ValueError("Non-finite validation loss")
        improved = val_metrics["loss"] < best
        best, stale = (val_metrics["loss"], 0) if improved else (best, stale+1)
        lr.step()
        saved = {"control": control, "model": model.state_dict(), "optimizer": opt.state_dict(),
                 "scheduler": lr.state_dict(), "epoch": epoch+1, "best": best, "stale": stale,
                 "history": history, "loader_rng": generator.get_state(), "cpu_rng": torch.get_rng_state(),
                 "cuda_rng": torch.cuda.get_rng_state_all() if device.type == "cuda" else []}
        if improved:
            atomic_checkpoint(output / "best.pt", saved)
        atomic_checkpoint(output / "last.pt", saved)
        write_jsonl(output / "training_log.jsonl", history)
        print(f"[AFIT] 第 {epoch+1}/{cfg['epochs']} 轮，训练损失 {train_metrics['loss']:.4f}，"
              f"验证损失 {val_metrics['loss']:.4f}，" + ("已更新 best.pt" if improved else "已保存 last.pt"),
              flush=True)
    write_jsonl(output / "training_log.jsonl", history)
    summary = {"mode": data["mode"], "epochs": len(history), "best_validation_loss": best,
               "elapsed_seconds": perf_counter()-timer}
    write_json(output / "training_summary.json", summary)
    report(output / "training_summary.md", "AFIT training", summary)
    print(f"[AFIT] 训练完成，最佳 checkpoint：{output / 'best.pt'}", flush=True)
    return summary


def _restore_model(path, settings, encoder, mock, expected_environment):
    device = torch.device(settings.data["assets"]["device"])
    saved = read_checkpoint(path, device)
    control = saved["control"]
    if (control["encoder"] != encoder.identity or control["mode"] != ("mock" if mock else "real") or
            control["environment_version"] != expected_environment or
            control.get("data_contracts") != DATA_CONTRACTS):
        raise ValueError("Checkpoint mode, encoder, semantic environment or data contracts mismatch")
    if control["architecture"]["embedding_dim"] != encoder.dim:
        raise ValueError("Checkpoint embedding dimension mismatch")
    model = AFIT(**control["architecture"]).to(device)
    model.load_state_dict(saved["model"])
    return model, control


def restore_model(path, settings, encoder, mock):
    return _restore_model(path, settings, encoder, mock, settings.environment(mock))


def restore_dataset_model(path, settings, encoder, mock, dataset, *, saved_pilot=False):
    """Restore for offline use with an integrity-checked frozen dataset."""
    data = load_data_manifest(settings, dataset, mock, saved_pilot=saved_pilot)
    model, control = _restore_model(path, settings, encoder, mock, data["environment_version"])
    if control["dataset_manifest_sha256"] != source_hash(dataset / "dataset_manifest.json"):
        raise ValueError("Checkpoint and requested split must use the same frozen dataset manifest")
    return model, control, data


def make_scorer(settings, mock):
    encoder = make_encoder(settings, mock)
    if mock:
        # An untrained synthetic model exercises the complete batched inference path.
        seed_all(settings.data["seed"])
        model = AFIT(**model_kwargs(settings, encoder))
        identity = {"kind": "synthetic_untrained", "seed": settings.data["seed"], "encoder": encoder.identity}
    else:
        checkpoint = settings.resolve(settings.data["assets"]["checkpoint"])
        model, control = restore_model(checkpoint, settings, encoder, mock)
        identity = {"kind": "afit_checkpoint", "sha256": source_hash(checkpoint), "training": control}
    scorer = ActionScorer(model, encoder, settings.data["afit"]["score_chunk_size"])
    scorer.identity = identity
    return scorer


def evaluate_model(settings, dataset, checkpoint, split, output, mock, *, saved_pilot=False):
    encoder = make_encoder(settings, mock)
    model, control, data = restore_dataset_model(checkpoint, settings, encoder, mock, dataset,
                                                 saved_pilot=saved_pilot)
    print(f"[AFIT] 数据集 {dataset.name} 已校验，开始本地评价 {split} 集。", flush=True)
    rows = ActionDataset(dataset / f"{split}.jsonl", EmbeddingCache(encoder))
    loader = DataLoader(rows, batch_size=settings.data["train"]["batch_size"], collate_fn=collate_actions)
    scores, predictions = run_epoch(model, loader, next(model.parameters()).device,
                                    control["config"]["overlap_weight"])
    for row, prediction in zip(rows.rows, predictions, strict=True):
        prediction.update(relation=row["action"]["relation"], depth=row["action"]["atomic_depth"],
                          source_dataset=row["source_dataset"])
    breakdown = {}
    for field in ("relation", "depth", "source_dataset"):
        for value in {p[field] for p in predictions}:
            group = [p for p in predictions if p[field] == value]
            breakdown.setdefault(field, {})[str(value)] = binary_metrics(
                [p["novelty_probability"] for p in group], [p["label"] for p in group])
    summary = {"split": split, "purpose": data["purpose"], "mode": data["mode"],
               "metrics": scores, "breakdown": breakdown, "checkpoint_sha256": source_hash(checkpoint),
               "seed": control["seed"], "environment_version": data["environment_version"]}
    write_json(output / "evaluation.json", summary)
    write_jsonl(output / "predictions.jsonl", predictions)
    csv_rows(output / "predictions.csv", predictions)
    report(output / "evaluation.md", "AFIT evaluation", {k: v for k, v in summary.items() if k != "breakdown"})
    print(f"[AFIT] 评价完成，共输出 {len(predictions)} 条预测。报告：{output / 'evaluation.json'}", flush=True)
    return summary
