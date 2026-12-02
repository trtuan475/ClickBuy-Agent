"""Lưu token vào DB và tự làm mới trước khi hết hạn.

access_token sống ~7 ngày, refresh_token sống bằng thời hạn creator đã cấp.
=> Admin uỷ quyền 1 lần; mỗi lần gọi API, `get_valid_access_token` tự refresh khi còn < 1 ngày.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import OAuthToken
from tiktok.client import TikTokClient

PROVIDER = "tiktok"
REFRESH_MARGIN = timedelta(days=1)
CREATOR_USER_TYPE = 1


def _ts(v: int) -> datetime:
    return datetime.fromtimestamp(int(v), tz=timezone.utc)


def save_token(session: Session, data: dict) -> OAuthToken:
    tok = session.get(OAuthToken, PROVIDER) or OAuthToken(provider=PROVIDER)
    tok.open_id = str(data.get("open_id", ""))
    tok.user_type = data.get("user_type")
    tok.access_token = data["access_token"]
    tok.access_token_expires_at = _ts(data["access_token_expire_in"])
    tok.refresh_token = data["refresh_token"]
    tok.refresh_token_expires_at = _ts(data["refresh_token_expire_in"])
    tok.scopes = data.get("granted_scopes") or []
    session.add(tok)
    session.commit()
    return tok


def exchange_code(session: Session, client: TikTokClient, auth_code: str) -> OAuthToken:
    data = client.get_token(auth_code.strip())
    if data.get("user_type") != CREATOR_USER_TYPE:
        raise RuntimeError(
            f"user_type={data.get('user_type')} (cần 1 = creator). "
            "Hãy uỷ quyền bằng link creator và đăng nhập đúng tài khoản TikTok có showcase."
        )
    return save_token(session, data)


def get_valid_access_token(session: Session, client: TikTokClient) -> str:
    tok = session.get(OAuthToken, PROVIDER)
    if tok is None:
        raise RuntimeError("Chưa uỷ quyền TikTok. Chạy: python -m tiktok auth-url")
    now = datetime.now(timezone.utc)
    if tok.access_token_expires_at - now < REFRESH_MARGIN:
        if tok.refresh_token_expires_at <= now:
            raise RuntimeError("Refresh token đã hết hạn, cần uỷ quyền lại: python -m tiktok auth-url")
        tok = save_token(session, client.refresh_token(tok.refresh_token))
    return tok.access_token
