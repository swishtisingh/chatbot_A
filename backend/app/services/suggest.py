import csv, os, time
from rapidfuzz import fuzz
from typing import Dict, List

from app.services.azure_qna import list_qnas, QnAError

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
        self.last_loaded_at: Dict[str, float] = {}
        self.qna_signature: Dict[str, tuple[int, int, int]] = {}  # (count, max_id, questions_hash)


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


    def load_qna(self, project_name: str, lang: str, top: int = 10000):
        """Load suggestions from Azure QnA authoring data instead of TSV."""
        if not project_name:
            self.q_by_lang[lang] = []
            return

        result = list_qnas(project_name, top=top, skip=0)
        if "error" in result:
            raise QnAError(result.get("error") or "list_qnas_failed")

        arr: list[str] = []
        ids: list[int] = []
        for item in result.get("value", []):
            try:
                if item.get("id") is not None:
                    ids.append(int(item.get("id")))
            except Exception:
                pass
            for q in item.get("questions") or []:
                q_norm = (q or "").strip()
                if q_norm:
                    arr.append(q_norm)

        # Sort and deduplicate
        arr = sorted(set(arr))[:MAX_ITEMS]

        # Create signature: (count, max_id, hash of all questions)
        # This ensures we detect both structural changes (add/delete) and content changes (edit)
        questions_hash = hash(tuple(arr)) if arr else 0
        new_sig = (len(ids), max(ids) if ids else 0, questions_hash)
        existing_sig = self.qna_signature.get(lang)

        # Only replace cache if content signature changed; always bump timestamp
        if existing_sig != new_sig:
            self.q_by_lang[lang] = arr
            self.qna_signature[lang] = new_sig
        self.last_loaded_at[lang] = time.time()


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
