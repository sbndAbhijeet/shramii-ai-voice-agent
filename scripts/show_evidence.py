"""Display a temporary schedule and the saved audit records for the two LangSmith runs."""

from pathlib import Path
from pprint import pprint

from sqlalchemy import text

from backend.agents.calling_agent import start_call
from backend.database.mongo_logger import get_call_events
from backend.database.mongodb import get_collection
from backend.graph.workflow import build_workflow, run_turn
from backend.models.schemas import CustomerInput, DetailExtraction
from scripts.demo_fixture import demo_sessions


BOOKING_CALL = "e175f810-a729-4a2a-a311-1b093d2b20f4"
HANDOFF_CALL = "4b09278d-bb06-46ad-9f13-e76f5ba0c52e"
SCHEDULE_SQL = Path(__file__).resolve().parents[1] / "docs" / "sql_queries.sql"


def show_schedule() -> None:
    """Use controlled extraction so the schedule demo needs no model request."""
    details = DetailExtraction(
        appliance="AC", problem_description="Not cooling",
        landmark="Bus stop", preferred_time_slot="9 to 10 AM",
    )
    with demo_sessions() as sessions:
        events = []
        def logger(**event):
            events.append(event)

        graph = build_workflow(sessions, extractor=lambda _: details, logger=logger)
        for visit_id, replies in [(1, ["1", "AC not cooling near the bus stop, 9 to 10 AM"]), (2, ["2"])]:
            state = start_call(visit_id, sessions, logger=logger)
            for message in replies:
                reply = CustomerInput(call_id=state["call_id"], message=message)
                state = run_turn(graph, state, reply)
            print(state["final_response"], state["decision_reason"])

        with sessions() as db:
            print("\nPostgreSQL demo schedule")
            rows = db.execute(text(SCHEDULE_SQL.read_text(encoding="utf-8"))).mappings().all()
            assert {row["status"] for row in rows} == {"confirmed", "scheduled"}
            for row in rows:
                print(row["technician"], row["visit_date"], row["time_slot"], row["status"], row["appliance"])
            print("\nSaved responses")
            for row in db.execute(text("SELECT visit_id, raw_input, outcome FROM call_responses ORDER BY id")):
                print(*row)


def show_audit() -> None:
    print("\nMongoDB events from the two traced calls")
    for call_id, outcome in [(BOOKING_CALL, "agent_decision"), (HANDOFF_CALL, "human_handoff")]:
        events = get_call_events(call_id)
        if not events:
            print(f"Call {call_id} is absent from this MongoDB instance.")
            continue
        assert events[-1]["event_type"] == outcome
        print(call_id, [event["event_type"] for event in events])
        for event in events:
            if event["event_type"] in {"detail_extraction", outcome}:
                pprint(event)

    print("\nHuman handoff query")
    query = {"event_type": "human_handoff"}
    projection = {"_id": 0, "call_id": 1, "payload.reason": 1}
    handoffs = list(get_collection("call_events").find(query, projection))
    print("Total handoffs", len(handoffs))
    for event in handoffs:
        pprint(event)


if __name__ == "__main__":
    show_schedule()
    show_audit()
