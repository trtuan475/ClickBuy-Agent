"""HTTP client cấp thấp cho TikTok Shop Open API: ký request + đổi/làm mới token."""
from __future__ import annotations

import json
import time

import httpx

from app.config import settings
from tiktok.signing import sign


class TikTokAPIError(RuntimeError):
    def __init__(self, code, message, request_id=None):
        super().__init__(f"TikTok API error {code}: {message} (request_id={request_id})")
        self.code, self.message, self.request_id = code, message, request_id


def _check(payload: dict) -> dict:
    if payload.get("code") != 0:
        raise TikTokAPIError(payload.get("code"), payload.get("message"), payload.get("request_id"))
    return payload.get("data") or {}


class TikTokClient:
    def __init__(self, app_key: str | None = None, app_secret: str | None = None,
                 http: httpx.Client | None = None):
        self.app_key = app_key or settings.tiktok_app_key
        self.app_secret = app_secret or settings.tiktok_app_secret
        if not (self.app_key and self.app_secret):
            raise RuntimeError("Thiếu TIKTOK_APP_KEY / TIKTOK_APP_SECRET trong file .env")
        self.http = http or httpx.Client(timeout=20)

    # ---------- OAuth: đổi auth_code -> token, làm mới token ----------
    def get_token(self, auth_code: str) -> dict:
        """auth_code chỉ dùng 1 lần, hết hạn sau 30 phút."""
        r = self.http.get(f"{settings.tiktok_auth_base}/api/v2/token/get", params={
            "app_key": self.app_key, "app_secret": self.app_secret,
            "auth_code": auth_code,
            "grant_type": "authorized_code",  # đúng chính tả của TikTok, KHÔNG phải authorization_code
        })
        return _check(r.json())

    def refresh_token(self, refresh_token: str) -> dict:
        r = self.http.get(f"{settings.tiktok_auth_base}/api/v2/token/refresh", params={
            "app_key": self.app_key, "app_secret": self.app_secret,
            "refresh_token": refresh_token, "grant_type": "refresh_token",
        })
        return _check(r.json())

    # ---------- Gọi API nghiệp vụ (có ký) ----------
    def request(self, method: str, path: str, access_token: str,
                query: dict | None = None, body: dict | None = None) -> dict:
        q = {k: v for k, v in (query or {}).items() if v is not None}
        q["app_key"] = self.app_key
        q["timestamp"] = int(time.time())
        # Body phải được ký đúng từng byte sẽ gửi đi -> tự serialize 1 lần, dùng chung cho ký và gửi.
        raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")) if body is not None else ""
        q["sign"] = sign(path, q, raw, self.app_secret)
        r = self.http.request(
            method, f"{settings.tiktok_api_base}{path}", params=q,
            content=raw.encode("utf-8") if raw else None,
            headers={"content-type": "application/json", "x-tts-access-token": access_token},
        )
        return _check(r.json())
