"""Measure the actual masked payload through a caller-supplied tokenizer."""

from collections.abc import Callable

from backend.core.schemas.models import ContextBudget

TokenMeasure = Callable[[bytes], int | None]


def measure_budget(payload: bytes, limit: int, measure: TokenMeasure | None) -> ContextBudget:
    if type(limit) is not int or limit < 1:
        raise ValueError("Token limit must be a positive integer.")
    try:
        used = None if measure is None else measure(payload)
    except Exception:
        # Tokenizer errors can contain input or operator configuration.
        used = None
    if type(used) is not int or used < 0:
        return ContextBudget(
            max_tokens=limit,
            used_tokens=None,
            measurement="UNKNOWN",
            reason="Token measurement unavailable for the masked payload.",
        )
    return ContextBudget(max_tokens=limit, used_tokens=used, measurement="MEASURED", reason=None)
