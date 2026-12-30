import pytest

from backend.agents.detail_agent import process_details
from backend.models.schemas import DetailExtraction
from backend.rag import faq


def ask(question, **prior):
    state = {
        "call_id": "faq-test",
        "booking_id": 1,
        "latest_customer_input": question,
        "conversation_history": [{"role": "customer", "content": question}],
        **prior,
    }
    extracted = process_details(state, DetailExtraction(intent="question", faq_question=question))
    assert extracted["next_action"] == "rag"
    events = []
    result = faq.rag_agent({**state, **extracted}, logger=lambda **event: events.append(event))
    assert events[0]["payload"]["source"] == result["faq_source"]
    assert events[0]["payload"]["next_action"] == result["next_action"]
    assert result["conversation_history"][-1]["content"] == result["final_response"]
    return {**state, **extracted, **result}


@pytest.mark.parametrize("question", [
    "What is the inspection fee?",
    "  HOW MUCH is the visit charge, please? ",
    "जाँच का कितना खर्च है?",
])
def test_retrieved_inspection_price(question):
    result = ask(question)
    assert result["faq_source"] == "inspection_fee"
    assert "₹199" in result["final_response"]
    assert result["next_action"] == "await_input"


def test_question_preserves_rescheduling_context():
    result = ask("What are the visit hours?", call_stage="details", intent="reschedule")
    assert result["intent"] == "reschedule"
    assert result["next_action"] == "await_details"
    assert result["faq_source"] == "visit_hours"


@pytest.mark.parametrize("question", [
    "How much will the repair cost?",
    "What is the inspection fee and total repair cost?",
    "मरम्मत में कितना खर्च आएगा?",
    "Do you provide a warranty?",
])
def test_unsupported_question_escalates_without_a_quote(question):
    result = ask(question)
    assert result["next_action"] == "human_handoff"
    assert result["handoff_required"]
    assert result["faq_source"] is None
    assert "₹" not in result["final_response"]


def test_unavailable_knowledge_base_escalates(monkeypatch, tmp_path):
    monkeypatch.setattr(faq, "FAQ_PATH", tmp_path / "missing.json")
    result = ask("Inspection fee?")
    assert result["next_action"] == "human_handoff"
    assert result["handoff_reason"] == "The FAQ could not be read."

def test_contextual_parts_policy():
    assert ask("Does that include parts?", previous_faq="inspection_fee")["faq_source"] == "parts_policy"
    assert ask("Does that include parts?")["next_action"] == "await_input"
    assert ask("Does that include parts and free installation?", previous_faq="inspection_fee")["next_action"] == "human_handoff"
