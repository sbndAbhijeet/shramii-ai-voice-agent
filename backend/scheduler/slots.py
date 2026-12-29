"""The demo uses four non-overlapping, one-hour appointments."""

import re


VALID_SLOTS = ("09:00-10:00", "10:00-11:00", "11:00-12:00", "12:00-13:00")


def normalize_slot(value: str | None) -> str | None:
    """Accept exact hour ranges such as 9-10 or 09:00 to 10:00."""
    if not value:
        return None
    match = re.fullmatch(r"(\d{1,2})(?::00)?\s*(?:-|to)\s*(\d{1,2})(?::00)?", value.strip().lower())
    if not match:
        return None
    start, end = map(int, match.groups())
    candidate = f"{start:02d}:00-{end:02d}:00"
    return candidate if candidate in VALID_SLOTS else None
