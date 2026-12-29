from uuid import uuid4

from backend.database.mongo_logger import (
    create_call_event_indexes,
    log_call_event,
    get_call_events,
)


def main():
    create_call_event_indexes()

    call_id = f"test-call-{uuid4().hex[:8]}"

    event_id = log_call_event(
        call_id=call_id,
        event_type="call_started",
        payload={
            "customer_phone": "9100000001",
            "channel": "text_simulation",
            "message": "Customer call simulation started",
        },
    )

    log_call_event(
        call_id=call_id,
        event_type="customer_input_received",
        payload={
            "message": "My AC is not cooling properly",
        },
    )

    events = get_call_events(call_id)

    print(f"Inserted event ID: {event_id}")
    print(f"Events retrieved: {len(events)}")

    for event in events:
        print(
            event["event_type"],
            "->",
            event["payload"],
        )


if __name__ == "__main__":
    main()