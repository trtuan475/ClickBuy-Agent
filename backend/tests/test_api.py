"""Test API FastAPI với Agent giả (không gọi LLM/AccessTrade thật)."""
import json

import pytest
from fastapi.testclient import TestClient

from agent.agent import ShoppingAgent
from app import main
from app.sessions import SessionStore
from tests.test_agent import ITEMS, FakeLLM, FakeProvider


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "init_db", lambda: None)                       # không cần DB thật
    monkeypatch.setattr(main, "make_providers", lambda db: [FakeProvider(ITEMS)])
    monkeypatch.setattr(main, "open_db", lambda: __import__("contextlib").nullcontext())
    store = SessionStore(lambda: ShoppingAgent(FakeLLM(), main.ToolBox([]), model="fake"))
    main.app.dependency_overrides[main.get_sessions] = lambda: store
    with TestClient(main.app) as c:
        yield c, store
    main.app.dependency_overrides.clear()


def test_chat_returns_text_and_cards(client):
    c, store = client
    r = c.post("/chat", json={"message": "áo khoác trắng 700k"})
    assert r.status_code == 200
    body = r.json()
    assert body["text"] == "Có 2 sản phẩm: [P1]"
    assert [p["ref"] for p in body["products"]] == ["P1", "P2"]
    assert body["products"][0]["url"].startswith("https://shop.tiktok.com/")
    assert body["products"][0]["unmatched_attributes"] == ["trắng"]
    assert [p["price"] for p in body["products"]] == sorted(p["price"] for p in body["products"])
    assert body["session_id"] and len(store) == 1


def test_chat_reuses_session(client):
    c, store = client
    sid = c.post("/chat", json={"message": "áo khoác"}).json()["session_id"]
    c.post("/chat", json={"message": "áo khoác", "session_id": sid})
    assert len(store) == 1
    assert len(store.get_or_create(sid)[1].agent.messages) > 5   # lịch sử 2 lượt


def test_chat_validates_input(client):
    c, _ = client
    assert c.post("/chat", json={"message": ""}).status_code == 422
    assert c.post("/chat", json={"message": "x" * 501}).status_code == 422


def parse_sse(raw: str):
    out = []
    for block in raw.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_chat_stream_event_order(client):
    c, _ = client
    r = c.post("/chat/stream", json={"message": "áo khoác trắng 700k"})
    assert r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    assert [e for e, _ in events] == ["session", "delta", "reset", "status", "query", "products", "delta", "delta",
                                      "answer", "done"]
    data = dict(events)                                   # mỗi loại sự kiện -> payload cuối cùng
    assert len(data["products"]["products"]) == 2
    assert data["answer"]["text"] == "Có 2 sản phẩm: [P1]"
    assert "".join(d["text"] for e, d in events[6:8]) == data["answer"]["text"]   # các mảnh ghép lại = câu đầy đủ
    assert "product_type" in data["query"]["query"]                 # điều kiện tìm cho ô "Bạn đang tìm"
    card = data["products"]["products"][0]
    assert "size_info" in card and "in_stock" in card


def test_chat_stream_reports_errors(client):
    c, store = client

    class Boom:
        chat = type("C", (), {"completions": type("X", (), {"create": staticmethod(lambda **k: 1 / 0)})()})()

    store.agent_factory = lambda: ShoppingAgent(Boom(), main.ToolBox([]), model="fake")
    events = parse_sse(c.post("/chat/stream", json={"message": "áo"}).text)
    assert [e for e, _ in events] == ["session", "error", "done"]


def test_session_store_expires():
    now = [0.0]
    store = SessionStore(lambda: object(), ttl=10, clock=lambda: now[0])
    sid, _ = store.get_or_create(None)
    now[0] = 11
    sid2, _ = store.get_or_create(sid)
    assert sid2 != sid and len(store) == 1


def test_llm_unavailable_message(client):
    from agent.llm import LLMUnavailableError
    c, store = client

    def down(**k):
        raise LLMUnavailableError("all down")

    llm = type("L", (), {"chat": type("C", (), {"completions": type("X", (), {"create": staticmethod(down)})()})()})()
    store.agent_factory = lambda: ShoppingAgent(llm, main.ToolBox([]), model="fake")
    events = parse_sse(c.post("/chat/stream", json={"message": "áo"}).text)
    assert events[1] == ("error", {"message": "Máy chủ AI tạm thời không phản hồi. Vui lòng thử lại sau ít phút."})


def test_card_size_info_reads_title():
    info = main.card_size_info("ZAAGAT Áo Phao Lót Lông Cừu Form Boxy Chống Rét Đại Hàn Khoác Nam Nữ Size M L XL")
    assert info["fit"] == "rộng" and info["sizes"] == ["M", "L", "XL"] and info["for_gender"] == "unisex"
    assert main.card_size_info("Áo khoác phao có mũ") == {}
