from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable, Optional, Dict, Tuple

from .fallback_patterns import FALLBACK_RULES, FallbackRule

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class FallbackMatch:
    """Lightweight container describing a detected fallback response."""

    category: str
    phrase: str
    regex_hint: str
    matcher: str
    matched_fragment: str
    lang: str


def _normalize(
    text: str,
    *,
    strip_html: bool,
    collapse_spaces: bool,
    lower: bool,
) -> str:
    if not text:
        return ""
    result = text
    if strip_html:
        result = _HTML_TAG_RE.sub(" ", result)
    result = result.replace("\u3000", " ")
    if collapse_spaces:
        result = _WHITESPACE_RE.sub(" ", result)
    if lower:
        result = result.lower()
    return result.strip()


def _normalize_for_rule(text: str, rule: FallbackRule, cache: Dict[Tuple[bool, bool, bool], str]) -> str:
    key = (
        bool(rule.normalize.get("strip_html")),
        bool(rule.normalize.get("collapse_spaces")),
        bool(rule.normalize.get("lower")),
    )
    if key not in cache:
        cache[key] = _normalize(
            text,
            strip_html=key[0],
            collapse_spaces=key[1],
            lower=key[2],
        )
    return cache[key]


def detect_fallback(text: str, *, allow_regex: bool = True) -> Optional[FallbackMatch]:
    """
    Inspect ``text`` and determine whether it matches one of the known fallback
    responses.
    """

    if not text or not allow_regex:
        return None

    normalized_cache: Dict[Tuple[bool, bool, bool], str] = {}

    for rule in FALLBACK_RULES:
        sample = _normalize_for_rule(text, rule, normalized_cache)
        if not sample:
            continue
        match = rule.regex.search(sample)
        if match:
            return FallbackMatch(
                category=rule.category,
                phrase=rule.phrase,
                regex_hint=rule.pattern,
                matcher="regex",
                matched_fragment=match.group(0),
                lang=rule.lang,
            )
    return None


def detect_multiple(texts: Iterable[str]) -> list[Optional[FallbackMatch]]:
    """Bulk helper to scan several texts at once."""

    return [detect_fallback(text) for text in texts]

