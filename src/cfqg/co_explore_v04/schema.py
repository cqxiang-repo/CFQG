"""Separate model-facing drafts from run configuration."""
from pathlib import Path
import re
from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from cfqg.utils import read_json


Role = Literal["A", "B"]
Kind = Literal["state", "situation"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
Positive = Annotated[int, Field(gt=0)]
Nonnegative = Annotated[int, Field(ge=0)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def names(text):
    return set(re.findall(r"(?<![A-Za-z0-9_])[AB](?![A-Za-z0-9_])", text))


class NodeDraft(Strict):
    text: Text
    kind: Kind
    x: Role | None
    others: list[Role]

    @model_validator(mode="after")
    def roles_in_text(self):
        if self.others and self.x is None:
            raise ValueError("Other requires X")
        if self.x in self.others or len(set(self.others)) != len(self.others):
            raise ValueError("X and Other must be distinct")
        if not self.roles <= names(self.text):
            raise ValueError("role binding is absent from node text")
        return self

    @property
    def roles(self):
        return ({self.x} if self.x else set()) | set(self.others)


class ClaimDraft(NodeDraft):
    # The view is checked independently so a bad optional view cannot erase a good root.
    situation_view: Any = None


class Expansion(Strict):
    candidates: list[Any]


class FGDConfig(Strict):
    enabled: bool = True
    fst_path: str | None = None
    nltk_data: str | None = None
    device: str = "cpu"
    max_slots_per_node: Positive = 12
    remote_fallback: Literal[False] = False


class Budget(Strict):
    max_model_calls: Nonnegative = 5
    max_total_tokens: Nonnegative = 8000
    max_expansions: Nonnegative = 3
    max_output_tokens: Positive = 512
    max_format_retries: Annotated[int, Field(ge=0, le=1)] = 1


class TraceOutput(Strict):
    save_trace: bool = True


class Config(Strict):
    method: ClassVar[str] = "co_explore_v04"
    seed: int = 42
    max_depth: Nonnegative = 2
    max_candidates: Annotated[int, Field(ge=1, le=3)] = 3
    model: str | None = None
    temperature: float = 0.0
    budget: Budget = Field(default_factory=Budget)
    fgd: FGDConfig = Field(default_factory=FGDConfig)
    output: TraceOutput = Field(default_factory=TraceOutput)

    @classmethod
    def load(cls, path):
        path = Path(path).resolve()
        values = read_json(path)
        for key in ("fst_path", "nltk_data"):
            configured = values.get("fgd", {}).get(key)
            if isinstance(configured, str) and configured:
                values["fgd"][key] = str(path.parent / configured)
        return cls.model_validate(values)
