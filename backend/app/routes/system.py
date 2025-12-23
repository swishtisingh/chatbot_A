from __future__ import annotations

from fastapi import APIRouter
from app.services.system_service import get_health, get_config

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    return get_health()


@router.get("/config")
def show_config() -> dict:
    return get_config()


__all__ = ["router"]
