"""Loopback, single-worker mock phone demo."""
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock

from backend.language import Language, say
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from backend.database.models import Customer, Visit
from backend.database.postgres import SessionLocal
from backend.scheduler.booking import OCCUPIED
from fastapi.responses import FileResponse, JSONResponse
from pymongo.errors import PyMongoError
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field
from langsmith import tracing_context

from backend.agents.calling_agent import start_call
from backend.database.mongo_logger import log_call_event
from backend.database.mongodb import get_collection
from backend.graph.workflow import build_workflow, run_turn
from backend.models.schemas import CustomerInput

app = FastAPI(docs_url=None, redoc_url=None)
lock = Lock()
graph = build_workflow()
sessions = get_collection("phone_sessions")


@app.exception_handler(PyMongoError)
@app.exception_handler(SQLAlchemyError)
async def storage_failure(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Storage unavailable. Do not repeat a booking until its schedule and audit have been checked."})


class Command(BaseModel):
    language: Language | None = None
    keypad: bool = False
    action: str
    visit: int = 1
    message: str = Field(default="", max_length=1000)
    revision: int = 0


def now():
    return datetime.now(timezone.utc)


def advance(doc, body, operator_key):
    state = doc["state"]
    if body.language:
        state["language"] = body.language
    stage = state["next_action"]
    if body.action == "timeout":
        raise HTTPException(400, "Timeout is server controlled")
    deadline = doc.get("deadline")
    if deadline and now().timestamp() >= deadline and stage == "human_handoff":
        body = Command(action="timeout")
    if body.action == "status":
        return False
    if body.action != "timeout" and doc["revision"] != body.revision:
        raise HTTPException(409, "Refresh before retrying.")
    if body.action == "hangup" and stage != "end_call":
        message = say(state,"hangup")
        state.update(next_action="end_call", decision_reason=message, final_response=message)
        state["conversation_history"].append({"role": "agent", "content": message})
        doc.pop("deadline", None)
        log_call_event(state["call_id"], "call_ended", {"visit_id": state["booking_id"]})
        return True
    if stage in {"human_handoff", "operator_connected"}:
        if body.action in {"accept", "decline", "operator_reply"}:
            secret = os.getenv("SHRAMII_OPERATOR_KEY", "")
            if not secret or not secrets.compare_digest(operator_key.encode(), secret.encode()):
                raise HTTPException(403, "Operator credential required")
        if body.action in {"accept", "decline", "timeout"} and stage == "human_handoff":
            connected = body.action == "accept"
            stage = "operator_connected" if connected else "end_call"
            message = say(state,"accept" if connected else "decline")
        elif body.action == "operator_reply" and stage == "operator_connected" and body.message.strip():
            urgent = "urgent" in state.get("handoff_reason", "").lower()
            stage = "end_call" if urgent else "await_details"
            message = "Operator: " + body.message.strip()
            state.update(handoff_required=False, handoff_reason=None, preferred_time_slot=None,
                         intent="unknown", call_stage="details", awaiting_slot_choice=False)
        elif body.action == "reply" and body.message.casefold().strip() in {"stop calling", "do not call me again", "call mat karo", "दोबारा फोन मत करना", "cancel visit", "cancel transfer"}:
            if body.message.strip().casefold() != "cancel transfer":
                resume = dict(state, next_action="await_input", handoff_required=False)
                reply = CustomerInput(call_id=state["call_id"], message="2" if body.message.strip().casefold()=="cancel visit" else body.message,
                                      input_type="keypad" if body.message.strip().casefold()=="cancel visit" else "text")
                doc["state"] = run_turn(graph, resume, reply)
                doc.pop("deadline", None)
                return True
            stage, message = "end_call", say(state,"stoptransfer")
        else:
            raise HTTPException(409, "Transfer paused. You can cancel transfer, cancel visit, or stop calling.")
        state.update(next_action=stage, final_response=message, decision_reason=message)
        state["conversation_history"].append({"role":"agent","content":message})
        doc.pop("deadline", None)
        log_call_event(state["call_id"], "operator_" + body.action, {"visit_id":state["booking_id"], "agent_response":message})
    else:
        if body.action != "reply" or stage not in {"await_details", "await_input"}:
            raise HTTPException(409, "Call is not accepting that action")
        reply = CustomerInput(call_id=state["call_id"], message=body.message,
                              input_type=("keypad" if body.keypad else "text") if body.message.strip() else "no_answer")
        doc["state"] = run_turn(graph, state, reply)
        if doc["state"]["next_action"] == "human_handoff":
            doc["deadline"] = now().timestamp() + max(1, int(os.getenv("OPERATOR_WAIT_SECONDS", "60")))
    return True


@app.get("/")
def phone():
    return FileResponse(Path(__file__).resolve().parents[2] / "frontend" / "phone.html")


app.mount("/assets", StaticFiles(directory=Path(__file__).resolve().parents[2] / "frontend"), name="assets")


@app.get("/visits")
def available_visits():
    with SessionLocal() as db:
        rows = db.execute(select(Visit.id, Visit.appliance, Visit.time_slot)
                          .join(Customer, Customer.id == Visit.customer_id)
                          .where(Visit.status.in_(OCCUPIED), Customer.do_not_call.is_(False),
                                 Visit.visit_date == datetime.now().date() + timedelta(days=1))
                          .order_by(Visit.id))
        return [dict(id=row.id, appliance=row.appliance, slot=row.time_slot) for row in rows]


@app.post("/phone")
def command(body: Command, request: Request):
    origin = request.headers.get("origin")
    if origin and (request.url.hostname not in {"127.0.0.1", "localhost"} or origin != str(request.base_url).rstrip("/")):
        raise HTTPException(403, "Local demo only")
    with lock, tracing_context(enabled=False):
        if body.action == "start":
            sessions.create_index("expires", expireAfterSeconds=0)
            key = secrets.token_urlsafe(32)
            try:
                if body.visit not in {v["id"] for v in available_visits()}:
                    raise ValueError("This visit is no longer available. Choose another visit from the list.")
                state = start_call(body.visit, language=body.language) if body.language else start_call(body.visit)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            doc = dict(_id=key, scope=os.getenv("SHRAMII_DEMO_SCHEMA","default"), started=now().timestamp(), state=state, revision=0, expires=now()+timedelta(minutes=30))
            sessions.insert_one(doc)
        else:
            key = request.headers.get("x-call-token", "")
            doc = sessions.find_one({"_id": key, "scope":os.getenv("SHRAMII_DEMO_SCHEMA","default"), "expires": {"$gt": now()}})
            if not doc:
                raise HTTPException(404, "Call session expired or belongs to a previous demo. Start a new call.")
            state = doc["state"]
            if doc.get("processing"):
                raise HTTPException(409, "Previous turn unresolved. Check schedule and audit before continuing.")
            # Persist an uncertainty marker before actions that can commit SQL.
            guard = body.action == "reply" and doc["revision"] == body.revision
            if guard:
                sessions.update_one({"_id":key}, {"$set":{"processing":True}})
            try:
                changed = advance(doc, body, request.headers.get("x-operator", ""))
            except HTTPException:
                if guard:
                    sessions.update_one({"_id":key}, {"$unset":{"processing":""}})
                raise
            if changed:
                doc["revision"] += 1
                sessions.replace_one({"_id":key}, doc)
        state = doc["state"]
        events = get_collection("call_events").find({"call_id":state["call_id"]},{"event_type":1}).sort("_id",1)
        return dict(language=state.get("language","en"), visit=state["booking_id"], started=doc.get("started"), faq_source=state.get("faq_source"),
                    summary={k:state.get(k) for k in ("appliance","problem_description","customer_landmark","preferred_time_slot") if state.get(k)},
                    handoff_reason=state.get("handoff_reason"), deadline=doc.get("deadline"), token=key, revision=doc["revision"], stage=state["next_action"],
                    transcript=state["conversation_history"], extraction=state.get("detail_extraction"),
                    reason=state.get("decision_reason"), events=[e["event_type"] for e in events])
