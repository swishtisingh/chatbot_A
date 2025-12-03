from __future__ import annotations

from fastapi import APIRouter

from app.services.system import config, health

router = APIRouter(tags=["system"])


@router.get("/health")
def health_route() -> dict:
    return health()


@router.get("/config")
def show_config() -> dict:
    return config()


__all__ = ["router"]
