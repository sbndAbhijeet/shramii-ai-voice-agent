import pytest
from fastapi import HTTPException
from backend.api import phone


def transfer():
    return {"revision": 2, "state": {"next_action":"human_handoff","call_id":"mock",
            "booking_id":1,"conversation_history":[],"handoff_reason":"Unknown policy"}}


def test_operator_lifecycle(monkeypatch):
    monkeypatch.setenv("SHRAMII_OPERATOR_KEY","local-test")
    monkeypatch.setattr(phone, "log_call_event", lambda *args: None)
    doc = transfer()
    def act(action, key="local-test", revision=2):
        return phone.advance(doc, phone.Command(action=action, revision=revision,message="Mock answer"), key)
    with pytest.raises(HTTPException):
        act("accept", key="wrong")
    with pytest.raises(HTTPException):
        act("accept", revision=1)
    doc["deadline"] = phone.now().timestamp()+30
    assert act("accept") and "deadline" not in doc
    assert act("operator_reply") and doc["state"]["next_action"] == "await_details"
    with pytest.raises(HTTPException):
        act("operator_reply")
    doc = transfer()
    doc["deadline"] = 1
    assert act("accept") and doc["state"]["next_action"] == "end_call"

def test_phone_catalog_and_call_tokens(sessions, monkeypatch):
    """Use isolated SQL fixtures and fresh mock Mongo calls; never alter existing visits."""
    from fastapi.testclient import TestClient
    from backend.agents.calling_agent import start_call
    from backend.database.models import Visit
    monkeypatch.setattr(phone, "SessionLocal", sessions)
    monkeypatch.setattr(phone, "start_call", lambda visit: start_call(visit, sessions))
    monkeypatch.setattr(phone, "graph", phone.build_workflow(session_factory=sessions))
    with TestClient(phone.app) as client:
        rows = client.get("/visits").json()
        assert len(rows) == 10
        assert len({row["id"] for row in rows}) == 10
        for row in rows:
            response = client.post("/phone", json={"action":"start","visit":row["id"]})
            assert response.status_code == 200
            state = response.json()
            assert state["visit"] == row["id"]
            headers = {"x-call-token":state["token"]}
            wrong = client.post("/phone", headers=headers, json={"action":"reply","keypad":True,"message":"7"})
            assert wrong.json()["stage"] == "await_input"
            ended = client.post("/phone", headers=headers, json={"action":"hangup","revision":1})
            assert ended.json()["stage"] == "end_call"
        missing = client.post("/phone",json={"action":"start","visit":99999})
        assert missing.status_code == 400 and "no longer available" in missing.json()["detail"]
        stale = client.post("/phone",headers={"x-call-token":"stale"},json={"action":"status"})
        assert stale.status_code == 404 and "Start a new call" in stale.json()["detail"]
        with sessions.begin() as db:
            db.get(Visit, rows[0]["id"]).customer.do_not_call = True
        assert rows[0] not in client.get("/visits").json()
