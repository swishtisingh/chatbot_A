# app/utils/topic_overrides.py
import os, csv, re, unicodedata
from functools import lru_cache
from typing import Optional, Dict

TOPIC_OVERRIDES_FILE = os.getenv("TOPIC_OVERRIDES_FILE", "").strip()

def _canon(s: str) -> str:
    """
    Canonicalize for matching:
    - Unicode normalize (NFKC)
    - lowercase
    - collapse all whitespace to single space
    - normalize fancy dashes to '-'
    - strip
    """
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = s.lower()
    s = re.sub(r"[–—−‐]", "-", s)            # all dash-like to hyphen
    s = re.sub(r"\s+", " ", s)               # collapse whitespace
    return s.strip()

@lru_cache(maxsize=1)
def _load_topic_map() -> Dict[str, str]:
    m: Dict[str, str] = {}
    if not TOPIC_OVERRIDES_FILE:
        return m
    try:
        with open(TOPIC_OVERRIDES_FILE, "r", encoding="utf-8-sig", newline="") as f:
            for raw in f.read().splitlines():
                if not raw or raw.lstrip().startswith("#"):
                    continue
                line = raw.strip()

                # prefer tab-split
                if "\t" in line:
                    q_raw, tp_raw = line.split("\t", 1)
                else:
                    # fallback: split by last run of 2+ spaces
                    import re
                    mobj = re.search(r"\s{2,}([^\s]+)\s*$", line)
                    if mobj:
                        tp_raw = mobj.group(1)
                        q_raw = line[: mobj.start()].rstrip()
                    else:
                        # TXT mode: whole line = question, default topic 'hours'
                        q_raw, tp_raw = line, "hours"

                q = _canon(q_raw)
                tp = (tp_raw or "hours").strip().lower()
                if q:
                    m[q] = tp

        print(f"[TOPIC-OVERRIDES] loaded {len(m)} mappings from {TOPIC_OVERRIDES_FILE}")
    except Exception as e:
        print(f"[TOPIC-OVERRIDES] load failed: {e}")
    return m

def topic_for_question_exact(q: str) -> Optional[str]:
    """Return per-question topic if matched after canonicalization; else None."""
    if not q:
        return None
    return _load_topic_map().get(_canon(q))
