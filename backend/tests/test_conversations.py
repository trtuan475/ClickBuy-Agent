"""Lưu cuộc trò chuyện + số đo cá nhân (Postgres thật, Agent/LLM giả)."""
import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from agent.agent import ShoppingAgent
from app import main
from app.db import SessionLocal, engine
from app.models import Conversation, User
from app.sessions import SessionStore
from tests.test_agent import ITEMS, FakeLLM, FakeProvider

EMAIL = "conv-a@example.com"


@pytest.fixture
def api(monkeypatch):
    try:
        engine.connect().close()
    except Exception:
        pytest.skip("Postgres chưa chạy")
    cids = [uuid.uuid4().hex, uuid.uuid4().hex]

    def clean():
        with SessionLocal() as s:
            s.execute(delete(Conversation).where(Conversation.client_id.in_(cids)))
            s.execute(delete(User).where(User.email == EMAIL))
            s.commit()

    clean()
    monkeypatch.setattr(main, "make_providers", lambda db: [FakeProvider(ITEMS)])
    store = SessionStore(lambda: ShoppingAgent(FakeLLM(), main.ToolBox([]), model="fake"))
    main.app.dependency_overrides[main.get_sessions] = lambda: store
    with TestClient(main.app) as c:
        yield c, store, cids
    main.app.dependency_overrides.clear()
    clean()


def ask(c, cid, msg="áo khoác trắng 700k", session_id=None, headers=None):
    r = c.post("/chat/stream", json={"message": msg, "session_id": session_id},
               headers={"X-Client-Id": cid, **(headers or {})})
    events = [b for b in r.text.strip().split("\n\n")]
    return json.loads(events[0].split("data: ", 1)[1])["session_id"]


def test_conversation_saved_listed_and_private(api):
    c, store, (cid, other) = api
    sid = ask(c, cid)
    lst = c.get("/conversations", headers={"X-Client-Id": cid}).json()
    assert [x["id"] for x in lst] == [sid] and lst[0]["title"] == "áo khoác trắng 700k"
    conv = c.get(f"/conversations/{sid}", headers={"X-Client-Id": cid}).json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    assert [p["ref"] for p in conv["messages"][1]["products"]] == ["P1", "P2"]
    assert conv["messages"][1]["query"]["product_type"] == "áo khoác"
    # trình duyệt khác: không xem được, gửi tiếp vào id đó -> mở cuộc mới
    assert c.get(f"/conversations/{sid}", headers={"X-Client-Id": other}).status_code == 404
    assert ask(c, other, session_id=sid) != sid


def test_conversation_restored_after_restart(api):
    c, store, (cid, _) = api
    sid = ask(c, cid)
    store.drop(sid)                                       # như server khởi động lại: mất session trong RAM
    assert ask(c, cid, msg="còn mẫu khác không", session_id=sid) == sid
    _, chat = store.get_or_create(sid)
    assert "P1" in chat.agent.tools.registry.by_ref       # mã P1.. khôi phục từ DB
    msgs = c.get(f"/conversations/{sid}", headers={"X-Client-Id": cid}).json()["messages"]
    assert len(msgs) == 4


def test_claim_profile_and_delete(api):
    c, store, (cid, _) = api
    sid = ask(c, cid)
    tok = c.post("/auth/register", json={"email": EMAIL, "password": "matkhau123"}).json()["access_token"]
    auth = {"Authorization": f"Bearer {tok}"}
    assert c.post("/conversations/claim", headers={**auth, "X-Client-Id": cid}).status_code == 204
    assert [x["id"] for x in c.get("/conversations", headers=auth).json()] == [sid]    # máy khác, cùng tài khoản

    empty = {"height_cm": None, "weight_kg": None, "gender": None, "fit_pref": None, "chest_cm": None,
             "waist_cm": None, "hip_cm": None}
    assert c.get("/me/profile", headers=auth).json() == empty
    body = {**empty, "height_cm": 170, "weight_kg": 60, "gender": "nữ", "fit_pref": "rộng", "chest_cm": 86}
    assert c.put("/me/profile", json=body, headers=auth).json() == body
    assert c.get("/me/profile", headers=auth).json() == body
    assert c.put("/me/profile", json={**body, "height_cm": 70}, headers=auth).status_code == 422
    assert c.put("/me/profile", json={**body, "fit_pref": "chật"}, headers=auth).status_code == 422
    assert c.delete("/me/profile", headers=auth).status_code == 204
    assert c.get("/me/profile").status_code == 401

    assert c.delete(f"/conversations/{sid}", headers=auth).status_code == 204
    assert c.get("/conversations", headers=auth).json() == []
