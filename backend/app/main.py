"""Backend API cho ClickBuy Agent.

Chạy:  uvicorn app.main:app --reload --port 8000     (trong thư mục backend)
Tài liệu API tự sinh: http://localhost:8000/docs

  GET  /health                          trạng thái DB + model LLM
  POST /chat                            hỏi 1 câu, trả JSON đầy đủ
  POST /chat/stream                     hỏi 1 câu, trả Server-Sent Events theo tiến trình
  GET  /products/{platform}/{item_id}   chi tiết SP + lịch sử giá
  POST /auth/register | /auth/login     tài khoản (trả JWT) ; GET /auth/me
  GET|POST /watchlist, PATCH|DELETE /watchlist/{id}   theo dõi giá (cần đăng nhập)
"""
from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from agent.agent import AgentReply, ShoppingAgent
from agent.images import ImageError, decode_data_url, prepare_image
from agent.llm import LLMUnavailableError, make_client
from agent.sizing import parse_size_info
from agent.tools import ToolBox
from app import auth, conversations, profile, watchlist
from app.conversations import Owner, get_owned, get_owner, save_turn
from app.profile import Profile as ProfileIn
from app.config import settings
from app.db import SessionLocal, engine, init_db
from app.models import Conversation, PriceHistory, Product
from app.sessions import SessionStore
from providers.accesstrade import AccessTradeTikTokProvider

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

TOOL_STATUS = {"search_products": "Đang tìm sản phẩm trên TikTok Shop…",
               "compare_products": "Đang so sánh sản phẩm…",
               "size_advice": "Đang tính size cho bạn…",
               "size_from_chart": "Đang đọc bảng size của shop…"}


def make_providers(db: Session) -> list:
    return [AccessTradeTikTokProvider(db, max_pages=2)]


def default_agent_factory() -> ShoppingAgent:
    return ShoppingAgent(make_client(), ToolBox([]))  # provider gắn theo từng request (cần DB session)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="ClickBuy Agent API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
)
app.state.sessions = SessionStore(default_agent_factory)
app.include_router(auth.router)
app.include_router(watchlist.router)
app.include_router(profile.router)
app.include_router(conversations.router)


get_db = auth.get_db  # dùng chung 1 dependency để test override được ở 1 chỗ


def get_sessions() -> SessionStore:
    return app.state.sessions


# ---------- schema ----------

class ChatRequest(BaseModel):
    message: str = Field(default="", max_length=500)
    session_id: str | None = Field(default=None, max_length=64)
    # ảnh dạng data URL base64 (data:image/jpeg;base64,...), tối đa 8 MB ảnh gốc
    image: str | None = Field(default=None, max_length=12_000_000)
    profile: ProfileIn | None = None   # số đo người dùng đã lưu (trình duyệt gửi kèm) để tư vấn size

    @model_validator(mode="after")
    def _need_text_or_image(self):
        if not self.message.strip() and not self.image:
            raise ValueError("Cần nhập câu hỏi hoặc gửi ảnh")
        return self


class ProductCard(BaseModel):
    ref: str
    platform: str
    item_id: str
    name: str
    price: int
    price_max: int | None = None
    price_before_discount: int | None = None
    discount_pct: int | None = None
    sold: int | None = None
    shop_name: str | None = None
    image_url: str | None = None
    url: str
    matched_attributes: list[str] = []
    unmatched_attributes: list[str] = []
    in_stock: bool | None = None
    size_info: dict = {}     # thông tin size/kiểu dáng đọc từ TÊN sản phẩm (không phải bảng size của shop)


class SizeRow(BaseModel):
    size: str
    parts: dict[str, str] = {}
    verdict: str | None = None


class SizeAdvice(BaseModel):
    """Phần tư vấn size gửi cho UI (lý do chi tiết chỉ để LLM viết câu trả lời)."""
    ref: str | None = None
    name: str | None = None
    height_cm: int | None = None
    weight_kg: int | None = None
    recommended_size: str | None = None
    alternative_size: str | None = None
    chart_size_by_height: str | None = None
    chart_size_by_weight: str | None = None
    fit: str | None = None
    needs_gender: bool = False
    measurements_source: str | None = None   # "saved" = số đo đã lưu, "chat" = người dùng nêu trong câu hỏi
    source: str | None = None                # bảng size của shop (ảnh) hay bảng size chung
    size_table: list[SizeRow] = []           # các size mặc thế nào (chỉ khi có bảng size của shop)
    fit_pref: str | None = None


