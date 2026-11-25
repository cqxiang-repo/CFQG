from .schema import OBJECTIVES


def require_prediction(value):
    if value not in OBJECTIVES:
        raise ValueError("An identity/veracity Initialization prediction is required")
    return value
