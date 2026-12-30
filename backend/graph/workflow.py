"""One LangGraph invocation per customer reply."""

from functools import partial

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from backend.agents.calling_agent import calling_agent
from backend.agents.decision_agent import decision_agent
from backend.agents.detail_agent import detail_agent, extract_with_model
from backend.database.postgres import SessionLocal
from backend.graph.state import CallState
from backend.models.schemas import CustomerInput
from backend.rag.faq import rag_agent


def route(state: CallState) -> str:
    return state["next_action"]


def human_handoff(state: CallState, logger) -> dict:
    """Record a single handoff for any source, retaining the existing reservation."""
    reason = state["handoff_reason"]
    logger(
        call_id=state["call_id"],
        event_type="human_handoff",
        payload={
            "visit_id": state["booking_id"],
            "reason": reason,
            "source": state["current_agent"],
            "customer_input": state["latest_customer_input"],
            "agent_response": state["final_response"],
        },
    )
    return {"decision_reason": reason, "customer_confirmed": False}


def build_workflow(session_factory=SessionLocal, extractor=extract_with_model, logger=None) -> CompiledStateGraph:
    """Use the real agents with injectable database, model and audit dependencies."""
    if logger is None:
        from backend.database.mongo_logger import log_call_event
        logger = log_call_event

    graph = StateGraph(CallState)
    graph.add_node("calling_agent", partial(calling_agent, session_factory=session_factory, logger=logger))
    graph.add_node("detail_agent", partial(detail_agent, extractor=extractor, logger=logger))
    graph.add_node("decision_agent", partial(decision_agent, session_factory=session_factory, logger=logger))
    graph.add_node("rag", partial(rag_agent, logger=logger))
    graph.add_node("human_handoff", partial(human_handoff, logger=logger))
    graph.add_edge(START, "calling_agent")
    graph.add_conditional_edges("calling_agent", route, {
        "rag": "rag",
        "detail_agent": "detail_agent",
        "human_handoff": "human_handoff",
        "decision_agent": "decision_agent",
        "await_input": END,
        "await_details": END,
        "end_call": END,
    })
    graph.add_conditional_edges("detail_agent", route, {
        "await_input": END,
        "decision_agent": "decision_agent",
        "rag": "rag",
        "human_handoff": "human_handoff",
        "await_details": END,
    })
    graph.add_conditional_edges("rag", route, {
        "await_input": END,
        "await_details": END,
        "human_handoff": "human_handoff",
    })
    graph.add_conditional_edges("decision_agent", route, {
        "rag": "rag",
        "await_input": END,
        "await_details": END,
        "end_call": END,
        "human_handoff": "human_handoff",
    })
    graph.add_edge("human_handoff", END)
    return graph.compile()


def run_turn(
    graph: CompiledStateGraph, state: CallState, reply: CustomerInput,
    config: RunnableConfig | None = None,
) -> CallState:
    """Resume from start_call or the previous turn's returned state."""
    if reply.call_id != state["call_id"]:
        raise ValueError("The reply belongs to another call.")
    if state["next_action"] not in {"await_input", "await_details"}:
        raise ValueError("This call has ended.")
    if (reply.input_type == "no_answer") != (not reply.message.strip()):
        raise ValueError("Only a missed call can have an empty reply.")

    # Keep the conversation and collected facts, but clear the preceding turn's result.
    return graph.invoke({
        **state,
        "input_type": reply.input_type,
        "latest_customer_input": reply.message,
        "decision_reason": None,
        "policy_after_lookup": None,
        "booking_query": False,
        "availability_query": False,
        "previous_faq": state.get("faq_source") or state.get("previous_faq"),
        "faq_source": None,
        "detail_extraction": {},
        "available_slots": state.get("available_slots", []) if state.get("awaiting_slot_choice") else [],
    }, config=config)
