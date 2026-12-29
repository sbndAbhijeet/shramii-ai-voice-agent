"""Run live Groq calls with temporary PostgreSQL rows and real MongoDB audit events."""

from sqlalchemy import select

from backend.agents.calling_agent import start_call
from backend.database.models import CallResponse, Visit
from backend.database.mongo_logger import get_call_events
from backend.graph.workflow import build_workflow, run_turn
from backend.models.schemas import CustomerInput
from scripts.demo_fixture import demo_sessions


def check_call(label: str, messages: list[str], expected_status: str) -> None:
    with demo_sessions() as sessions:
        graph = build_workflow(sessions)
        state = start_call(1, sessions)
        for message in messages:
            state = run_turn(graph, state, CustomerInput(call_id=state["call_id"], message=message))
            print(label, state["next_action"], state["final_response"])

        events = get_call_events(state["call_id"])
        types = [event["event_type"] for event in events]
        print("Audit events:", types)
        assert types.count("call_response") == len(messages)
        assert any(event["payload"].get("extraction") for event in events)
        with sessions() as db:
            visit = db.get(Visit, 1)
            assert visit.status == expected_status
            assert db.scalars(select(CallResponse.raw_input).order_by(CallResponse.id)).all() == messages
            if expected_status == "confirmed":
                assert state["next_action"] == "end_call"
                assert visit.time_slot == "09:00-10:00"
                assert visit.customer.landmark == state["customer_landmark"]
                assert visit.problem_description == state["problem_description"]
                assert types.count("agent_decision") == 1
            else:
                assert state["next_action"] == "human_handoff"
                assert "faq_lookup" in types and types.count("human_handoff") == 1
                assert "₹" not in state["final_response"]


if __name__ == "__main__":
    check_call("English", ["1", "My AC is not cooling. I live near the bus stop. 9 to 10 AM works."], "confirmed")
    check_call("Hindi", ["1", "मेरा एसी ठंडा नहीं कर रहा है। घर बस स्टॉप के पास है। सुबह 9 से 10 बजे आएं।"], "confirmed")
    check_call("Repair price", ["How much will the repair cost?"], "pending")
