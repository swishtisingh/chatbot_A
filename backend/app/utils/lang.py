from __future__ import annotations

from typing import Optional

from app.core.settings import DEFAULT_LANG, AZURE_QNA_PROJECT_EN, AZURE_QNA_PROJECT_JP


def normalize_lang(value: Optional[str]) -> str:
    """Normalize incoming language identifiers to canonical values."""
    if not value:
        return DEFAULT_LANG
    lower = value.lower()
    if lower in {"ja", "jp", "jpn", "ja-jp"}:
        return "ja"
    if lower.startswith("en"):
        return "en"
    return DEFAULT_LANG


def pick_project(lang: Optional[str]) -> str:
    normalized = normalize_lang(lang)
    if normalized == "ja" and AZURE_QNA_PROJECT_JP:
        return AZURE_QNA_PROJECT_JP
    return AZURE_QNA_PROJECT_EN


__all__ = ["normalize_lang", "pick_project"]
