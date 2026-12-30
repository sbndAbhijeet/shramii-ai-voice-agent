"""Transactional booking rules for the local repair simulator."""

from backend.language import say
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.models import Technician, Visit, WaitingList
from backend.graph.state import CallState
from backend.scheduler.slots import VALID_SLOTS, daypart_hours, matching_hours


OCCUPIED = ("pending", "confirmed", "scheduled")


def appliance_key(value: str) -> str:
    key = " ".join(value.casefold().replace("-", " ").split())
    aliases = {
        "air conditioner": "ac", "air conditioning": "ac", "a/c": "ac", "एसी": "ac",
        "fridge": "refrigerator", "फ्रिज": "refrigerator", "washer": "washing machine",
        "वॉशिंग मशीन": "washing machine", "microwave oven": "microwave", "माइक्रोवेव": "microwave",
    }
    return aliases.get(key, key)


def qualified(technician: Technician, appliance: str) -> bool:
    skills = (technician.skills or "").split(",")
    return technician.is_active and bool(appliance.strip()) and any(
        appliance_key(skill) == appliance_key(appliance) for skill in skills
    )


def promote_waiting_customer(
    db: Session, technician: Technician, visit_date: date, slot: str
) -> int | None:
    """Assign the released hour to the oldest eligible waiting entry."""
    if slot not in VALID_SLOTS or not technician.is_active:
        return None
    candidates = db.scalars(
        select(WaitingList)
        .where(WaitingList.status == "waiting", WaitingList.preferred_slot == slot)
        .order_by(WaitingList.created_at, WaitingList.id)
        .with_for_update()
    )
    for entry in candidates:
        if not qualified(technician, entry.appliance or ""):
            continue
        entry.status = "scheduled"
        replacement = Visit(
            customer_id=entry.customer_id,
            technician_id=technician.id,
            visit_date=visit_date,
            time_slot=slot,
            appliance=entry.appliance,
            priority=entry.priority or "normal",
            status="scheduled",
        )
        db.add(replacement)
        db.flush()
        return replacement.id
    return None


def handoff(reason: str) -> dict:
    return {
        "next_action": "human_handoff",
        "handoff_required": True,
        "handoff_reason": reason,
        "decision_reason": reason,
        "final_response": "A human agent will help with your appointment.",
    }


def read_booking(db: Session, state: CallState, *, offer_slots: bool) -> dict:
    """Look up only the visit bound to this call; a slot offer never writes a booking."""
    visit = db.scalar(select(Visit).where(Visit.id == state.get("booking_id"),
                                          Visit.customer_id == state.get("customer_id")))
    resume = "await_details" if state.get("call_stage") == "details" else "await_input"
    result = dict(next_action=resume, booking_query=False, availability_query=False,
                  available_slots=state.get("available_slots", []),
                  decision_reason="Read the selected customer's visit without changing it.")
    if visit is None or visit.status not in OCCUPIED:
        return {**result, "available_slots": [], "awaiting_slot_choice": False,
                "final_response": say(state, "none_booked")}
    summary = say(state, "existing_" + visit.status, date=visit.visit_date.isoformat(), slot=visit.time_slot)
    if not offer_slots:
        return {**result, "booking_status":visit.status, "final_response":summary}
    if visit.visit_date != date.today() + timedelta(days=1):
        return handoff("This visit is outside tomorrow's schedule.")
    technicians = db.scalars(select(Technician).order_by(Technician.id)).all()
    appliance = state.get("appliance") or visit.appliance
    if not any(qualified(tech, appliance) for tech in technicians):
        message = say(state, "unsupported_device", device=appliance, booked=visit.appliance)
        return {**result, "next_action":"await_details", "call_stage":"details",
                "appliance_clarification":message, "available_slots":[], "awaiting_slot_choice":False,
                "offer_other_times":False, "preferred_time_slot":None,
                "decision_reason":"No technician services the stated appliance; verify the appliance, not the hour.",
                "final_response":message}
    capacity_by_hour = capacity(db, visit, technicians, appliance)
    requested = matching_hours(state["latest_customer_input"])
    if not any(capacity_by_hour.values()):
        return handoff("All eligible technicians are occupied throughout tomorrow's service hours.")
    slots = [hour for hour in requested if capacity_by_hour[hour]]
    response = say(state,"available",slots=", ".join(slots)) if slots else say(state,"no_matching")
    return {**result, "next_action":"await_details", "call_stage":"details", "appliance":appliance,
            "customer_landmark":state.get("customer_landmark") or visit.customer.landmark,
            "problem_description":state.get("problem_description") or (
                visit.problem_description if appliance_key(appliance) == appliance_key(visit.appliance) else None),
            "awaiting_slot_choice":bool(slots), "offer_other_times":not slots, "available_slots":slots,
            "preferred_time_slot":None, "booking_status":visit.status,
            "final_response":(summary + " " if state.get("booking_query") else "") + response}


