from __future__ import annotations

from fastapi import APIRouter

from app.core.settings import (
    APP_VERSION,
    AZURE_QNA_DEPLOYMENT,
    AZURE_QNA_ENDPOINT,
    AZURE_QNA_KEY,
    AZURE_QNA_PROJECT_EN,
    AZURE_QNA_PROJECT_JP,
    CONFIDENCE_THRESHOLD,
    DEFAULT_LANG,
    SUGGEST_TSV_EN,
    SUGGEST_TSV_JP,
    TOP_K,
)
from app.utils.security import mask_secret

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    return {"ok": True, "version": APP_VERSION}


@router.get("/config")
def show_config() -> dict:
    return {
        "DEFAULT_LANG": DEFAULT_LANG,
        "PROJECT_EN": AZURE_QNA_PROJECT_EN,
        "PROJECT_JP": AZURE_QNA_PROJECT_JP,
        "DEPLOYMENT": AZURE_QNA_DEPLOYMENT,
        "ENDPOINT": AZURE_QNA_ENDPOINT,
        "KEY(masked)": mask_secret(AZURE_QNA_KEY),
        "TOP_K": TOP_K,
        "CONFIDENCE_THRESHOLD": CONFIDENCE_THRESHOLD,
        "SUGGEST_TSV_EN": SUGGEST_TSV_EN,
        "SUGGEST_TSV_JP": SUGGEST_TSV_JP,
    }


__all__ = ["router"]
