"""Lưu hội thoại theo session_id trong bộ nhớ (đủ cho 1 tiến trình backend, 10–20 người dùng thử).

Mỗi session giữ 1 ShoppingAgent (lịch sử tin nhắn + mã sản phẩm P1, P2...). DB session thì tạo mới
cho mỗi request rồi gắn vào provider, không giữ kết nối DB lâu dài.
"""
from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from agent.agent import ShoppingAgent

SESSION_TTL = 60 * 60   # 1 giờ không hoạt động -> xoá
MAX_SESSIONS = 500


@dataclass
class ChatSession:
    agent: ShoppingAgent
    last_used: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)  # 1 session xử lý 1 câu tại 1 thời điểm


class SessionStore:
    def __init__(self, agent_factory: Callable[[], ShoppingAgent], ttl: float = SESSION_TTL,
                 max_sessions: int = MAX_SESSIONS, clock=time.monotonic):
        self.agent_factory, self.ttl, self.max_sessions, self.clock = agent_factory, ttl, max_sessions, clock
        self._sessions: dict[str, ChatSession] = {}
        self._lock = threading.Lock()

    def get_or_create(self, session_id: str | None,
                      restore: Callable[[], ShoppingAgent | None] | None = None) -> tuple[str, ChatSession]:
        """`restore`: khôi phục Agent từ DB khi session_id không còn trong bộ nhớ (cuộc trò chuyện đã lưu)."""
        with self._lock:
            self._evict()
            s = self._sessions.get(session_id) if session_id else None
            if s is None and session_id and restore is not None:
                agent = restore()
                if agent is not None:
                    s = self._sessions[session_id] = ChatSession(agent)
            if s is None:
                session_id = secrets.token_urlsafe(12)
                s = self._sessions[session_id] = ChatSession(self.agent_factory())
            s.last_used = self.clock()
            return session_id, s

    def drop(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def _evict(self) -> None:
        now = self.clock()
        for sid in [k for k, s in self._sessions.items() if now - s.last_used > self.ttl]:
            del self._sessions[sid]
        while len(self._sessions) >= self.max_sessions:  # đầy -> bỏ session cũ nhất
            oldest = min(self._sessions, key=lambda k: self._sessions[k].last_used)
            del self._sessions[oldest]

    def __len__(self) -> int:
        return len(self._sessions)
