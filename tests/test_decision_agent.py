"""Exercise the actual seed and constraints in an isolated PostgreSQL transaction."""

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.agents.calling_agent import process_input, start_call
from backend.agents.decision_agent import decision_agent
from backend.agents.detail_agent import process_details
from backend.database.models import Technician, Visit, WaitingList
from backend.database.postgres import Base, engine
from backend.models.schemas import DetailExtraction
from backend.scheduler.booking import qualified
from scripts.seed_data import seed_database


@pytest.fixture
def sessions():
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            # The first temp table initializes pg_temp. Only this connection sees the fixture.
            connection.execute(text("CREATE TEMP TABLE fixture_marker (id integer)"))
            connection.execute(text("SET LOCAL search_path TO pg_temp"))
            Base.metadata.create_all(connection)
            factory = sessionmaker(bind=connection, autoflush=False, join_transaction_mode="create_savepoint")
            seed_database(factory)
            yield factory
        finally:
            transaction.rollback()


def decide(sessions, **changes):
    events = []
    state = {
        "call_id": "test-call",
        "booking_id": 1,
        "intent": "confirm",
        "appliance": "AC",
        "problem_description": "Not cooling",
        "customer_landmark": "Near the temple",
        "preferred_time_slot": "09:00-10:00",
        **changes,
    }
    result = decision_agent(state, sessions, logger=lambda **event: events.append(event))
    assert events[0]["payload"]["reason"] == result["decision_reason"]
    return result


def test_confirm_and_repeat(sessions):
    assert decide(sessions)["booking_status"] == "confirmed"
    assert decide(sessions)["promoted_visit_id"] is None
    with sessions() as db:
        visits = db.scalars(select(Visit)).all()
        assert len(visits) == 10
        assert all(qualified(visit.technician, visit.appliance) for visit in visits)
        assert db.get(Visit, 1).customer.landmark == "Near the temple"


def test_full_hour_requires_new_choice_before_rescheduling(sessions):
    result = decide(sessions, intent="reschedule", preferred_time_slot="10:00-11:00")
    assert result["next_action"] == "await_details"
    assert result["available_slots"] == ["12:00-13:00"]
    assert result["preferred_time_slot"] is None
    with sessions() as db:
        visit = db.get(Visit, 1)
        assert (visit.status, visit.time_slot) == ("pending", "09:00-10:00")
        assert db.get(WaitingList, 1).status == "waiting"

    result = decide(sessions, intent="reschedule", preferred_time_slot="12:00-13:00")
    with sessions() as db:
        visit = db.get(Visit, 1)
        assert (visit.status, visit.time_slot, visit.technician_id) == ("confirmed", "12:00-13:00", 2)
        replacement = db.get(Visit, result["promoted_visit_id"])
        assert (replacement.technician_id, replacement.time_slot) == (1, "09:00-10:00")
        assert replacement.status == db.get(WaitingList, 1).status == "scheduled"


def test_cancellation_promotes_only_first_eligible_customer_once(sessions):
    with sessions.begin() as db:
        db.get(WaitingList, 1).appliance = "Microwave"
        db.get(WaitingList, 2).preferred_slot = "09:00-10:00"
        db.get(WaitingList, 3).preferred_slot = "09:00-10:00"
    result = decide(sessions, intent="cancel")
    assert decide(sessions, intent="cancel")["promoted_visit_id"] is None
    with sessions() as db:
        assert db.get(Visit, 1).status == "cancelled"
        replacement = db.get(Visit, result["promoted_visit_id"])
        assert replacement.customer_id == db.get(WaitingList, 2).customer_id
        assert db.get(WaitingList, 1).status == db.get(WaitingList, 3).status == "waiting"
        assert db.get(WaitingList, 2).status == "scheduled"


def test_failed_promotion_rolls_back_cancellation_and_waiting_entry(sessions):
    with sessions.begin() as db:
        # Force the replacement to violate the visit priority constraint.
        db.get(WaitingList, 1).priority = "invalid"
    with pytest.raises(IntegrityError):
        decide(sessions, intent="cancel")
    with sessions() as db:
        assert db.get(Visit, 1).status == "pending"
        assert db.get(WaitingList, 1).status == "waiting"
        assert len(db.scalars(select(Visit)).all()) == 10


def test_inactive_and_unqualified_technicians_are_excluded(sessions):
    with sessions.begin() as db:
        db.get(Technician, 2).is_active = False
    result = decide(sessions, appliance="Refrigerator", preferred_time_slot="12:00-13:00")
    assert result["next_action"] == "human_handoff"
    with sessions() as db:
        assert db.get(Visit, 1).status == "pending"


def test_opt_out_stops_future_calls_without_cancellation(sessions):
    state = start_call(1, sessions, logger=lambda **event: None)
    reply = process_input({**state, "latest_customer_input": "Do not call me again"})
    assert decide(sessions, **reply)["do_not_call"]
    with pytest.raises(ValueError, match="opted out"):
        start_call(1, sessions, logger=lambda **event: None)
    with sessions() as db:
        assert db.get(Visit, 1).status == "pending"


def test_unavailability_clears_stale_slot(sessions):
    state = {"latest_customer_input": "Actually, I will not be home", "preferred_time_slot": "09:00-10:00"}
    result = process_details(state, DetailExtraction(customer_available=False))
    assert result["preferred_time_slot"] is None
    assert result["next_action"] == "await_details"
    assert decide(sessions, **result)["next_action"] == "human_handoff"
    with sessions() as db:
        assert db.get(Visit, 1).status == "pending"
