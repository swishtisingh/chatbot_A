from __future__ import annotations

import re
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


def detect_question_language(text: str) -> str:
    """
    Detect the language of the question text based on character patterns.
    Returns 'ja' for Japanese, 'en' for English.

    This is a simple heuristic-based detection:
    - If text contains Japanese characters (Hiragana, Katakana, Kanji), return 'ja'
    - Otherwise, return 'en'
    """
    if not text:
        return "en"

    # Japanese character ranges:
    # Hiragana: \u3040-\u309F
    # Katakana: \u30A0-\u30FF
    # Kanji: \u4E00-\u9FFF
    japanese_pattern = re.compile(r'[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]')

    if japanese_pattern.search(text):
        return "ja"
    return "en"


def pick_project(lang: Optional[str]) -> str:
    normalized = normalize_lang(lang)
    if normalized == "ja" and AZURE_QNA_PROJECT_JP:
        return AZURE_QNA_PROJECT_JP
    return AZURE_QNA_PROJECT_EN


__all__ = ["normalize_lang", "pick_project", "detect_question_language"]
