"""Optional model selection of server-written, evidence-linked report sentences."""

from asyncio import timeout
from collections.abc import Awaitable, Callable

from backend.reporting.presentation import report_text

Selector = Callable[[tuple[dict, ...]], Awaitable[object]]


class NarrativeUnavailable(ValueError):
    """The configured selector could not produce a valid evidence selection."""


async def narrative(data: dict, choose: Selector) -> list[dict]:
    options = []
    sentences = []
    for row in data["measurements"]:
        before, after = row["before"], row["after"]
        evidence_ids = list(dict.fromkeys(
            item
            for reading in (before, after)
            if reading["measurement"] == "MEASURED" and reading["value"] is not None
            for item in reading["evidence_ids"]
        ))
        if not evidence_ids:
            continue
        # Provider input contains fixed labels and bounded report facts only.
        options.append({
            "choice": len(options) + 1,
            "measurement": row["label"],
            "unit": row["unit"],
            "comparable": row["status"] == "COMPARABLE",
        })
        text = (
            f"{row['label']} ({row['unit']}): before {report_text(before['value'])}, "
            f"after {report_text(after['value'])}. "
            f"Comparison: {row['status']}."
        )
        sentences.append({"text": text, "evidence_ids": evidence_ids})
        if len(options) == 16:
            break
    if not options:
        return []
    try:
        async with timeout(5):
            selection = await choose(tuple(options))
    except Exception:
        raise NarrativeUnavailable from None

    if (
        type(selection) is not list or not 1 <= len(selection) <= 3
        or any(type(item) is not int or not 1 <= item <= len(sentences) for item in selection)
        or len(selection) != len(set(selection))
    ):
        raise NarrativeUnavailable
    return [sentences[item - 1] for item in selection]
