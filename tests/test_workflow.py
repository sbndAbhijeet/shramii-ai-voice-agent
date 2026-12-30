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

def test_availability_query_preserves_reservation(call, sessions):
    respond, _ = call
    respond("3")
    state = respond("My air conditioner is broken near temple; which slots are available?", DetailExtraction(
        intent="question", appliance="air conditioner", problem_description="Broken", landmark="Temple"))
    assert "09:00-10:00" in state["available_slots"]
    assert_pending(sessions)
    assert respond("maybe", DetailExtraction())["next_action"] == "await_details"
    assert_pending(sessions)
    assert respond("Book 09:00-10:00", DetailExtraction())["booking_status"] == "confirmed"

@pytest.mark.parametrize("ordinal,index", [("first one",0),("last one",-1),("pehla wala",0),("aakhri wala",-1)])
def test_offer_order_and_existing_booking(call, sessions, ordinal, index):
    respond, _ = call
    pending = respond("Mera pehle se koi slot booked hai?")
    assert "not yet confirmed" in pending["final_response"]
    evening = respond("Any evening slots?", DetailExtraction(asks_availability=True))
    assert evening["available_slots"] == [] and "09:00" not in evening["final_response"]
    offers = respond("yes")["available_slots"]
    assert len(offers) > 1
    assert respond("What time is my appointment?")["available_slots"] == offers
    assert "not yet confirmed" in respond("Is my booking still confirmed?")["final_response"]
    final = respond(ordinal)
    assert final["booking_status"] == "confirmed"
    with sessions() as db:
        assert db.get(Visit,1).time_slot == offers[index]


def test_booking_read_is_scoped_and_current(sessions):
    from backend.scheduler.booking import schedule
    with sessions.begin() as db:
        visit = db.get(Visit,1)
        state = dict(booking_id=visit.id, customer_id=visit.customer_id, booking_query=True)
        for status in ("pending","confirmed","cancelled"):
            visit.status = status
            db.flush()
            response = schedule(db,state)["final_response"]
            assert {"pending":"not yet confirmed","confirmed":"is confirmed","cancelled":"no active booking"}[status] in response
        state["booking_id"] = 2
        assert "no active booking" in schedule(db,state)["final_response"]


@pytest.mark.parametrize("question,expected", [
    ("Any morning slots?", ["09:00-10:00"]), ("Any afternoon slots?", ["12:00-13:00"]),
    ("Anything after lunch?", []), ("Anything at 9 pm?", []), ("Anything at 12 pm?", ["12:00-13:00"])
])
def test_filtered_offers(call, question, expected):
    respond,_ = call
    first = respond("What time is my appointment?")
    result = respond(question, DetailExtraction(asks_availability=True))
    assert result["available_slots"] == expected
    assert not result.get("customer_confirmed")


def test_fee_followup_after_booking_query(call, sessions):
    respond,_ = call
    respond("What is the inspection fee?", DetailExtraction(intent="question"))
    respond("What time is my appointment?")
    result = respond("Does that include replacement parts?", DetailExtraction(intent="question"))
    assert result["faq_source"] == "parts_policy"
    assert "separate" in result["final_response"]
    respond("cancel mat karna")
    assert_pending(sessions)

def test_negated_cancel_and_combined_booking_availability(call, sessions):
    respond,_ = call
    respond("3")
    result = respond("Cancel mat karna. What time is my appointment, and what evening slots are open?",
                     DetailExtraction(intent="cancel", asks_booking_status=True, asks_availability=True))
    assert "not yet confirmed" in result["final_response"]
    assert "No eligible slot" in result["final_response"]
    assert result["available_slots"] == []
    assert_pending(sessions)

def test_taken_offer_rechecked_before_commit(call, sessions):
    respond,_ = call
    offers = respond("Which slots are available?", DetailExtraction(asks_availability=True))
    assert offers["available_slots"][-1] == "12:00-13:00"
    with sessions.begin() as db:
        for tech in (2,3):
            db.add(Visit(customer_id=tech, technician_id=tech, visit_date=db.get(Visit,1).visit_date,
                         time_slot="12:00-13:00", appliance="AC", status="pending"))
    assert respond("last one")["next_action"] == "human_handoff"
    assert_pending(sessions)

