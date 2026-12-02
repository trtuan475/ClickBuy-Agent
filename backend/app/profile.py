"""Số đo cá nhân (chiều cao, cân nặng, giới tính) để tư vấn size không phải nhập lại (cần đăng nhập).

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


@router.get("", response_model=Profile)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.get(UserProfile, user.id)
    return Profile(height_cm=p.height_cm, weight_kg=p.weight_kg, gender=p.gender) if p else Profile()


@router.put("", response_model=Profile)
def put_profile(body: Profile, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.get(UserProfile, user.id) or UserProfile(user_id=user.id)
    p.height_cm, p.weight_kg, p.gender = body.height_cm, body.weight_kg, body.gender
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
