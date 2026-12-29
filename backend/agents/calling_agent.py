
from uuid import uuid4

from backend.graph.state import CallState


IVR_MESSAGE = (
    "Hello! This is Shramii's repair service. "
    "Press 1 to confirm tomorrow's visit, "
    "2 to cancel, or 3 to reschedule."
)

DETAIL_MESSAGE = (
    "Please describe your appliance problem, "
    "provide your address landmark and preferred time slot."
)


def start_call(visit_id: int, session_factory=None, logger=None) -> CallState:
    """Start a simulated outbound call only for a customer who accepts calls."""
    from backend.database.models import Visit
    from backend.database.postgres import SessionLocal

    if logger is None:
        from backend.database.mongo_logger import log_call_event
        logger = log_call_event
    with (session_factory or SessionLocal)() as db:
        visit = db.get(Visit, visit_id)
        if visit is None or visit.status not in {"pending", "confirmed", "scheduled"}:
            raise ValueError("An active visit is required.")
        if visit.customer.do_not_call:
            raise ValueError("This customer has opted out of calls.")
        state: CallState = {
            "call_id": str(uuid4()),
            "booking_id": visit.id,
            "booking_status": visit.status,
            "customer_id": visit.customer_id,
            "customer_phone": visit.customer.phone,
            "channel": "text_simulation",
            "call_stage": "ivr",
            "next_action": "await_input",
            "latest_customer_input": "",
            "final_response": IVR_MESSAGE,
            "conversation_history": [{"role": "agent", "content": IVR_MESSAGE}],
        }
    logger(call_id=state["call_id"], event_type="call_started",
           payload={"visit_id": visit_id, "agent_response": IVR_MESSAGE})
    return state


def process_input(state: CallState) -> dict:
    """Interpret the customer response without changing bookings."""

    message = state["latest_customer_input"].strip()
    normalized = message.lower()
    input_type = state.get("input_type", "text")
    keypad = input_type == "keypad" or (
        state.get("call_stage", "ivr") == "ivr" and message.isdigit()
    )

    result = {
        "current_agent": "calling_agent",
        "call_outcome": "received",
    }

    # Customer opt-out takes priority.
    opt_out_phrases = [
        "do not call me again",
        "don't call me again",
        "stop calling",
        "dobara call mat karna",
        "दोबारा फोन मत करना",
    ]

    if input_type == "no_answer":
        result.update(
            call_outcome="no_answer",
            decision_reason="The customer did not answer. The visit stays reserved.",
            customer_confirmed=False,
            next_action="end_call",
            final_response="",
        )

    elif any(phrase in normalized for phrase in opt_out_phrases):
        result.update(
            intent="opt_out",
            do_not_call=True,
            call_outcome="opt_out",
            next_action="decision_agent",
            final_response="Understood. We will record your opt-out request.",
        )

    elif keypad and normalized == "1":
        result.update(
            intent="confirm",
            customer_confirmed=True,
            call_stage="details",
            call_outcome="confirmation_intent",
            next_action="await_details",
            final_response=DETAIL_MESSAGE,
        )

    elif keypad and normalized == "2":
        result.update(
            intent="cancel",
            customer_confirmed=False,
            call_outcome="cancellation_intent",
            next_action="decision_agent",
            final_response="We will process your cancellation request.",
        )

    elif keypad and normalized == "3":
        result.update(
            intent="reschedule",
            customer_confirmed=False,
            call_stage="details",
            call_outcome="reschedule_intent",
            next_action="await_details",
            final_response=(
                "Sure, we can help you reschedule. "
                + DETAIL_MESSAGE
            ),
        )

    elif keypad:
        result.update(
            call_outcome="invalid_key",
            decision_reason="The key was outside the three available choices.",
            retry_count=state.get("retry_count", 0) + 1,
            next_action="await_input",
            final_response=(
                "Invalid choice. Please press 1, 2 or 3."
            ),
        )

    else:
        result.update(
            call_outcome="text_received",
            next_action="detail_agent",
            final_response="",
        )

    return result


def calling_agent(state: CallState, session_factory=None, logger=None) -> dict:
    """LangGraph node that processes and persists a customer response."""

    result = process_input(state)

    message = state["latest_customer_input"]
    response = result["final_response"]

    history = list(state.get("conversation_history", []))

    history.append({
        "role": "customer",
        "content": message or "[No answer]",
    })

    if response:
        history.append({
            "role": "agent",
            "content": response,
        })

    result["conversation_history"] = history

    save_response(state, result, session_factory, logger)

    return result


def save_response(state: CallState, result: dict, session_factory=None, logger=None):
    """Save structured responses in PostgreSQL and events in MongoDB."""

    from backend.database.postgres import SessionLocal
    from backend.database.models import CallResponse
    if logger is None:
        from backend.database.mongo_logger import log_call_event
        logger = log_call_event

    message = state["latest_customer_input"]
    input_type = state.get("input_type", "text")

    visit_id = state.get("booking_id")

    if visit_id is None:
        raise ValueError("A valid booking_id is required")

    with (session_factory or SessionLocal).begin() as db:
        db.add(
            CallResponse(
                visit_id=visit_id,
            input_type=input_type,
                raw_input=message or None,
                selected_key=(
                    message.strip()[:10]
                    if input_type == "keypad"
                    else None
                ),
                outcome=result["call_outcome"],
            )
        )

    logger(
        call_id=state["call_id"],
        event_type="call_response",
        payload={
            "visit_id": visit_id,
            "customer_input": message,
            "input_type": input_type,
            "agent_response": result["final_response"],
            "outcome": result["call_outcome"],
            "reason": result.get("decision_reason"),
            "next_action": result["next_action"],
        },
    )