def test_ordinal_without_offer_never_commits(call, sessions):
    respond,_ = call
    assert respond("pehla wala")["next_action"] == "await_details"
    assert_pending(sessions)

def test_replay_audited_computer_call_and_correction(call, sessions):
    respond, events = call
    for key in ("3","1","1"):
        respond(key, input_type="keypad")
    respond("I am facing computer lagging problem.", DetailExtraction(appliance="computer",problem_description="lagging"))
    respond(" i live near dmart opposite near xyz medical shop. ", DetailExtraction(landmark="dmart opposite near xyz medical shop"))
    for message in ("what slots are available","show me the slots","9-10am"):
        result = respond(message, DetailExtraction(intent="reschedule",preferred_time_slot="9-10am"))
        assert result["next_action"] == "await_details" and not result["available_slots"]
        assert "computer" in result["final_response"] and "AC" in result["final_response"]
        assert_pending(sessions)
    result = respond("Actually fridge nahi, AC hai.",DetailExtraction(appliance="AC"))
    assert not result["appliance_clarification"] and not result["problem_description"]
    respond("It isn't cooling.",DetailExtraction(problem_description="Not cooling"))
    result = respond("Show me the slots.")
    choice = result["available_slots"][-1]
    assert respond("The last one.")["customer_confirmed"]
    with sessions() as db:
        visit=db.get(Visit,1)
        assert (visit.appliance, visit.problem_description, visit.time_slot)==("AC","Not cooling",choice)

def test_mixed_policy_and_availability_uses_both_tools(call,sessions):
    respond,events = call
    msg="What times are free after lunch, and is the visit charge refundable?"
    state=respond(msg,DetailExtraction(asks_availability=True, intent="question",faq_question="is the visit charge refundable?"))
    assert state["next_action"]=="human_handoff"
    assert "No eligible slot" in state["final_response"] and "verified answer" in state["final_response"]
    assert [e["event_type"] for e in events][-3:]==["agent_decision","faq_lookup","human_handoff"]
    assert_pending(sessions)

def test_offer_correction_and_contextual_number(call,sessions):
    respond,_ = call
    respond("Cancel mat karna, bas time change karo.",DetailExtraction(intent="cancel"))
    respond("What slots are available?")
    result=respond("Kal morning nahi, evening mein.",DetailExtraction(intent="reschedule"))
    assert not result["available_slots"] and result["offer_other_times"]
    result=respond("yes")
    slot=result["available_slots"][1]
    assert respond("2")["customer_confirmed"]  # typed option, not keypad cancellation
    with sessions() as db:
        assert db.get(Visit,1).time_slot==slot

def test_generic_paraphrase_ignores_model_invented_hour(call,sessions):
    respond,_=call
    state=respond("When could someone come?",DetailExtraction(asks_availability=True,preferred_time_slot="8-9pm"))
    assert len(state["available_slots"])>1
    state=respond("Is there already a booking under my name?")
    assert state["awaiting_slot_choice"] and "reserved" in state["final_response"]
    assert respond("9-10am",DetailExtraction(preferred_time_slot="9-10am"))["customer_confirmed"]

def test_language_switch_during_offer_does_not_reorder_slots(call,sessions):
    respond,_ = call
    offered=respond("Show me the slots.")["available_slots"]
    state=respond("Hinglish please")
    assert state["language"]=="hinglish" and state["available_slots"]==offered
    state=respond("Visit charge kitna hai?",DetailExtraction(intent="question"))
    assert state["faq_source"]=="inspection_fee" and state["available_slots"]==offered
    assert respond("The last one.")["customer_confirmed"]
    with sessions() as db:
        assert db.get(Visit,1).time_slot==offered[-1]
