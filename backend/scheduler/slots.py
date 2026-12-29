"""The demo uses four non-overlapping, one-hour appointments."""

import re


VALID_SLOTS = ("09:00-10:00", "10:00-11:00", "11:00-12:00", "12:00-13:00")


def normalize_slot(value: str | None) -> str | None:
    """Accept exact hour ranges such as 9-10 or 09:00 to 10:00."""
    if not value:
        return None
    match = re.fullmatch(
        r"(?:सुबह\s*)?(\d{1,2})(?::00)?\s*(am|pm)?\s*(?:-|to|से)\s*"
        r"(\d{1,2})(?::00)?\s*(am|pm|बजे)?",
        value.strip().lower(),
    )
    if not match:
        return None
    start_text, start_period, end_text, end_period = match.groups()
    start, end = int(start_text), int(end_text)
    morning = value.strip().startswith("सुबह")
    if morning and "pm" in (start_period, end_period):
        return None
    if start_period == "pm" or end_period == "pm":
        # The only supported afternoon hour starts at noon.
        if (start, end) == (12, 1) and "am" not in (start_period, end_period):
            end = 13
        elif (start, end) != (11, 12) or end_period != "pm" or start_period == "pm":
            return None
    elif "am" in (start_period, end_period) or morning:
        if start >= 12 or end > 12 or (end == 12 and end_period == "am"):
            return None
    candidate = f"{start:02d}:00-{end:02d}:00"
    return candidate if candidate in VALID_SLOTS else None
