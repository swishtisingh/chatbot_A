import csv
import os
from typing import Dict, List

from rapidfuzz import fuzz

MAX_ITEMS = int(os.getenv("SUGGEST_MAX_ITEMS", "20000"))
TYPO_TOKEN_SCORE = int(os.getenv("SUGGEST_TYPO_SCORE", "85"))
STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "you",
    "your",
    "about",
    "tell",
    "me",
    "please",
    "how",
    "what",
    "when",
    "where",
    "who",
    "why",
    "can",
    "should",
    "need",
    "regarding",
    "is",
}


class SuggestIndex:
    def __init__(self):
        self.q_by_lang: Dict[str, List[str]] = {"en": [], "ja": []}

    def load_tsv(self, path: str, lang: str):
        arr = []
        if not path or not os.path.exists(path):
            self.q_by_lang[lang] = []
            return
        with open(path, encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                q = (row.get("question") or "").strip()
                if q:
                    arr.append(q)
                    if len(arr) >= MAX_ITEMS:
                        break
        arr = sorted(set(arr))
        self.q_by_lang[lang] = arr

    def _keywords(self, text: str) -> set[str]:
        tokens = set()
        for token in text.lower().split():
            token = token.strip(".,?!")
            if len(token) >= 3 and token not in STOPWORDS:
                tokens.add(token)
        return tokens

    def suggest(self, q: str, lang: str = "en", k: int = 5) -> List[str]:
        pool = self.q_by_lang.get(lang, [])
        if not q or not pool:
            return []
        q = q.strip()
        if not q:
            return []

        q_lower = q.lower()
        prefix_hits = [s for s in pool if s.lower().startswith(q_lower)][:k]
        if len(prefix_hits) >= k:
            return prefix_hits[:k]

        combined = list(prefix_hits)
        seen = {s.lower() for s in combined}

        if len(combined) >= k:
            return combined[:k]

        keywords = self._keywords(q)
        if not keywords:
            return combined[:k]

        for entry in pool:
            if len(combined) >= k:
                break
            entry_lower = entry.lower()
            if entry_lower in seen:
                continue
            entry_keywords = self._keywords(entry)
            best = 0
            for qtok in keywords:
                for etok in entry_keywords:
                    score = fuzz.WRatio(qtok, etok)
                    if score > best:
                        best = score
                    if best >= TYPO_TOKEN_SCORE:
                        break
                if best >= TYPO_TOKEN_SCORE:
                    combined.append(entry)
                    seen.add(entry_lower)
                    break

        return combined[:k]


index = SuggestIndex()
