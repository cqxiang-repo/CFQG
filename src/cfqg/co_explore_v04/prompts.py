"""The two model contracts in Phase 1."""
VERSION = "semantic-space-v0.4-phase1"

DRAFT = 'text (plain English using A/B as needed), kind ("situation" for an event or "state"), x ("A", "B" or null), others (list of "A"/"B").'

ANALYSIS = (
    "Normalize one claim into its asserted content in plain English. A is the original claimant; B is "
    "the addressee. Preserve who does what, polarity, time, uncertainty and speech already in the claim "
    "(e.g. hearing a report); do not add 'A claims that'. No invented detail. Return one JSON object with "
    + DRAFT
    + " Use only roles actually in the text; without X use empty others. Keep a first-person subject as A. Also return situation_view "
    "(null or an English string). Only for a state expressing an explicit shared experience in a role "
    "such as teammates, normalize the joint state as 'A and B are/were <role>.' and optionally use the "
    "same role verbatim: 'A and B spent time as <role>.' for 'were', or "
    "'A and B share the experience of being <role>.' for 'are'. Otherwise use null. Preserve the real root kind. "
    'For an unrepresentable claim return {"unsupported":"short reason"}.'
)

EXPANSION = (
    "Generate possible ATOMIC-style consequences, events or states that follow the named relation "
    "in the specified Head-to-Tail direction. Treat the original claim as a premise and all candidates "
    "as hypothetical. Explore alternative plausible structures; never fill unknown dates, locations, "
    "names, numbers or experiences as facts. Generic people and objects can appear in text. Avoid "
    "self-paraphrases and duplicates. Return one JSON object with a candidates array. Every item has "
    + DRAFT
    + " Other is relative to this item's X. Use the explicitly named Head subject when the relation has "
    "one; mark that subject as a participant in the Tail except for possible prerequisites (xNeed). "
    "For emotion, attribute, desire or intent use the named subject as Tail X. Use an empty array if needed."
)
