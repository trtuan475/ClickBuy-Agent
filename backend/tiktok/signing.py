"""Ký request TikTok Shop API (HMAC-SHA256) theo tài liệu "Sign your API request".

Chuỗi cần ký = app_secret + path + {key}{value} của các query param (bỏ `sign`, `access_token`,
sắp xếp theo key a→z) + body (nếu không phải multipart) + app_secret.
Sau đó HMAC-SHA256 chuỗi đó với khoá = app_secret, xuất hex.

Vì sao cần: TikTok dùng chữ ký để biết request đúng là của app bạn và không bị sửa giữa đường.
app_secret không bao giờ được gửi lên mạng trong request API thường, chỉ chữ ký.
"""
from __future__ import annotations

import hashlib
import hmac

EXCLUDED_KEYS = {"sign", "access_token"}


def build_sign_string(path: str, query: dict, body: bytes | str | None, app_secret: str) -> str:
    params = "".join(f"{k}{query[k]}" for k in sorted(query) if k not in EXCLUDED_KEYS)
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    return f"{app_secret}{path}{params}{body or ''}{app_secret}"


def sign(path: str, query: dict, body: bytes | str | None, app_secret: str) -> str:
    message = build_sign_string(path, query, body, app_secret)
    return hmac.new(app_secret.encode(), message.encode("utf-8"), hashlib.sha256).hexdigest()
