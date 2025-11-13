from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    email: str | None = None


class UserUpsertOutV2(BaseModel):
    ok: bool
    user_id: str
    email: Optional[str] = None
    auth_sub: Optional[str] = None
    created: bool
    role: Optional[str] = None
    active: Optional[int] = None


class UserInfoIn(BaseModel):
    user: Optional[str] = None
    email: Optional[str] = None
    preferredUsername: Optional[str] = None


__all__ = ["AuthResponse", "UserInfoIn", "UserUpsertOutV2"]
