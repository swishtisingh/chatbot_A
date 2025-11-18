import csv
import os
from typing import Dict, List

import numpy as np
from rapidfuzz import fuzz
# from sklearn.feature_extraction.text import TfidfVectorizer  # Temporarily disabled; sklearn unavailable in dev env

MAX_ITEMS = int(os.getenv("SUGGEST_MAX_ITEMS", "20000"))
TYPO_TOKEN_SCORE = int(os.getenv("SUGGEST_TYPO_SCORE", "85"))
TFIDF_THRESHOLD = float(os.getenv("SUGGEST_TFIDF_THRESHOLD", "0.25"))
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
    "is"
}
class SuggestIndex:
    def __init__(self):
        self.q_by_lang: Dict[str, List[str]] = {"en": [], "ja": []}
        self.vectorizers: Dict[str, None] = {"en": None, "ja": None}
        self.tfidf_matrices: Dict[str, None] = {"en": None, "ja": None}
    def load_tsv(self, path: str, lang: str):
        arr = []
        if not path or not os.path.exists(path):
            self.q_by_lang[lang] = []
            self.vectorizers[lang] = None
            self.tfidf_matrices[lang] = None
            return
        with open(path, encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                q = (row.get("question") or "").strip()
                if q:
                    arr.append(q)
                    if len(arr) >= MAX_ITEMS: break
        arr = sorted(set(arr))
        self.q_by_lang[lang] = arr
        if not arr:
            self.vectorizers[lang] = None
            self.tfidf_matrices[lang] = None
            return
        # vectorizer = TfidfVectorizer(stop_words=list(STOPWORDS))
        # matrix = vectorizer.fit_transform(arr)
        self.vectorizers[lang] = None
        self.tfidf_matrices[lang] = None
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

        # TF-IDF scoring disabled until sklearn is available in the dev environment
        # vectorizer = self.vectorizers.get(lang)
        # matrix = self.tfidf_matrices.get(lang)
        # if vectorizer is not None and matrix is not None:
        #     query_vec = vectorizer.transform([q_lower])
        #     if query_vec.nnz:
        #         scores = (matrix @ query_vec.T).toarray().ravel()
        #         order = np.argsort(scores)[::-1]
        #         for idx in order:
        #             if len(combined) >= k:
        #                 break
        #             score = scores[idx]
        #             if score < TFIDF_THRESHOLD:
        #                 break
        #             candidate = pool[idx]
        #             cand_lower = candidate.lower()
        #             if cand_lower in seen:
        #                 continue
        #             combined.append(candidate)
        #             seen.add(cand_lower)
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