def schedule(db: Session, state: CallState) -> dict:
    """Apply one decision within the caller's transaction."""
    if state.get("booking_query") or state.get("availability_query"):
        return read_booking(db, state, offer_slots=bool(state.get("availability_query")))
    booking_id = state.get("booking_id")
    visit = db.get(Visit, booking_id, with_for_update=True) if booking_id else None
    if visit is None or state.get("customer_id", visit.customer_id) != visit.customer_id:
        return handoff("The visit could not be matched to this customer.")

    intent = state.get("intent")
    if intent == "opt_out":
        visit.customer.do_not_call = True
        return {
            "next_action": "end_call",
            "do_not_call": True,
            "booking_status": visit.status,
            "decision_reason": "The customer requested no further calls.",
            "final_response": say(state,"optout"),
        }
    if state.get("handoff_required"):
        return handoff(state.get("handoff_reason") or "The request needs human review.")
    if state.get("call_outcome") in {"no_answer", "invalid_key"}:
        return handoff("There is no valid customer choice for this turn.")
    if intent == "cancel" and visit.status == "cancelled":
        return {
            "next_action": "end_call",
            "booking_status": visit.status,
            "decision_reason": "This visit was already cancelled.",
            "final_response": say(state,"already"),
        }
    if visit.status not in OCCUPIED or visit.visit_date != date.today() + timedelta(days=1):
        return handoff("The visit is outside tomorrow's active schedule.")

    # Lock the small technician roster in a consistent order before checking capacity.
    technicians = db.scalars(select(Technician).order_by(Technician.id).with_for_update()).all()
    previous = next((t for t in technicians if t.id == visit.technician_id), None)
    old_slot = visit.time_slot
    moved = False
    if intent == "cancel":
        visit.status = "cancelled"
        reason = "The customer explicitly cancelled the visit."
        response = say(state,"cancelled")
    else:
        if intent not in {"confirm", "reschedule"}:
            return handoff("The customer has not confirmed a booking choice.")
        result = allocate(db, state, visit, technicians)
        if result:
            return result
        moved = old_slot != visit.time_slot or previous is None or visit.technician_id != previous.id
        reason = "A qualified technician is available for the requested hour."
        response = say(state,"rescheduled" if moved else "confirmed",slots=visit.time_slot)

    # Release the old reservation before inserting its replacement in the same transaction.
    db.flush()
    promoted = None
    if previous and (intent == "cancel" or moved):
        promoted = promote_waiting_customer(db, previous, visit.visit_date, old_slot)
        if promoted:
            reason += " The oldest eligible waiting customer took the released hour."
    return {
        "next_action": "end_call",
        "booking_status": visit.status,
        "customer_confirmed": visit.status == "confirmed",
        "promoted_visit_id": promoted,
        "decision_reason": reason,
        "final_response": response,
    }


def allocate(db: Session, state: CallState, visit: Visit, technicians: list[Technician]) -> dict | None:
    """Update the visit only after an explicit, eligible slot choice."""
    slot = state.get("preferred_time_slot")
    appliance = (state.get("appliance") or "").strip()
    problem = (state.get("problem_description") or "").strip()
    landmark = (state.get("customer_landmark") or "").strip()
    details = state.get("detail_extraction") or {}
    if (slot not in VALID_SLOTS or not all((appliance, problem, landmark))
            or details.get("customer_available") is False or details.get("ambiguous_time")
            or details.get("urgent") or len(appliance) > 100 or len(landmark) > 200):
        return handoff("The requested appointment details need review.")
    if state.get("preferred_date") and state["preferred_date"] != visit.visit_date.isoformat():
        return handoff("The requested date differs from the booked date.")

    available = capacity(db, visit, technicians, appliance)
    if not any(qualified(t, appliance) for t in technicians):
        return handoff("No active technician has the required appliance skill.")
    allowed_hours = daypart_hours(state.get("latest_customer_input", ""))
    if slot not in matching_hours(state.get("latest_customer_input", "")):
        return read_booking(db, state, offer_slots=True)
    if not available[slot]:
        alternatives = [hour for hour, choices in available.items() if choices and hour != visit.time_slot and hour in allowed_hours]
        if not alternatives and len(allowed_hours) < len(VALID_SLOTS):
            return read_booking(db, state, offer_slots=True)
        if not alternatives:
            return handoff("The requested hour is full and no alternative is available.")
        return {
            "next_action": "await_details",
            "call_stage": "details",
            "booking_status": visit.status,
            "preferred_time_slot": None,
            "customer_confirmed": False,
            "available_slots": alternatives,
            "awaiting_slot_choice": True,
            "decision_reason": "All qualified technicians are booked for the requested hour.",
            "final_response": say(state,"full",slots=", ".join(alternatives)),
        }
    visit.technician_id = available[slot][0].id
    visit.time_slot = slot
    visit.appliance = appliance
    visit.problem_description = problem
    visit.customer.landmark = landmark
    visit.status = "confirmed"
    return None



def capacity(db, visit, technicians, appliance):
    eligible = [t for t in technicians if qualified(t, appliance)]
    occupied = set(db.execute(
        select(Visit.technician_id, Visit.time_slot).where(
            Visit.visit_date == visit.visit_date, Visit.status.in_(OCCUPIED), Visit.id != visit.id
        )
    ).all())
    # Prefer the current technician when qualified, then the lowest technician ID.
    eligible.sort(key=lambda t: t.id != visit.technician_id)
    available = {
        hour: [t for t in eligible if (t.id, hour) not in occupied]
        for hour in VALID_SLOTS
    }
    return available
