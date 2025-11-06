from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
_RULE_FILES: Tuple[Tuple[str, str], ...] = (
    ("en", "fallback_en_rules.json"),
    ("jp", "fallback_jp_rules.json"),
)


@dataclass(frozen=True)
class FallbackRule:
    lang: str
    category: str
    pattern: str
    regex: re.Pattern[str]
    normalize: Dict[str, bool]
    phrase: str = ""


def _default_normalize() -> Dict[str, bool]:
    return {
        "strip_html": True,
        "collapse_spaces": True,
        "lower": False,
    }


def _load_rule_file(lang: str, filename: str) -> List[FallbackRule]:
    path = _DATA_DIR / filename
    if not path.exists():
        return []

    with path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)

    rules_raw: List[Dict[str, Any]]
    base_normalize = _default_normalize()
    if isinstance(payload, dict):
        normalize_block = payload.get("normalize")
        if isinstance(normalize_block, dict):
            for key, value in normalize_block.items():
                if key in base_normalize:
                    base_normalize[key] = bool(value)
        rules_raw = payload.get("rules") or []
    elif isinstance(payload, list):
        rules_raw = payload
    else:
        return []

    parsed: List[FallbackRule] = []
    for rule in rules_raw:
        if not isinstance(rule, dict):
            continue
        pattern = rule.get("regex")
        if not pattern:
            continue
        rule_normalize = base_normalize.copy()
        rule_norm_block = rule.get("normalize")
        if isinstance(rule_norm_block, dict):
            for key, value in rule_norm_block.items():
                if key in rule_normalize:
                    rule_normalize[key] = bool(value)
        try:
            compiled = re.compile(pattern)
        except re.error:
            continue
        parsed.append(
            FallbackRule(
                lang=lang,
                category=str(rule.get("category", "unknown")),
                pattern=pattern,
                regex=compiled,
                normalize=rule_normalize,
                phrase=str(rule.get("phrase", "")),
            )
        )
    return parsed


def _load_rules() -> List[FallbackRule]:
    rules: List[FallbackRule] = []
    for lang, filename in _RULE_FILES:
        rules.extend(_load_rule_file(lang, filename))
    return rules


FALLBACK_RULES: List[FallbackRule] = _load_rules()


def iter_fallback_entries() -> List[Dict[str, Any]]:
    return [
        {
            "lang": rule.lang,
            "category": rule.category,
            "regex": rule.pattern,
            "phrase": rule.phrase,
        }
        for rule in FALLBACK_RULES
    ]

