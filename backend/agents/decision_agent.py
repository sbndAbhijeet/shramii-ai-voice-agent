"""Commit one booking decision and record its reason in the call history."""

from backend.language import say
from sqlalchemy.exc import IntegrityError

from backend.database.postgres import SessionLocal
from backend.graph.state import CallState
from backend.scheduler.booking import handoff, schedule


def decision_agent(state: CallState, session_factory=SessionLocal, logger=None) -> dict:
    if logger is None:
        from backend.database.mongo_logger import log_call_event
        logger = log_call_event

    try:
        with session_factory.begin() as db:
            result = schedule(db, state)
    except IntegrityError as exc:
        if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) != "uq_active_technician_slot":
            raise
        result = handoff("A concurrent booking took the requested slot.")

    if result["next_action"] == "human_handoff":
        result["final_response"] = say(state,"handoff")
    if state.get("policy_after_lookup") and result["next_action"] in {"await_input", "await_details"}:
        result["next_action"] = "rag"
    result["current_agent"] = "decision_agent"
    result.setdefault("customer_confirmed", False)
    result.setdefault("available_slots", [])
    result.setdefault("promoted_visit_id", None)
    result["conversation_history"] = [
        *state.get("conversation_history", []),
        {"role": "agent", "content": result["final_response"]},
    ]
    logger(
        call_id=state["call_id"],
        event_type="agent_decision",
        payload={
            "visit_id": state.get("booking_id"),
            "intent": state.get("intent"),
            "reason": result["decision_reason"],
            "next_action": result["next_action"],
            "booking_status": result.get("booking_status"),
            "promoted_visit_id": result["promoted_visit_id"],
            "agent_response": result["final_response"],
        },
    )
    return result
