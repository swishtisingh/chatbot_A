from __future__ import annotations

from enum import Enum
from pydantic import BaseModel
from typing import Literal, Optional


class Role(str, Enum):
    super_admin = "super_admin"
    admin = "admin"
    member = "member"


class MemberIn(BaseModel):
    name: str
    email: str
    role: Optional[Role] = Role.member
    is_active: bool = True


class MemberStatusIn(BaseModel):
    is_active: Literal[0, 1]


class MemberRoleIn(BaseModel):
    role: Role


UserStatusFilter = Literal["all", "active", "inactive"]


__all__ = ["MemberIn", "MemberStatusIn", "Role", "UserStatusFilter", "MemberRoleIn"]
