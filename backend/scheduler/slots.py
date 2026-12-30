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


def daypart_hours(message: str) -> list[str]:
    """Return service hours within the requested part of the day."""
    text = message.casefold()
    text = re.sub(r"(morning|subah|सुबह|evening|shaam|शाम|afternoon|dopahar|दोपहर)\s+(?:nahi|nahin|नहीं)", "", text)
    hours = list(VALID_SLOTS)
    for pattern, lower, upper in (
        (r"evening|shaam|शाम", 17, 24), (r"after[ -]lunch|lunch ke baad|लंच के बाद|खाने के बाद", 13, 17),
        (r"afternoon|dopahar|दोपहर", 12, 17), (r"morning|subah|सुबह", 0, 12),
    ):
        if re.search(pattern, text):
            hours = [slot for slot in hours if lower <= int(slot[:2]) < upper]
    return hours


def matching_hours(message: str, extracted_slot: str | None = None) -> list[str]:
    """Intersect the time window with demo hours, never with invented capacity."""
    text = message.casefold()
    hours = daypart_hours(text)
    # A spoken range can have an unsupported endpoint. Do not silently replace it.
    match = re.search(r"(?<!\d)(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*(?:-|to|से)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?(?!\d)", text)
    if match:
        exact = normalize_slot(match.group().strip())
        return [slot for slot in hours if slot == exact]
    match = re.search(r"\b(after|before|at|from)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?|\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|baje|बजे)(?:\s+(ke baad|के बाद))?", text)
    if match:
        relation, hour, minute, period, other_hour, other_minute, other_period, after = match.groups()
        h = int(hour or other_hour)
        marker = period or other_period
        if marker in {"am","pm"}:
            h = h % 12 + (12 if marker == "pm" else 0)
        target = h * 60 + int(minute or other_minute or 0)
        def matches(slot):
            start = int(slot[:2]) * 60
            if relation == "after" or after:
                return start > target
            if relation == "before":
                return start < target
            if relation == "from":
                return start >= target
            return start == target
        return [slot for slot in hours if matches(slot)]
    if extracted_slot:
        return [slot for slot in hours if slot == normalize_slot(extracted_slot)]
    return hours
