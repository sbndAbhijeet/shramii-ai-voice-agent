"""Transactional booking rules for the local repair simulator."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.models import Technician, Visit, WaitingList
from backend.graph.state import CallState
from backend.scheduler.slots import VALID_SLOTS


OCCUPIED = ("pending", "confirmed", "scheduled")


def qualified(technician: Technician, appliance: str) -> bool:
    skills = (technician.skills or "").split(",")
    return technician.is_active and bool(appliance.strip()) and any(
        skill.strip().casefold() == appliance.strip().casefold() for skill in skills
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


def schedule(db: Session, state: CallState) -> dict:
    """Apply one decision within the caller's transaction."""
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
            "final_response": "We will stop calling you. Your appointment is unchanged.",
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
            "final_response": "Your visit is already cancelled.",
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
        response = "Your visit is cancelled."
    else:
        if intent not in {"confirm", "reschedule"}:
            return handoff("The customer has not confirmed a booking choice.")
        result = allocate(db, state, visit, technicians)
        if result:
            return result
        moved = old_slot != visit.time_slot or previous is None or visit.technician_id != previous.id
        reason = "A qualified technician is available for the requested hour."
        response = f"Your visit is {'rescheduled' if moved else 'confirmed'} for {visit.time_slot} tomorrow."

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

    eligible = [t for t in technicians if qualified(t, appliance)]
    if not eligible:
        return handoff("No active technician has the required appliance skill.")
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
    if not available[slot]:
        alternatives = [hour for hour, choices in available.items() if choices and hour != visit.time_slot]
        if not alternatives:
            return handoff("The requested hour is full and no alternative is available.")
        return {
            "next_action": "await_details",
            "call_stage": "details",
            "booking_status": visit.status,
            "preferred_time_slot": None,
            "customer_confirmed": False,
            "available_slots": alternatives,
            "decision_reason": "All qualified technicians are booked for the requested hour.",
            "final_response": f"That hour is full. Would you like {', '.join(alternatives)} instead?",
        }
    visit.technician_id = available[slot][0].id
    visit.time_slot = slot
    visit.appliance = appliance
    visit.problem_description = problem
    visit.customer.landmark = landmark
    visit.status = "confirmed"
    return None
