"""Lưu cuộc trò chuyện để mở lại và hỏi tiếp.

Chủ sở hữu (Owner):
  - đã đăng nhập: user_id lấy từ JWT;
  - chưa đăng nhập: client_id — chuỗi ngẫu nhiên trình duyệt tự tạo, gửi qua header `X-Client-Id`.
Đăng nhập xong, trình duyệt gọi POST /conversations/claim để chuyển các cuộc trò chuyện ẩn danh sang tài khoản.

Mỗi chủ giữ tối đa MAX_PER_OWNER cuộc, cuộc không dùng quá RETENTION_DAYS ngày thì bị xoá.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.orm import Session

from app.auth import ALGORITHM, _bearer, _secret, get_current_user, get_db
from app.models import Conversation, User

MAX_PER_OWNER = 50
RETENTION_DAYS = 30
router = APIRouter(prefix="/conversations", tags=["conversations"])


@dataclass(frozen=True)
class Owner:
    user_id: int | None = None
    client_id: str | None = None

    @property
    def known(self) -> bool:
        return self.user_id is not None or self.client_id is not None


def _clean_client_id(v: str | None) -> str | None:
    v = (v or "").strip()
    return v if 16 <= len(v) <= 64 and v.replace("-", "").isalnum() else None


def get_owner(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
              x_client_id: str | None = Header(default=None)) -> Owner:
    """Token sai/hết hạn -> coi như chưa đăng nhập (chat vẫn chạy được)."""
    user_id = None
    if creds is not None:
        try:
            user_id = int(jwt.decode(creds.credentials, _secret(), algorithms=[ALGORITHM])["sub"])
        except (jwt.PyJWTError, KeyError, ValueError):
            user_id = None
    return Owner(user_id, _clean_client_id(x_client_id))


def _owned_filter(owner: Owner):
    conds = []
    if owner.user_id is not None:
        conds.append(Conversation.user_id == owner.user_id)
    if owner.client_id:
        conds.append(and_(Conversation.user_id.is_(None), Conversation.client_id == owner.client_id))
    return or_(*conds) if conds else Conversation.id.is_(None)


def get_owned(db: Session, owner: Owner, conv_id: str) -> Conversation | None:
    if not owner.known:
        return None
    return db.execute(select(Conversation).where(Conversation.id == conv_id, _owned_filter(owner))).scalar_one_or_none()


def save_turn(db: Session, owner: Owner, conv_id: str, title: str, new_messages: list[dict], agent_state: dict) -> None:
    """Thêm tin nhắn của lượt vừa xong và cập nhật trạng thái Agent (tạo cuộc trò chuyện nếu chưa có)."""
    if not owner.known:
        return
    now = datetime.now(timezone.utc)
    conv = db.get(Conversation, conv_id)
    if conv is None:
        conv = Conversation(id=conv_id, user_id=owner.user_id, client_id=owner.client_id,
                            title=(title.strip() or "Tìm bằng ảnh")[:200], messages=[], created_at=now)
        db.add(conv)
    elif get_owned(db, owner, conv_id) is None:
        return   # không phải của người này -> không ghi đè
    conv.messages = [*(conv.messages or []), *new_messages]
    conv.agent_state = agent_state
    conv.updated_at = now
    db.commit()
    _prune(db, owner)


def _prune(db: Session, owner: Owner) -> None:
    db.execute(delete(Conversation).where(_owned_filter(owner),
                                          Conversation.updated_at < datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)))
    keep = select(Conversation.id).where(_owned_filter(owner)).order_by(Conversation.updated_at.desc()).limit(MAX_PER_OWNER)
    db.execute(delete(Conversation).where(_owned_filter(owner), Conversation.id.not_in(keep)))
    db.commit()


# ---------- endpoints ----------

class ConversationSummary(BaseModel):
    id: str
    title: str
    updated_at: datetime


class ConversationDetail(ConversationSummary):
    messages: list[dict]


@router.get("", response_model=list[ConversationSummary])
def list_conversations(owner: Owner = Depends(get_owner), db: Session = Depends(get_db)):
    if not owner.known:
        return []
    rows = db.execute(select(Conversation.id, Conversation.title, Conversation.updated_at)
                      .where(_owned_filter(owner)).order_by(Conversation.updated_at.desc()).limit(MAX_PER_OWNER)).all()
    return [ConversationSummary(id=r.id, title=r.title, updated_at=r.updated_at) for r in rows]


@router.get("/{conv_id}", response_model=ConversationDetail)
def get_conversation(conv_id: str, owner: Owner = Depends(get_owner), db: Session = Depends(get_db)):
    conv = get_owned(db, owner, conv_id)
    if conv is None:  # không phân biệt "không tồn tại" và "của người khác"
        raise HTTPException(404, "Không tìm thấy cuộc trò chuyện")
    return ConversationDetail(id=conv.id, title=conv.title, updated_at=conv.updated_at, messages=conv.messages or [])


@router.delete("/{conv_id}", status_code=204)
def delete_conversation(conv_id: str, request: Request, owner: Owner = Depends(get_owner),
                        db: Session = Depends(get_db)):
    conv = get_owned(db, owner, conv_id)
    if conv is None:
        raise HTTPException(404, "Không tìm thấy cuộc trò chuyện")
    db.delete(conv)
    db.commit()
    request.app.state.sessions.drop(conv_id)
    return Response(status_code=204)


@router.post("/claim", status_code=204)
def claim(user: User = Depends(get_current_user), owner: Owner = Depends(get_owner), db: Session = Depends(get_db)):
    """Chuyển các cuộc trò chuyện ẩn danh của trình duyệt này sang tài khoản vừa đăng nhập."""
    if owner.client_id:
        db.execute(update(Conversation).where(Conversation.user_id.is_(None), Conversation.client_id == owner.client_id)
                   .values(user_id=user.id))
        db.commit()
        _prune(db, Owner(user.id, None))
    return Response(status_code=204)
