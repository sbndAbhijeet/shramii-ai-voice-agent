from datetime import datetime, timezone
from typing import Any

from backend.database.mongodb import get_collection


def create_call_event_indexes():
    """Create indexes used to retrieve call events efficiently."""
    collection = get_collection("call_events")

    collection.create_index("call_id")
    collection.create_index("event_type")
    collection.create_index("created_at")


def log_call_event(
    call_id: str,
    event_type: str,
    payload: dict[str, Any],
):
    """
    Store one event generated during a customer call.

    Examples:
    - call_started
    - customer_input_received
    - agent_response_generated
    - booking_confirmed
    - human_handoff
    """

    collection = get_collection("call_events")

    event = {
        "call_id": call_id,
        "event_type": event_type,
        "payload": payload,
        "created_at": datetime.now(timezone.utc),
    }

    result = collection.insert_one(event)

    return str(result.inserted_id)


def get_call_events(call_id: str):
    """Retrieve all events for a call in chronological order."""

    collection = get_collection("call_events")

    events = collection.find(
        {"call_id": call_id}
    ).sort("created_at", 1)

    return list(events)