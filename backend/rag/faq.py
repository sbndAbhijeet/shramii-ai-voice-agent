"""Retrieve an approved answer from the local, bilingual demo FAQ."""

import json
import re
from pathlib import Path

from langchain_core.documents import Document

from backend.graph.state import CallState


FAQ_PATH = Path(__file__).resolve().parents[2] / "data" / "knowledge_base" / "faq.json"


def normalize(question: str) -> str:
    """Ignore punctuation and spacing while preserving Hindi vowel marks."""
    words = re.sub(r"[?!.,।]", " ", question.casefold())
    text = " ".join(words.split())
    return text.removeprefix("please ").removesuffix(" please")


def retrieve(question: str) -> Document | None:
    """Match a whole question so a partial match cannot answer a different request."""
    query = normalize(question)
    entries = json.loads(FAQ_PATH.read_text(encoding="utf-8"))
    for entry in entries:
        for language in ("en", "hi"):
            section = entry[language]
            if any(query == normalize(example) for example in section["questions"]):
                return Document(
                    page_content=section["answer"],
                    metadata={"source": FAQ_PATH.name, "id": entry["id"], "language": language},
                )
    return None


def rag_agent(state: CallState, logger=None) -> dict:
    """Answer one FAQ turn or request human help, without changing a booking."""
    if logger is None:
        from backend.database.mongo_logger import log_call_event
        logger = log_call_event

    question = state["latest_customer_input"]
    try:
        evidence = retrieve(question)
        reason = "No approved FAQ answer covers this question."
    except (OSError, ValueError, KeyError, TypeError):
        evidence = None
        reason = "The FAQ could not be read."

    result = {"current_agent": "rag", "faq_source": None}
    if evidence:
        in_details = state.get("call_stage") == "details"
        result.update(
            next_action="await_details" if in_details else "await_input",
            final_response=evidence.page_content,
            faq_source=evidence.metadata["id"],
            decision_reason="The question matched an approved FAQ entry.",
        )
    else:
        message = "I don't have that information. I'll connect you with a human agent."
        if re.search(r"[\u0900-\u097f]", question):
            message = "मेरे पास यह जानकारी नहीं है। मैं आपको हमारी टीम के एक सदस्य से जोड़ूँगा।"
        result.update(
            next_action="human_handoff",
            handoff_required=True,
            handoff_reason=reason,
            decision_reason=reason,
            final_response=message,
        )

    result["conversation_history"] = [
        *state.get("conversation_history", []),
        {"role": "agent", "content": result["final_response"]},
    ]
    logger(
        call_id=state["call_id"],
        event_type="faq_lookup",
        payload={
            "visit_id": state.get("booking_id"),
            "customer_input": question,
            "source": result["faq_source"],
            "agent_response": result["final_response"],
            "reason": result["decision_reason"],
            "next_action": result["next_action"],
        },
    )
    return result
