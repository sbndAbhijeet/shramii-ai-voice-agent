"""Retrieve an approved answer from the local, bilingual demo FAQ."""

import json
import re
from backend.language import next_question, say
from pathlib import Path

from langchain_core.documents import Document

from backend.graph.state import CallState


FAQ_PATH = Path(__file__).resolve().parents[2] / "data" / "knowledge_base" / "faq.json"


def normalize(question: str) -> str:
    """Ignore punctuation and spacing while preserving Hindi vowel marks."""
    words = re.sub(r"[?!.,।]", " ", question.casefold())
    text = " ".join(words.split())
    return text.removeprefix("please ").removesuffix(" please")


def retrieve(question: str, output_language: str | None = None) -> Document | None:
    """Match a whole question so a partial match cannot answer a different request."""
    query = normalize(question)
    entries = json.loads(FAQ_PATH.read_text(encoding="utf-8"))
    for entry in entries:
        for language in ("en", "hi", "hinglish"):
            section = entry[language]
            if any(query == normalize(example) for example in section["questions"]):
                return Document(
                    page_content=entry[output_language or language]["answer"],
                    metadata={"source": FAQ_PATH.name, "id": entry["id"], "language": language},
                )
    return None


def rag_agent(state: CallState, logger=None) -> dict:
    """Answer one FAQ turn or request human help, without changing a booking."""
    if logger is None:
        from backend.database.mongo_logger import log_call_event
        logger = log_call_event

    question = state.get("policy_after_lookup") or state["latest_customer_input"]
    # Trust a question span only when the caller actually said it. Never reduce a
    # compound price question to its supported half and imply a total repair quote.
    span = (state.get("detail_extraction") or {}).get("faq_question") or ""
    if span and state.get("detail_extraction") and any(state["detail_extraction"].get(field)
            for field in ("appliance", "landmark", "preferred_time_slot", "problem_description")):
        clauses = [part.strip() for part in re.split(r"[;?!?]|\.\s+", question) if part.strip()]
        # Don't discard another question just because the extractor returned one span.
        if (question.count("?") + question.count("？") <= 1 and
                normalize(span) in {normalize(part) for part in clauses} and len(clauses) > 1):
            question = span
    followup = normalize(question) in {"does that include parts", "does that include replacement parts", "usme parts included hai", "क्या उसमें पुर्जे शामिल हैं"}
    if followup and state.get("previous_faq") in {"inspection_fee", "parts_policy"}:
        question = ("क्या जांच शुल्क में पुर्जे शामिल हैं" if "पुर्जे" in question else
                    "are parts included in the inspection fee")
    try:
        pieces = [re.sub(r"^(?:and|aur|और)\s+", "", part.strip(), flags=re.I) for part in re.split(r"[?？।]+|\s+(?:and|aur|और)\s+", question, flags=re.I)]
        pieces = [part for part in pieces if part.strip()]
        evidence = retrieve(question, state.get("language"))
        if not evidence and len(pieces) > 1:
            matches = [retrieve(part, state.get("language")) for part in pieces]
            if all(matches):
                evidence = matches[0]
                # The inspection answer already states that parts are separate.
                if {m.metadata["id"] for m in matches} != {"inspection_fee", "parts_policy"}:
                    evidence = Document(page_content=" ".join(dict.fromkeys(m.page_content for m in matches)),
                                        metadata={**evidence.metadata, "id":"+".join(dict.fromkeys(m.metadata["id"] for m in matches))})
                elif matches[0].metadata["id"] != "inspection_fee":
                    evidence = next(m for m in matches if m.metadata["id"] == "inspection_fee")
        reason = "No approved FAQ answer covers this question."
    except (OSError, ValueError, KeyError, TypeError):
        evidence = None
        reason = "The FAQ could not be read."

    result = {"current_agent": "rag", "faq_source": None}
    if evidence:
        in_details = state.get("call_stage") == "details"
        prompt = next_question(state)
        # All details can arrive alongside a question. Answer it first; no implicit booking.
        if in_details and all(state.get(k) for k in ("appliance", "problem_description", "customer_landmark", "preferred_time_slot")):
            prompt = say(state, "checkslot", slots=state["preferred_time_slot"])
            result["confirm_after_faq"] = True
        result.update(
            next_action="await_details" if in_details else "await_input",
            final_response=evidence.page_content + (" " + prompt if in_details else ""),
            faq_source=evidence.metadata["id"],
            decision_reason="The question matched an approved FAQ entry.",
        )
    elif followup:
        result.update(next_action="await_details" if state.get("call_stage") == "details" else "await_input",
                      final_response=say(state,"feeclarify"),
                      decision_reason="The fee referenced by the question is unclear.")
    else:
        message = "I don't have that information. I'll connect you with a human agent."
        if re.search(r"[\u0900-\u097f]", question):
            message = "मेरे पास यह जानकारी नहीं है। मैं आपको हमारी टीम के एक सदस्य से जोड़ूँगा।"
        result.update(
            next_action="human_handoff",
            handoff_required=True,
            handoff_reason=reason,
            decision_reason=reason,
            final_response=say(state,"unknown") if state.get("language") else message,
        )

    if state.get("policy_after_lookup"):
        # Keep both tool results in the final reply, without prompting for unrelated details.
        prefix = state["final_response"]
        if evidence:
            result["final_response"] = evidence.page_content + " " + prefix
        else:
            if state.get("offer_other_times"):
                prefix = prefix.replace(say(state,"no_matching"), say(state,"no_window"))
            elif state.get("awaiting_slot_choice") and state.get("available_slots"):
                slots = ", ".join(state["available_slots"])
                prefix = prefix.replace(say(state,"available",slots=slots), say(state,"available_info",slots=slots))
            result["final_response"] = prefix + " " + result["final_response"]
        result["policy_after_lookup"] = None
    history = state.get("conversation_history", [])
    if state.get("policy_after_lookup") and history and history[-1]["role"] == "agent":
        history = history[:-1]
    result["conversation_history"] = [
        *history,
        {"role": "agent", "content": result["final_response"]},
    ]
    logger(
        call_id=state["call_id"],
        event_type="faq_lookup",
        payload={
            "visit_id": state.get("booking_id"),
            "customer_input": state["latest_customer_input"],
            "source": result["faq_source"],
            "agent_response": result["final_response"],
            "reason": result["decision_reason"],
            "next_action": result["next_action"],
        },
    )
    return result
