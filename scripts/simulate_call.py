"""Run a text call against a mock visit in the local databases."""

import argparse

from backend.agents.calling_agent import start_call
from backend.graph.workflow import build_workflow, run_turn
from backend.models.schemas import CustomerInput


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("visit_id", type=int, help="ID of an active mock visit")
    parser.add_argument("--language", choices=["en","hi","hinglish"], default="en")
    args = parser.parse_args()
    try:
        state = start_call(args.visit_id, language=args.language)
    except ValueError as exc:
        parser.error(str(exc))

    graph = build_workflow()
    print(f"Call {state['call_id']}")
    print("Press Enter on an empty line to simulate no answer.")
    print("Agent:", state["final_response"])
    while state["next_action"] in {"await_input", "await_details"}:
        try:
            message = input("Customer: ").strip()
        except EOFError:
            break
        reply = CustomerInput(
            call_id=state["call_id"],
            message=message,
            input_type="text" if message else "no_answer",
        )
        state = run_turn(graph, state, reply)
        if state["final_response"]:
            print("Agent:", state["final_response"])
        print("Next action:", state["next_action"])
        if state.get("decision_reason"):
            print("Reason:", state["decision_reason"])


if __name__ == "__main__":
    main()