def size_payload(advice: dict) -> dict:
    return SizeAdvice(**{k: advice.get(k) for k in SizeAdvice.model_fields if advice.get(k) is not None}).model_dump()


class ChatResponse(BaseModel):
    session_id: str
    text: str
    products: list[ProductCard]
    model: str | None = None


def card_size_info(name: str) -> dict:
    i = parse_size_info(name)
    wr = i["weight_range"]
    out = {"fit": i["fit"], "sizes": i["sizes"], "freesize": i["freesize"], "bigsize": i["bigsize"],
           "for_gender": i["for_gender"],
           "weight_range": ({"min": wr[0], "max": wr[1]} if wr else None)}
    return {k: v for k, v in out.items() if v not in (None, [], False)}


def to_card(p: dict) -> ProductCard:
    inv = (p.get("attributes") or {}).get("has_inventory")
    return ProductCard(**{k: p.get(k) for k in ProductCard.model_fields
                          if k not in ("matched_attributes", "unmatched_attributes", "in_stock", "size_info")},
                       matched_attributes=p.get("_matched") or [],
                       unmatched_attributes=p.get("_unmatched") or [],
                       in_stock=inv if isinstance(inv, bool) else None,
                       size_info=card_size_info(p["name"]))


# ---------- endpoints ----------

@app.get("/health")
def health():
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "db": db_ok, "llm_model": settings.llm_model}


def open_db() -> Session:
    return SessionLocal()


def _run_agent(req: ChatRequest, sessions: SessionStore, owner: Owner = Owner()):
    """Lấy/tạo session hội thoại rồi chạy agent (generator).

    DB session được mở và ĐÓNG ngay trong generator: với StreamingResponse, FastAPI dọn dependency
    trước khi stream chạy xong, nên không được dùng session từ Depends(get_db) ở đây (sẽ để lại kết
    nối "idle in transaction" giữ khoá bảng).
    """
    image_url = None
    if req.image:  # kiểm tra/thu nhỏ ảnh TRƯỚC khi chạy agent -> ảnh lỗi trả 422 ngay
        try:
            image_url = prepare_image(decode_data_url(req.image))
        except ImageError as e:
            raise HTTPException(422, str(e)) from e
    session_id = req.session_id
    if session_id:
        # cuộc trò chuyện đã lưu của người khác -> không cho dùng tiếp, mở cuộc mới
        with open_db() as db:
            if db is not None and db.get(Conversation, session_id) is not None and get_owned(db, owner, session_id) is None:
                session_id = None

    def restore():
        with open_db() as db:
            conv = get_owned(db, owner, session_id) if db is not None else None
            if conv is None:
                return None
            agent = sessions.agent_factory()
            agent.load_state(conv.agent_state or {})
            return agent

    session_id, chat = sessions.get_or_create(session_id, restore)

    def events():
        log.info("chat session=%s image=%s message=%r", session_id[:6], bool(image_url), req.message[:80])
        turn: dict = {"products": None, "query": None, "size": None, "reply": None}
        with chat.lock, open_db() as db:
            chat.agent.tools.providers = make_providers(db)
            chat.agent.tools.profile = req.profile.model_dump(exclude_none=True) if req.profile else {}
            try:
                for e in chat.agent.run(req.message.strip(), image_url):
                    if e["type"] == "products":
                        turn["products"] = [to_card(p).model_dump() for p in e["products"]]
                    elif e["type"] == "query":
                        turn["query"] = e["query"]
                    elif e["type"] == "size":
                        turn["size"] = size_payload(e["advice"])
                    elif e["type"] == "answer":
                        turn["reply"] = e["reply"]
                    yield e
            finally:
                chat.agent.tools.providers = []
            if db is not None and turn["reply"] is not None:
                _persist(db, owner, session_id, chat.agent, req.message.strip(), bool(image_url), turn)
    return session_id, events()


