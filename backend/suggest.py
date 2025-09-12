import csv, os
from typing import List, Dict
from rapidfuzz import process, fuzz
MAX_ITEMS = int(os.getenv("SUGGEST_MAX_ITEMS","20000"))
class SuggestIndex:
    def __init__(self):
        self.q_by_lang: Dict[str, List[str]] = {"en": [], "ja": []}
    def load_tsv(self, path: str, lang: str):
        arr = []
        if not path or not os.path.exists(path):
            self.q_by_lang[lang] = []; return
        with open(path, encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                q = (row.get("question") or "").strip()
                if q:
                    arr.append(q)
                    if len(arr) >= MAX_ITEMS: break
        self.q_by_lang[lang] = sorted(set(arr))
    def suggest(self, q: str, lang: str = "en", k: int = 5) -> List[str]:
        pool = self.q_by_lang.get(lang, [])
        if not q or not pool: return []
        ql = q.lower()
        prefix_hits = [s for s in pool if s.lower().startswith(ql)][:k]
        if len(prefix_hits) >= k: return prefix_hits[:k]
        rest = process.extract(q, pool, scorer=fuzz.WRatio, limit=k*2)
        fuzzy_hits = [s for s, score, _ in rest if s not in prefix_hits]
        return (prefix_hits + fuzzy_hits)[:k]
index = SuggestIndex()
