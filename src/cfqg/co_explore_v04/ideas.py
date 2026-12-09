"""Small validated knowledge-direction ledger for the co-exploration mode."""
from copy import deepcopy
from typing import Annotated, Any, Literal

from pydantic import AliasChoices, Field, TypeAdapter, ValidationError

from .schema import Note, Strict, Text
from .semantic import text_key


Refs = Annotated[list[Note], Field(max_length=8)]
Conditions = Annotated[list[Note], Field(max_length=6)]


class NewIdea(Strict):
    op: Literal["add", "branch"]
    parent_idea_id: str | None = None
    hypothesis: Text
    need: Text
    source_refs: Annotated[list[Note], Field(min_length=1, max_length=8)]
    conditions: Conditions = Field(default_factory=list)


class Refine(Strict):
    op: Literal["refine"]
    idea_id: str
    new_need: Text
    source_refs: Refs = Field(default_factory=list)
    conditions: Conditions = Field(default_factory=list)


class Ready(Strict):
    op: Literal["ready"]
    idea_id: str
    knowledge: Text
    firsthand_access: Text
    verification: Text
    unconfirmed_prerequisites: Conditions
    source_refs: Refs = Field(default_factory=list)
    conditions: Conditions = Field(default_factory=list)


class Disposition(Strict):
    op: Literal["no_gain", "pause"]
    idea_id: str
    reason: Note


UPDATE = TypeAdapter(Annotated[NewIdea | Refine | Ready | Disposition, Field(discriminator="op")])


class Suggestion(Strict):
    anchor_ref: Note = Field(validation_alias=AliasChoices("anchor_ref", "node_id"))
    relation: Note
    idea_id: Note | None = None
    purpose: Note
    focus_text: Note | None = None
    assumptions: Conditions = Field(default_factory=list)


class Mention(Strict):
    source_ref: Note
    mention_text: Note
    entity_subkind: Note | None = None


class Lookup(Strict):
    ref: Note
    offset: Annotated[int, Field(ge=0)] = 0


class ReasoningReply(Strict):
    updates: Annotated[list[Any], Field(max_length=8)] = Field(default_factory=list)
    mentions: Annotated[list[Any], Field(max_length=4)] = Field(default_factory=list)
    next_action: Any = None
    lookup: Annotated[list[Any], Field(max_length=2)] = Field(default_factory=list)
    stop_reason: Note | None = None


def union(left, right):
    return list(dict.fromkeys([*left, *right]))


class IdeaPool:
    def __init__(self, limit):
        self.limit = limit
        self.items = {}
        self.sequence = 0
        self.exposed = {}

    def _id(self):
        self.sequence += 1
        return f"H{self.sequence}"

    def compact(self, limit):
        # Most recently touched live ideas first, plus one ready reminder.
        active = sorted((x for x in self.items.values() if x["status"] == "active"),
                        key=lambda x: x["updated"], reverse=True)
        ready = sorted((x for x in self.items.values() if x["status"] == "ready"),
                       key=lambda x: x["updated"], reverse=True)[:1]
        if len(active) > limit:
            recent = active[:limit - 1]
            rotating = min(active[limit - 1:], key=lambda x: self.exposed.get(x["id"], 0))
            active = [*recent, rotating]
        return [self.summary(x) for x in [*active, *ready]]

    def mark_exposed(self, ideas, round_no):
        for item in ideas:
            self.exposed[item["id"]] = round_no

    @staticmethod
    def summary(item):
        return {key: deepcopy(item[key]) for key in
                ("id", "hypothesis", "need", "status", "source_refs", "conditions")}

    def update(self, raw, *, visible, assumptions, round_no):
        try:
            draft = UPDATE.validate_python(raw)
            refs = getattr(draft, "source_refs", [])
            if any(ref not in visible for ref in refs):
                raise ValueError("source reference was not delivered or does not exist")
            inferred = assumptions(refs)
            if isinstance(draft, NewIdea):
                return self._new(draft, inferred, round_no)
            item = self.items.get(draft.idea_id)
            if item is None:
                raise ValueError("unknown idea")
            if draft.op == "no_gain":
                return dict(op=draft.op, idea_id=item["id"], status="logged", reason=draft.reason)
            if draft.op == "pause":
                if item["status"] == "ready":
                    raise ValueError("cannot pause a completed knowledge candidate")
                item.update(status="paused", updated=round_no)
                return dict(op=draft.op, idea_id=item["id"], status="applied", reason=draft.reason)
            if item["status"] == "ready":
                raise ValueError("ready knowledge candidate is already recorded")
            item.update(source_refs=union(item["source_refs"], refs),
                        conditions=union(item["conditions"], union(draft.conditions, inferred)), updated=round_no)
            if draft.op == "refine":
                item.update(need=draft.new_need, status="active")
            else:
                item.update(status="ready", candidate={
                    "knowledge": draft.knowledge, "firsthand_access": draft.firsthand_access,
                    "verification": draft.verification, "unconfirmed_prerequisites": draft.unconfirmed_prerequisites,
                })
            return dict(op=draft.op, idea_id=item["id"], status="applied", cited=refs)
        except (ValidationError, ValueError) as exc:
            reason = str(exc)
            if isinstance(exc, ValidationError):
                reason = " | ".join(".".join(map(str, e["loc"])) + ": " + e["msg"]
                                    for e in exc.errors(include_input=False, include_url=False))
            return dict(status="rejected", reason=reason)

    def _new(self, draft, inferred, round_no):
        parent = self.items.get(draft.parent_idea_id)
        if (draft.op == "branch" and parent is None) or (draft.op == "add" and draft.parent_idea_id is not None):
            raise ValueError("branch requires an existing parent; add has no parent")
        refs = union(parent["source_refs"] if parent else [], draft.source_refs)
        conditions = union(parent["conditions"] if parent else [], union(draft.conditions, inferred))
        key = text_key(draft.hypothesis), tuple(sorted({text_key(text) for text in conditions}))
        for item in self.items.values():
            other = text_key(item["hypothesis"]), tuple(sorted({text_key(text) for text in item["conditions"]}))
            if other == key:
                item.update(source_refs=union(item["source_refs"], refs), updated=round_no)
                if parent and parent["id"] != item["id"]:
                    item["parents"] = union(item["parents"], [parent["id"]])
                return dict(op=draft.op, idea_id=item["id"], status="merged", cited=draft.source_refs)
        if len(self.items) >= self.limit:
            raise ValueError("idea pool limit reached")
        idea_id = self._id()
        self.items[idea_id] = dict(id=idea_id, hypothesis=draft.hypothesis, need=draft.need, status="active",
                                   parents=[parent["id"]] if parent else [], source_refs=refs, conditions=conditions,
                                   updated=round_no)
        return dict(op=draft.op, idea_id=idea_id, status="applied", cited=draft.source_refs)

    def knowledge_candidates(self):
        return [dict(idea_id=x["id"], **x["candidate"], conditions=x["conditions"], source_refs=x["source_refs"])
                for x in self.items.values() if x["status"] == "ready"]
