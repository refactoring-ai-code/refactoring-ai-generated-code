"""Conservative pre-request quota ceiling. A single trusted operator runs the matrix."""

import json


def permitted(used, halted, payload):
    return (
        not halted
        and type(used) is int
        and 0 <= used <= 15000 - 1300
        and payload.get("max_tokens") == 180
        and len(json.dumps(payload).encode()) <= 1050
    )
