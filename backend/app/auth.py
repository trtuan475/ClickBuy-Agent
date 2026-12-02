"""Tài khoản: đăng ký / đăng nhập bằng email + mật khẩu, xác thực bằng JWT.

- Mật khẩu băm bằng bcrypt (không lưu mật khẩu gốc).
- Token JWT (HS256) ký bằng JWT_SECRET, hết hạn sau JWT_EXPIRE_DAYS ngày; client gửi lại qua
  header `Authorization: Bearer <token>`.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterator

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import User

ALGORITHM = "HS256"
router = APIRouter(prefix="/auth", tags=["auth"])
_bearer = HTTPBearer(auto_error=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


def _secret() -> str:
    if len(settings.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET trong .env phải dài >= 32 ký tự")
    return settings.jwt_secret


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user_id: int, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(days=settings.jwt_expire_days)}
    return jwt.encode(payload, _secret(), algorithm=ALGORITHM)


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                     db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Cần đăng nhập",
                                 headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise unauthorized
    try:
        user_id = int(jwt.decode(creds.credentials, _secret(), algorithms=[ALGORITHM])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    user = db.get(User, user_id)
    if user is None:
        raise unauthorized
    return user


# ---------- endpoints ----------

class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)  # bcrypt chỉ dùng 72 byte đầu


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    email: str


class Me(BaseModel):
    id: int
    email: str
    created_at: datetime


@router.post("/register", response_model=TokenResponse, status_code=201)
def register(body: Credentials, db: Session = Depends(get_db)):
    email = body.email.lower()
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email đã được đăng ký")
    return TokenResponse(access_token=create_token(user.id), email=email)


@router.post("/login", response_model=TokenResponse)
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(func.lower(User.email) == body.email.lower())).scalar_one_or_none()
    # cùng 1 thông báo cho "sai email" và "sai mật khẩu" -> không lộ email nào đã đăng ký
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Email hoặc mật khẩu không đúng")
    return TokenResponse(access_token=create_token(user.id), email=user.email)


@router.get("/me", response_model=Me)
def me(user: User = Depends(get_current_user)):
    return Me(id=user.id, email=user.email, created_at=user.created_at)
