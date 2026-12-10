"""Số đo cá nhân để tư vấn size không phải nhập lại (cần đăng nhập): chiều cao, cân nặng, giới tính,
kiểu mặc ưa thích, và tuỳ chọn vòng ngực / eo / mông (nhiều bảng size của shop ghi theo các số này).

Người chưa đăng nhập: trình duyệt tự lưu và gửi kèm mỗi câu hỏi (`ChatRequest.profile`), server không lưu.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import get_current_user, get_db
from app.models import User, UserProfile

router = APIRouter(prefix="/me/profile", tags=["profile"])


class Profile(BaseModel):
    height_cm: int | None = Field(default=None, ge=100, le=220)
    weight_kg: int | None = Field(default=None, ge=20, le=200)
    gender: str | None = Field(default=None, pattern="^(nam|nữ)$")
    fit_pref: str | None = Field(default=None, pattern="^(ôm|vừa|rộng)$")
    chest_cm: int | None = Field(default=None, ge=50, le=160)
    waist_cm: int | None = Field(default=None, ge=40, le=160)
    hip_cm: int | None = Field(default=None, ge=50, le=170)


FIELDS = tuple(Profile.model_fields)


@router.get("", response_model=Profile)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.get(UserProfile, user.id)
    return Profile(**{f: getattr(p, f) for f in FIELDS}) if p else Profile()


@router.put("", response_model=Profile)
def put_profile(body: Profile, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.get(UserProfile, user.id) or UserProfile(user_id=user.id)
    for f in FIELDS:
        setattr(p, f, getattr(body, f))
    db.add(p)
    db.commit()
    return body


@router.delete("", status_code=204)
def delete_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.get(UserProfile, user.id)
    if p:
        db.delete(p)
        db.commit()
    return Response(status_code=204)
