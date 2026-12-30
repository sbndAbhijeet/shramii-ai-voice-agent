
import re

from backend.language import next_question, say
from backend.scheduler.slots import normalize_slot
from uuid import uuid4

from backend.graph.state import CallState


IVR_MESSAGE = say({}, "greeting")
DETAIL_MESSAGE = say({}, "problem")


def start_call(visit_id: int, session_factory=None, logger=None, language="en") -> CallState:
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
        greeting = say({"language": language}, "greeting")
        state: CallState = {
            "call_id": str(uuid4()),
            "booking_id": visit.id,
            "booking_status": visit.status,
            "customer_id": visit.customer_id,

            "channel": "text_simulation", "language": language, "original_slot": visit.time_slot,
            "call_stage": "ivr",
            "next_action": "await_input",
            "latest_customer_input": "",
            "final_response": greeting,
            "conversation_history": [{"role": "agent", "content": greeting}],
        }
    logger(call_id=state["call_id"], event_type="call_started",
           payload={"visit_id": visit_id, "agent_response": greeting})
    return state


def process_input(state: CallState) -> dict:
    """Interpret the customer response without changing bookings."""

    message = state["latest_customer_input"].strip()
    normalized = message.lower()
    ordinal = re.fullmatch(r"(?:okay,? )?(?:book |take |choose )?(?:the )?(first|last|pehla|aakhri|पहला|आखिरी)(?: available)? (?:one|wala|वाला)(?: please)?[.!।]?", normalized)
    literal_slot = normalize_slot(normalized)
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
        "dobara call mat karna", "call mat karo", "दोबारा कॉल मत",
        "दोबारा फोन मत करना",
    ]

    switch = re.fullmatch(r"(?:please (?:speak |switch to )?|speak |switch to )?(english|hindi|hinglish|हिंदी|हिन्दी|अंग्रेज़ी|हिंग्लिश)(?: please| mein bolo| में बोलिए| में बात करें)?[.!]?", normalized)
    if switch:
        language = {"english":"en", "hindi":"hi", "हिंदी":"hi", "हिन्दी":"hi", "अंग्रेज़ी":"en", "हिंग्लिश":"hinglish"}.get(switch.group(1), "hinglish")
        context = {**state, "language": language}
        message = next_question(context) if state.get("call_stage") == "details" else say(context, "greeting")
        if state.get("awaiting_slot_choice"):
            message = say(context,"available",slots=", ".join(state["available_slots"]))
        return {**result, "language":language, "next_action":state["next_action"], "final_response":message,
                "decision_reason":"Customer selected a different language."}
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

    elif any(word in normalized for word in ("burning smell", "smoke", "जलने की गंध", "धुआं", "jalne ki badbu")):
        result.update(next_action="human_handoff", handoff_required=True,
                      handoff_reason="Urgent appliance hazard", final_response="Stop using the appliance. Move away from smoke or fire and call local emergency services if in danger. Transferring to a human.")
    elif sum(turn["role"] == "customer" for turn in state.get("conversation_history", [])) >= 15:
        result.update(next_action="human_handoff", handoff_required=True,
                      handoff_reason="Call reached its turn limit.", final_response="Let me connect you to a person.")
    elif normalized in {"idiot", "fuck you", "चूतिया"}:
        result.update(next_action="end_call", decision_reason="Abusive language ended this call without changing the booking.",
                      final_response="Please keep the conversation respectful. I am ending this call; your booking is unchanged.")
    elif re.fullmatch(r"(?:please )?(?:cancel mat karna|cancel mat karo|रद्द मत करना|don't cancel)(?: please)?[.!।]?", normalized):
        result.update(next_action=state["next_action"], final_response=say(state,"unchanged"),
                      decision_reason="The customer explicitly rejected cancellation.")
    elif re.fullmatch(r"(?:mera pehle se koi slot booked hai|what time is my appointment|is my booking still confirmed|is there already a booking under my name)[?!.]*", normalized):
        result.update(booking_query=True, next_action="decision_agent")
    elif normalized.strip("?!.") in {"does that include replacement parts", "does that include parts"}:
        result.update(next_action="rag", final_response="")
    elif re.fullmatch(r"(?:what slots are available|show me the slots|which slots are open|show available times)[?!.]*", normalized):
        result.update(availability_query=True, next_action="decision_agent")
    elif state.get("offer_other_times") and normalized.strip("?.!।") in {"yes", "yes please", "haan", "हाँ", "other times", "show alternatives"}:
        result.update(availability_query=True, next_action="decision_agent")
    elif ordinal or (literal_slot and state.get("awaiting_slot_choice")) or (not keypad and normalized.isascii() and normalized.isdigit() and len(normalized) <= 2 and state.get("awaiting_slot_choice")):
        offered = state.get("available_slots", []) if state.get("awaiting_slot_choice") else []
        chosen = None
        if offered and ordinal:
            chosen = offered[0 if ordinal.group(1) in {"first", "pehla", "पहला"} else -1]
        elif literal_slot:
            chosen = literal_slot if literal_slot in offered else None
        elif offered and 1 <= int(normalized) <= len(offered):
            chosen = offered[int(normalized) - 1]
        elif offered:
            chosen = next((slot for slot in offered if int(slot[:2]) == int(normalized)), None)
        if chosen:
            result.update(intent="reschedule", awaiting_slot_choice=False, next_action="decision_agent",
                          preferred_time_slot=chosen)
            if not all(state.get(key) for key in ("appliance","problem_description","customer_landmark")):
                result.update(next_action="await_details", call_stage="details",
                              final_response=next_question({**state, **result}),
                              decision_reason="Slot selected; visit details are still needed.")
        else:
            result.update(next_action="await_details", call_stage="details",
                          final_response=say(state,"available",slots=", ".join(offered)) if offered else say(state,"slot"),
                          decision_reason="No offered slot matches that choice.")
    elif keypad and normalized == "1":
        result.update(
            intent="confirm",
            customer_confirmed=False,
            call_stage="details",
            call_outcome="confirmation_intent",
            next_action="await_details",
            final_response=say(state,"problem"),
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
            preferred_time_slot=None, awaiting_slot_choice=False, offer_other_times=False, available_slots=[],
            call_outcome="reschedule_intent",
            next_action="await_details",
            final_response=say(state,"slot"),
        )

    elif keypad:
        result.update(
            call_outcome="invalid_key",
            decision_reason="The key was outside the three available choices.",
            retry_count=state.get("retry_count", 0) + 1,
            next_action="await_input",
            final_response=say(state,"invalid"),
        )

    else:
        result.update(
            call_outcome="text_received",
            next_action="detail_agent",
            final_response="",
        )

    if result.get("handoff_required"):
        result["final_response"] = say(state, "hazard" if "Urgent" in result["handoff_reason"] else "handoff")
    elif result.get("next_action") == "end_call" and result["final_response"]:
        result["final_response"] = say(state, "respect")
    elif result.get("next_action") == "decision_agent":
        result["final_response"] = ""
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
