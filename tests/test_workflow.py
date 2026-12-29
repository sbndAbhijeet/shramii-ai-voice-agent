"""Run the eight assignment cases through LangGraph and check the resulting rows."""

import pytest
from sqlalchemy import select

from backend.agents.calling_agent import start_call
from backend.database.models import CallResponse, Visit, WaitingList
from backend.graph.workflow import build_workflow, run_turn
from backend.models.schemas import CustomerInput, DetailExtraction


@pytest.fixture
def call(sessions):
    events = []
    state = start_call(1, sessions, logger=lambda **event: events.append(event))
    current_extraction = None
    graph = build_workflow(
        sessions, extractor=lambda _: current_extraction, logger=lambda **event: events.append(event)
    )

    def respond(message, extraction=None, input_type="text"):
        nonlocal state, current_extraction
        current_extraction = extraction
        reply = CustomerInput(call_id=state["call_id"], message=message, input_type=input_type)
        state = run_turn(graph, state, reply)
        return state

    yield respond, events
    assert state["decision_reason"]
    with sessions() as db:
        responses = db.scalars(select(CallResponse).order_by(CallResponse.id)).all()
        assert [row.raw_input for row in responses] == [
            event["payload"]["customer_input"] or None
            for event in events if event["event_type"] == "call_response"
        ]
        assert all(row.visit_id == 1 for row in responses)
    handoffs = [event for event in events if event["event_type"] == "human_handoff"]
    assert len(handoffs) == int(state["next_action"] == "human_handoff")
    if handoffs:
        assert handoffs[0]["payload"]["reason"] == state["handoff_reason"]


def assert_pending(sessions):
    with sessions() as db:
        visit = db.get(Visit, 1)
        assert (visit.status, visit.time_slot) == ("pending", "09:00-10:00")
        assert db.get(WaitingList, 1).status == "waiting"


def test_wrong_key_retries(call, sessions):
    respond, _ = call
    state = respond("7", input_type="keypad")
    assert state["next_action"] == "await_input"
    assert state["call_outcome"] == "invalid_key"
    assert_pending(sessions)


def test_no_answer_ends_call(call, sessions):
    respond, _ = call
    state = respond("", input_type="no_answer")
    assert state["next_action"] == "end_call"
    assert state["call_outcome"] == "no_answer"
    with pytest.raises(ValueError, match="ended"):
        respond("2")
    assert_pending(sessions)


def test_later_unavailability_overrides_confirmation(call, sessions):
    respond, _ = call
    assert respond("1")["next_action"] == "await_details"
    state = respond("Actually, I will not be home", DetailExtraction(customer_available=False))
    assert state["intent"] == "reschedule"
    assert state["customer_confirmed"] is False
    assert state["next_action"] == "await_details"
    assert_pending(sessions)


def test_repeated_ambiguity_escalates(call, sessions):
    respond, _ = call
    unclear = DetailExtraction(ambiguous_time=True)
    assert respond("Come sometime after lunch, maybe", unclear)["next_action"] == "await_details"
    state = respond("Maybe sometime later", unclear)
    assert state["next_action"] == "human_handoff"
    assert_pending(sessions)


def test_full_slot_waits_for_an_explicit_choice(call, sessions):
    respond, _ = call
    respond("3")
    state = respond("AC not cooling, near the temple, 10-11", DetailExtraction(
        appliance="AC", problem_description="Not cooling", landmark="Temple", preferred_time_slot="10-11"
    ))
    assert state["available_slots"] == ["12:00-13:00"]
    assert_pending(sessions)
    state = respond("Yes, 12-13", DetailExtraction(preferred_time_slot="12-13"))
    assert state["booking_status"] == "confirmed"
    with sessions() as db:
        assert db.get(Visit, 1).time_slot == "12:00-13:00"
        assert db.get(WaitingList, 1).status == "scheduled"


def test_urgent_hazard_escalates(call, sessions):
    respond, _ = call
    state = respond("There is a burning smell", DetailExtraction())
    assert state["next_action"] == "human_handoff"
    assert "Urgent" in state["handoff_reason"]
    assert_pending(sessions)


def test_unknown_repair_price_escalates(call, sessions):
    respond, _ = call
    state = respond("How much will the repair cost?", DetailExtraction(intent="question"))
    assert state["next_action"] == "human_handoff"
    assert "₹" not in state["final_response"]
    assert_pending(sessions)


def test_opt_out_blocks_future_calls(call, sessions):
    respond, _ = call
    assert respond("Do not call me again")["do_not_call"]
    with pytest.raises(ValueError, match="opted out"):
        start_call(1, sessions, logger=lambda **event: None)
    assert_pending(sessions)


def test_confirmation_across_multiple_turns_with_faq(call, sessions):
    respond, _ = call
    respond("1")
    respond("My AC is not cooling", DetailExtraction(appliance="AC", problem_description="Not cooling"))
    state = respond("What is the inspection fee?", DetailExtraction(intent="question"))
    assert state["faq_source"] == "inspection_fee"
    assert state["intent"] == "confirm"
    state = respond("Near the temple, 9-10", DetailExtraction(landmark="Temple", preferred_time_slot="9-10"))
    assert state["next_action"] == "end_call"
    assert state["faq_source"] is None
    assert len(state["conversation_history"]) == 9
    with sessions() as db:
        assert db.get(Visit, 1).status == "confirmed"


def test_cancellation_promotes_waiting_customer(call, sessions):
    respond, _ = call
    state = respond("2")
    with sessions() as db:
        assert db.get(Visit, 1).status == "cancelled"
        assert db.get(Visit, state["promoted_visit_id"]).status == "scheduled"


def test_numeric_landmark_is_text_during_details(call, sessions):
    respond, _ = call
    respond("1")
    state = respond("2", DetailExtraction(landmark="2"))
    assert state["customer_landmark"] == "2"
    assert_pending(sessions)
