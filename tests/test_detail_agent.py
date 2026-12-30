from backend.agents.detail_agent import detail_agent
from backend.models.schemas import DetailExtraction
from backend.scheduler.slots import normalize_slot


def test_live_hour_formats():
    for value in ("9 to 10 AM", "9 AM - 10 AM", "सुबह 9 से 10 बजे"):
        assert normalize_slot(value) == "09:00-10:00"
    assert normalize_slot("12 PM to 1 PM") == "12:00-13:00"
    assert normalize_slot("11 AM to 12 PM") == "11:00-12:00"
    for value in ("9 to 10 PM", "9 AM to 10 PM", "9 to 11 AM", "12 AM to 1 AM"):
        assert normalize_slot(value) is None


def run(reply: str, extraction: DetailExtraction, **prior):
    events = []
    state = {"call_id": "offline-test", "latest_customer_input": reply,
             "conversation_history": [], "customer_confirmed": True, **prior}
    result = detail_agent(state, extractor=lambda _: extraction,
                          logger=lambda **event: events.append(event))
    assert len(events) == 1
    assert events[0]["payload"]["next_action"] == result["next_action"]
    return result


def test_english_and_hindi_details():
    for reply in ("AC not cooling, near temple, 10-12", "एसी ठंडा नहीं कर रहा, मंदिर के पास, 10-12"):
        result = run(reply, DetailExtraction(appliance="AC", problem_description="Not cooling",
                                            landmark="Temple", preferred_time_slot="10-11"))
        assert result["next_action"] == "decision_agent"
        assert result["customer_landmark"] == "Temple"
        assert result["preferred_time_slot"] == "10:00-11:00"


def test_multi_hour_range_needs_clarification():
    result = run("I prefer 10 to 12", DetailExtraction(preferred_time_slot="10 to 12"))
    assert result["preferred_time_slot"] is None
    assert result["next_action"] == "await_details"


def test_latest_unavailability_overrides_confirmation():
    result = run("Actually, I will not be home", DetailExtraction(customer_available=False))
    assert result["customer_confirmed"] is False
    assert result["next_action"] == "await_details"


def test_ambiguous_time_clears_prior_slot():
    result = run("Maybe after lunch", DetailExtraction(ambiguous_time=True), preferred_time_slot="10-12")
    assert result["preferred_time_slot"] is None
    assert result["next_action"] == "await_details"


def test_hazard_and_opt_out_backups():
    assert run("There is a burning smell", DetailExtraction())["next_action"] == "human_handoff"
    result = run("Do not call me again", DetailExtraction())
    assert result["do_not_call"] is True
    assert result["next_action"] == "decision_agent"


def test_question_and_missing_details():
    assert run("What will repair cost?", DetailExtraction(intent="question", faq_question="Repair cost"))["next_action"] == "rag"
    assert run("My AC is broken", DetailExtraction(appliance="AC"))["next_action"] == "await_details"


def test_extraction_failure_hands_off():
    result = detail_agent({"call_id": "offline-test", "latest_customer_input": "hello"},
                          extractor=lambda _: (_ for _ in ()).throw(ValueError("bad output")),
                          logger=lambda **_: None)
    assert result["next_action"] == "human_handoff"

def test_repeated_unrelated_topic_hands_off_without_lookup():
    first = run("Cricket score?", DetailExtraction(intent="question", unrelated=True))
    assert first["next_action"] == "await_details"
    second = run("Football score?", DetailExtraction(intent="question", unrelated=True), unrelated_count=1)
    assert second["next_action"] == "human_handoff"
