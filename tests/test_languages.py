"""Multilingual multi-turn regressions with controlled structured model output."""
import pytest

from backend.agents.calling_agent import start_call
from backend.database.models import Visit
from backend.graph.workflow import build_workflow, run_turn
from backend.language import say
from backend.models.schemas import CustomerInput, DetailExtraction


CASES = [
    (("Yes, but I won't be home in the morning.", "हाँ, लेकिन सुबह मैं घर पर नहीं रहूँगा।", "Haan kar do, lekin subah main ghar pe nahi rahunga."), {"intent":"confirm"}, "unavailable"),
    (("Come later tomorrow, after lunch.", "कल देर से आना, खाने के बाद।", "Kal thoda late aana, lunch ke baad."), {"intent":"reschedule"}, "unclear"),
    (("Don't cancel, just change the time.", "रद्द नहीं, बस समय बदलना है।", "Arre cancel nahi, bas time change karna hai."), {"intent":"cancel"}, "correction"),
    (("The AC runs but doesn't cool.", "AC चल रहा है पर ठंडा नहीं कर रहा।", "AC chal toh raha hai par thanda nahi kar raha."), {"appliance":"AC"}, "symptom"),
    (("How much is the visit charge? Are parts extra?", "विजिट चार्ज कितना है? और पार्ट्स का पैसा अलग लगेगा?", "Visit charge kitna hai? Aur parts ka paisa alag lagega?"), {"intent":"question"}, "fee"),
    (("Not at 10, come after 11.", "10 बजे नहीं, 11 के बाद आना।", "10 baje nahi, 11 ke baad kar do."), {"preferred_time_slot":"11-12"}, "unclear"),
    (("Actually, the original time is fine.", "रहने दो, पुराना समय ही ठीक है।", "Actually rehne do, purana time hi theek hai."), {"intent":"unknown"}, "original"),
]


@pytest.mark.parametrize("language,index", [("en",0),("hi",1),("hinglish",2)])
@pytest.mark.parametrize("phrases,facts,case", CASES)
def test_conversation(sessions, language, index, phrases, facts, case):
    log = lambda **event: None
    state = start_call(1, sessions, log)
    phrase = phrases[index]
    extraction = DetailExtraction(**facts)
    if case == "symptom":
        extraction.problem_description = phrase
    graph = build_workflow(sessions, extractor=lambda _: extraction, logger=log)

    def turn(message):
        nonlocal state
        state = run_turn(graph, state, CustomerInput(call_id=state["call_id"], message=message))

    turn("3" if case == "original" else "1")
    turn({"en":"English please","hi":"Hindi mein bolo","hinglish":"Hinglish please"}[language])
    assert state["language"] == language
    turn(phrase)
    assert state["next_action"] == "await_details"
    assert state["conversation_history"][-1]["content"] == state["final_response"]
    if case == "fee":
        assert state["faq_source"] == "inspection_fee" and "₹199" in state["final_response"]
        assert state["final_response"].endswith(say(state,"appliance"))
    elif case == "original":
        assert state["preferred_time_slot"] == "09:00-10:00"
        assert state["intent"] == "confirm"
    elif case == "symptom":
        assert state["problem_description"] == phrase and state["appliance"] == "AC"
        assert state["final_response"] == say(state,"landmark")
    elif case == "unclear":
        assert state["preferred_time_slot"] is None
        assert state["final_response"] == say(state,"ambiguous")
    else:
        assert state["intent"] == "reschedule" and not state.get("preferred_time_slot")
    with sessions() as db:
        assert db.get(Visit,1).status == "pending"

def test_mixed_faq_preserves_landmark_and_resumes_booking(sessions):
    state = start_call(1, sessions, lambda **_: None, language="hinglish")
    graph = build_workflow(sessions, extractor=lambda _: DetailExtraction(
        landmark="Sai Arcade", appliance="AC", problem_description="Cooling kam hai",
        faq_question="Visit charge kitna hai?"), logger=lambda **_: None)
    for message in ("1", "AC cooling kam hai near Sai Arcade. Visit charge kitna hai?"):
        state = run_turn(graph, state, CustomerInput(call_id=state["call_id"],message=message))
    assert state["customer_landmark"] == "Sai Arcade"
    assert state["faq_source"] == "inspection_fee"
    assert state["final_response"].endswith(say(state,"slot"))
    assert state["next_action"] == "await_details"

@pytest.mark.parametrize("language,yes,no", [("en","yes","no"),("hi","हाँ","नहीं"),("hinglish","haan kar do","nahi")])
@pytest.mark.parametrize("accept", [True, False])
def test_confirm_only_after_mixed_fee_turn(sessions, language, yes, no, accept):
    state = start_call(1, sessions, lambda **_: None, language=language)
    faq = "Visit charge kitna hai?"
    facts = DetailExtraction(appliance="AC", problem_description="No cooling", landmark="Sai Arcade",
                             preferred_time_slot="9-10", faq_question=faq)
    graph = build_workflow(sessions, extractor=lambda _: facts, logger=lambda **_: None)
    def turn(text):
        nonlocal state
        state = run_turn(graph, state, CustomerInput(call_id=state["call_id"], message=text))
    turn("1")
    turn("AC near Sai Arcade, 9-10. " + faq)
    assert state["final_response"].endswith(say(state,"checkslot",slots="09:00-10:00"))
    with sessions() as db:
        assert db.get(Visit,1).status == "pending"
    facts = DetailExtraction()
    turn(yes if accept else no)
    assert not state["confirm_after_faq"]
    with sessions() as db:
        assert db.get(Visit,1).status == ("confirmed" if accept else "pending")
    if not accept:
        assert state["preferred_time_slot"] is None

@pytest.mark.parametrize("choice", ["09:00-10:00 works for me", "09:00-10:00 ठीक है", "09:00-10:00 theek hai"])
def test_conversational_choice_must_name_an_offered_slot(choice):
    from backend.agents.detail_agent import process_details
    state = dict(latest_customer_input=choice, awaiting_slot_choice=True, available_slots=["09:00-10:00"],
                 appliance="AC", customer_landmark="Sai Arcade", problem_description="No cooling")
    result = process_details(state, DetailExtraction())
    assert result["next_action"] == "decision_agent"
    assert result["preferred_time_slot"] == "09:00-10:00"
    state["available_slots"] = ["10:00-11:00"]
    assert process_details(state, DetailExtraction())["next_action"] == "await_details"
