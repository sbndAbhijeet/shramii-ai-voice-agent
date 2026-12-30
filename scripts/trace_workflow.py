"""Capture two private LangSmith traces using isolated mock visits."""

import os
from time import sleep
from uuid import uuid4

import langsmith as ls
from langsmith.utils import LangSmithError, LangSmithNotFoundError

from backend.agents.calling_agent import start_call
from backend.database.models import Visit
from backend.database.mongo_logger import get_call_events
from backend.graph.workflow import build_workflow, run_turn
from backend.models.schemas import CustomerInput
from scripts.demo_fixture import demo_sessions


def failed_extractor(state):
    raise ValueError("Controlled extraction failure for the handoff demonstration")


def capture(client: ls.Client, *, failure: bool, upload_errors: list[Exception], write_only: bool) -> None:
    label = "Extraction failure and handoff" if failure else "Confirmed repair visit"
    run_id = uuid4()
    with demo_sessions() as sessions:
        graph = build_workflow(sessions, extractor=failed_extractor) if failure else build_workflow(sessions)
        state = start_call(1, sessions)
        call_id = state["call_id"]
        with ls.tracing_context(enabled=False):
            state = run_turn(graph, state, CustomerInput(call_id=call_id, message="1"))
        reply = CustomerInput(call_id=call_id, message="My AC is not cooling. I live near the bus stop. 9 to 10 AM works.")
        with ls.tracing_context(enabled=True, client=client, project_name=os.getenv("LANGSMITH_PROJECT")):
            state = run_turn(graph, state, reply, config={
                "run_id": run_id, "run_name": label, "metadata": {"call_id": call_id},
            })
        with sessions() as db:
            assert db.get(Visit, 1).status == ("pending" if failure else "confirmed")
        events = get_call_events(call_id)
        expected_event = "human_handoff" if failure else "agent_decision"
        assert sum(event["event_type"] == expected_event for event in events) == 1
        assert state["next_action"] == ("human_handoff" if failure else "end_call")

    client.flush()
    if upload_errors:
        raise upload_errors[0]
    if write_only:
        print(f"{label} submitted. Run ID {run_id}. Readback requires a key with read access.")
        return
    for _ in range(10):
        try:
            run = client.read_run(run_id, load_child_runs=True)
        except LangSmithNotFoundError:
            sleep(1)
            continue
        children = run.child_runs or []
        if run.end_time and any(child.name == "Extract and validate repair details" for child in children):
            assert any(child.error for child in children) == failure
            print(label, client.get_run_url(run=run))
            return
        sleep(1)
    raise RuntimeError(f"Trace {run_id} was not visible with its extraction step after polling.")


if __name__ == "__main__":
    if not os.getenv("LANGSMITH_API_KEY"):
        raise SystemExit("Set LANGSMITH_API_KEY in .env before capturing traces.")
    write_only = os.environ["LANGSMITH_API_KEY"].startswith("lsv2_tr_")
    upload_errors: list[Exception] = []
    client = ls.Client(tracing_error_callback=upload_errors.append)
    try:
        if not write_only:
            next(iter(client.list_projects(limit=1)), None)
        # Check ingestion with the controlled failure before making a live model call.
        for failure in (True, False):
            capture(client, failure=failure, upload_errors=upload_errors, write_only=write_only)
    except LangSmithError as exc:
        if "403" in str(exc):
            raise SystemExit("LangSmith denied access (HTTP 403). Check the key, region and workspace.") from None
        raise
