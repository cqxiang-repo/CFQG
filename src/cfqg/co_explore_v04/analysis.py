"""Claim content and an optional, premise-preserving shared-role view."""
import re

from cfqg.utils import normalize
from .schema import NodeDraft, names


SPEECH = re.compile(r"\bA (?:claims?|asserts?|says?|reports?)\b", re.I)
HEARD = re.compile(r"^(?:我(?:曾经|之前)?听说|I (?:heard|hear|have heard)\b)", re.I)
ROOT_VIEW = re.compile(r"^A and B (are|were) (.+?)[.!]?$")


def shared_role_view(text):
    """Return the canonical event view only for a joint role with a shared-experience cue."""
    match = ROOT_VIEW.fullmatch(text)
    if not match:
        return None
    tense, role = match.groups()
    if (not re.fullmatch(r"[A-Za-z -]+", role)
            or not re.search(r"\b[a-z]+mates$", role, re.I)
            or re.search(r"\b(?:not|never|former|possible|alleged|or|if|without|no)\b", role, re.I)):
        return None
    activity = "spent time as" if tense == "were" else "share the experience of being"
    return f"A and B {activity} {role}."


def validate_root(claim, draft):
    if re.match(r"^(?:我|I\b|my\b)", claim, re.I) and "A" not in names(draft.text):
        raise ValueError("first-person claimant must remain A")
    if re.match(r"^(?:我(?!的)|I\b)", claim, re.I) and re.match(r"^B\b", draft.text):
        raise ValueError("normalize a first-person subject with A as subject")
    if re.match(r"^(?:我(?:曾)?(?:帮|协助)|(?:A|I) (?:helped|assisted|contributed)\b)", claim, re.I) and not re.search(
        r"\b(?:help\w*|assist\w*|contribut\w*)\b", draft.text, re.I
    ):
        raise ValueError("root must preserve the limited assistance in the claim")
    if re.search(r"你|\b(?:you|your)\b", claim, re.I) and "B" not in names(draft.text):
        raise ValueError("addressed participant must remain B")
    if SPEECH.search(draft.text) and not re.match(r"^(?:我(?:说|声称|主张|报告)|I (?:say|said|claim|assert|report)\b)", claim, re.I):
        raise ValueError("root adds an outer speech act")
    if HEARD.search(claim) and not (draft.kind == "situation"
                                   and re.match(r"^A (?:heard|hears|has heard|learned)\b", draft.text)):
        raise ValueError("root must preserve the claimant's hearsay event")


def view_of(draft):
    proposed = draft.situation_view
    if proposed is None:
        return None, "not_proposed"
    if draft.kind != "state":
        return None, "only_state_can_have_view"
    expected = shared_role_view(draft.text)
    if not isinstance(proposed, str) or expected is None or normalize(proposed).rstrip(".!?") != normalize(expected).rstrip(".!?"):
        return None, "view_not_licensed_by_supported_shared_role_form"
    view = NodeDraft(text=expected, kind="situation", x=draft.x, others=draft.others)
    return view, "shared_role_preserved"
