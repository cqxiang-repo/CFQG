from .schema import OBJECTIVES


def require_prediction(value, allow_ambiguous=False):
    permitted = OBJECTIVES if allow_ambiguous else {"identity", "veracity"}
    if value not in permitted:
        raise ValueError("A resolved Initialization prediction is required for postprocessing")
    return value
