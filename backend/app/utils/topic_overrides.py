# app/utils/topic_overrides.py
import os
from functools import lru_cache

TOPIC_OVERRIDES_FILE = os.getenv("TOPIC_OVERRIDES_FILE", "").strip()

@lru_cache(maxsize=1)
def _load_topic_overrides_exact() -> set[str]:
    s: set[str] = set()
    if not TOPIC_OVERRIDES_FILE:
        return s
    try:
        with open(TOPIC_OVERRIDES_FILE, "r", encoding="utf-8") as f:
            for line in f:
                q = line.strip()
                if q and not q.startswith("#"):
                    s.add(q)
        print(f"[TOPIC-OVERRIDES] loaded {len(s)} exact matches from {TOPIC_OVERRIDES_FILE}")
    except Exception as e:
        print(f"[TOPIC-OVERRIDES] load failed: {e}")
    return s

def topic_for_question_exact(q: str) -> str | None:
    """Return 'hours' only for questions that match exactly; else None."""
    try:
        return "hours" if q and q.strip() in _load_topic_overrides_exact() else None
    except Exception:
        return None