def _persist(db: Session, owner: Owner, session_id: str, agent: ShoppingAgent, text_in: str, has_image: bool,
             turn: dict) -> None:
    """Lưu lượt hỏi/đáp vừa xong vào DB (lỗi lưu không làm hỏng câu trả lời đã gửi)."""
    try:
        title = next((t for t in agent.tools.user_texts if t.strip()), "")
        save_turn(db, owner, session_id, title, [
            {"role": "user", "text": text_in, "image": has_image},
            {"role": "assistant", "text": turn["reply"].text, "products": turn["products"] or [],
             "query": turn["query"], "size": turn["size"]},
        ], agent.to_state())
    except Exception:
        db.rollback()
        log.exception("save conversation failed")


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest, sessions: SessionStore = Depends(get_sessions), owner: Owner = Depends(get_owner)):
    session_id, events = _run_agent(req, sessions, owner)
    try:
        reply: AgentReply | None = None
        for e in events:
            if e["type"] == "answer":
                reply = e["reply"]
    except Exception as e:
        log.exception("chat failed")
        raise HTTPException(503, user_error_message(e)) from e
    return ChatResponse(session_id=session_id, text=reply.text, model=reply.model,
                        products=[to_card(p) for p in reply.products])


def user_error_message(e: Exception) -> str:
    """Thông báo lỗi cho người dùng: nói rõ phần nào hỏng, không lộ chi tiết nội bộ."""
    if isinstance(e, LLMUnavailableError):
        return "Máy chủ AI tạm thời không phản hồi. Vui lòng thử lại sau ít phút."
    return f"Không xử lý được yêu cầu ({type(e).__name__}). Vui lòng thử lại."


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/chat/stream")
def chat_stream(req: ChatRequest, sessions: SessionStore = Depends(get_sessions), owner: Owner = Depends(get_owner)):
    """Server-Sent Events, theo thứ tự:
      session  {"session_id"}               -- lưu lại để gửi kèm câu sau
      status   {"text"}                     -- "Đang tìm sản phẩm…"
      products {"products": [ProductCard]}  -- hiện thẻ ngay khi tìm xong, chưa cần chờ LLM viết
      delta    {"text"}                     -- từng mảnh chữ của câu trả lời (hiện dần như đang gõ)
      reset    {}                           -- xoá phần chữ đã stream (model viết vài chữ rồi lại gọi tool)
      answer   {"text", "model"}            -- câu trả lời đầy đủ (thay cho các mảnh delta)
      error    {"message"}
      done     {}
    """
    session_id, events = _run_agent(req, sessions, owner)

    def stream():
        yield _sse("session", {"session_id": session_id})
        try:
            for e in events:
                if e["type"] == "tool":
                    yield _sse("status", {"text": TOOL_STATUS.get(e["name"], "Đang xử lý…")})
                elif e["type"] == "query":
                    yield _sse("query", {"query": e["query"]})
                elif e["type"] == "size":
                    yield _sse("size", {"advice": size_payload(e["advice"])})
                elif e["type"] == "products":
                    yield _sse("products", {"products": [to_card(p).model_dump() for p in e["products"]]})
                elif e["type"] == "delta":
                    yield _sse("delta", {"text": e["text"]})
                elif e["type"] == "reset":
                    yield _sse("reset", {})
                elif e["type"] == "answer":
                    r = e["reply"]
                    yield _sse("answer", {"text": r.text, "model": r.model})
        except Exception as e:
            log.exception("chat stream failed")
            yield _sse("error", {"message": user_error_message(e)})
        yield _sse("done", {})

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class PricePoint(BaseModel):
    price: int
    recorded_at: datetime


class ProductDetail(BaseModel):
    platform: str
    item_id: str
    name: str
    price: int
    price_max: int | None = None
    sold: int | None = None
    shop_name: str | None = None
    image_url: str | None = None
    url: str
    last_crawled_at: datetime
    price_history: list[PricePoint]


@app.get("/products/{platform}/{item_id}", response_model=ProductDetail)
def product_detail(platform: str, item_id: str, db: Session = Depends(get_db)):
    p = db.execute(select(Product).where(Product.platform == platform, Product.item_id == item_id)
                   .limit(1)).scalar_one_or_none()
    if p is None:
        raise HTTPException(404, "Không tìm thấy sản phẩm")
    hist = db.execute(select(PriceHistory.price, PriceHistory.recorded_at)
                      .where(PriceHistory.product_id == p.id).order_by(PriceHistory.recorded_at)).all()
    return ProductDetail(platform=p.platform, item_id=p.item_id, name=p.name, price=p.price,
                         price_max=p.price_max, sold=p.sold, shop_name=p.shop_name, image_url=p.image_url,
                         url=p.url, last_crawled_at=p.last_crawled_at,
                         price_history=[PricePoint(price=h.price, recorded_at=h.recorded_at) for h in hist])
