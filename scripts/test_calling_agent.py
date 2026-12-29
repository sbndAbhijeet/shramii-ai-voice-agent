
from uuid import uuid4

from sqlalchemy import select

from backend.agents.calling_agent import (
    calling_agent,
    process_input,
    IVR_MESSAGE,
)
from backend.database.postgres import SessionLocal
from backend.database.models import Visit, CallResponse
from backend.database.mongo_logger import get_call_events


def main():
    with SessionLocal() as db:
        visit_id = db.scalar(
            select(Visit.id)
            .where(Visit.status == "pending")
            .order_by(Visit.id)
            .limit(1)
        )

    assert visit_id is not None, "No pending visits found"

    state = {
        "call_id": str(uuid4()),
        "customer_phone": "9100000001",
        "booking_id": visit_id,
        "channel": "text_simulation",
        "conversation_history": [],
        "latest_customer_input": "",
        "final_response": "",
        "retry_count": 0,
    }

    print("Agent:", IVR_MESSAGE)

    scenarios = [
        ("1", "keypad", "await_details"),
        ("2", "keypad", "decision_agent"),
        ("3", "keypad", "await_details"),
        ("7", "keypad", "await_input"),
        ("", "no_answer", "end_call"),
        (
            "My AC is not cooling",
            "text",
            "detail_agent",
        ),
        (
            "Do not call me again",
            "text",
            "decision_agent",
        ),
    ]

    for message, input_type, expected_action in scenarios:
        result = process_input({
            **state,
            "latest_customer_input": message,
            "input_type": input_type,
        })

        assert result["next_action"] == expected_action

        print(f"PASS: {message or '[No answer]'}")
        print(f"  Outcome: {result['call_outcome']}")
        print(f"  Next action: {result['next_action']}")

    # Test actual database persistence.
    result = calling_agent({
        **state,
        "latest_customer_input": "7",
        "input_type": "keypad",
    })

    events = get_call_events(state["call_id"])

    assert len(events) == 1
    assert events[0]["payload"]["outcome"] == "invalid_key"

    with SessionLocal() as db:
        response = db.scalar(
            select(CallResponse)
            .where(CallResponse.visit_id == visit_id)
            .order_by(CallResponse.id.desc())
            .limit(1)
        )

        assert response.outcome == "invalid_key"
        assert response.selected_key == "7"

        visit = db.get(Visit, visit_id)
        assert visit.status == "pending"

    print("\nPASS: PostgreSQL persistence")
    print("PASS: MongoDB persistence")
    print("PASS: Booking status unchanged")
    print("\nAll calling agent tests passed!")


if __name__ == "__main__":
    main()
