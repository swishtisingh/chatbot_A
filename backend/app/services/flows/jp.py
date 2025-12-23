"""
logic for button flows
"""

from pathlib import Path
import json, re, difflib, hashlib
from typing import Dict, List

import os, urllib.parse
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError

load_dotenv()
host = os.getenv("MYSQL_HOST")
user = os.getenv("MYSQL_USER")
password = os.getenv("MYSQL_PASS")
database = os.getenv("MYSQL_DB")
port = os.getenv("MYSQL_PORT", "3306")

encoded_pw = urllib.parse.quote_plus(password or "")
engine = create_engine(
    f"mysql+mysqlconnector://{user}:{encoded_pw}@{host}:{port}/{database}",
    future=True,
)

BASE_DIR = Path(__file__).resolve().parents[3]
LANG = "jp"
FLOW_JSON = BASE_DIR / "data" / "flow_jp.json"
FAQ_MD = BASE_DIR / "data" / "HR_FAQ_jp.md"


def normalize_text(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().strip('"\' ').lower()


def build_flow_from_db():
    with engine.begin() as conn:
        rows = conn.execute(
            text(
                """
                SELECT
                    c.name AS category,
                    c.global_description,
                    s.name AS sub_category,
                    s.description AS sub_category_description,
                    q.question_text,
                    q.description AS question_description,
                    c.sort_order AS cat_sort,
                    s.sort_order AS sub_sort,
                    q.sort_order AS q_sort
                FROM categories c
                JOIN sub_categories s ON s.categoryId = c.id
                JOIN questions q ON q.subCategoryId = s.id
                WHERE c.language = :lang
                  AND s.language = :lang
                  AND q.language = :lang
                ORDER BY cat_sort, sub_sort, q_sort
                """
            ),
            {"lang": LANG},
        ).mappings().all()

    flow = []
    buckets = {}
    for r in rows:
        key = (r["category"], r["sub_category"])
        if key not in buckets:
            buckets[key] = {
                "category": r["category"],
                "global_description": r["global_description"] or "",
                "sub_category": r["sub_category"],
                "sub_category_description": r["sub_category_description"] or "",
                "description": r["question_description"] or "",
                "questions": [],
            }
            flow.append(buckets[key])
        buckets[key]["questions"].append(r["question_text"])
    return flow


def build_flow_from_file():
    if not FLOW_JSON.exists():
        raise FileNotFoundError(f"{FLOW_JSON} not found")
    return json.loads(FLOW_JSON.read_text(encoding="utf-8"))


def build_faq_map_from_db():
    qa: Dict[str, str] = {}
    with engine.begin() as conn:
        rows = conn.execute(
            text(
                """
                SELECT q.question_text, a.answer_html
                FROM questions q
                JOIN answers a ON a.questionId = q.id
                WHERE q.language = :lang
                """
            ),
            {"lang": LANG},
        ).all()
    for q_text, answer in rows:
        qa[q_text] = answer
        qa[normalize_text(q_text)] = answer
    return qa


def build_faq_map_from_file():
    if not FAQ_MD.exists():
        raise FileNotFoundError(f"{FAQ_MD} not found")
    text_content = FAQ_MD.read_text(encoding="utf-8")
    blocks = re.split(r"\n-{3,}\s*\n", text_content)
    qa_map: Dict[str, str] = {}
    q_pattern = re.compile(r"\*\*Q:\*\*\s*(.+?)(?=\n\*\*Q:|\n\*\*A:|$)", re.DOTALL)
    a_pattern = re.compile(r"\*\*A:\*\*\s*(.+?)(?=\n-{3,}\s*\n|$)", re.DOTALL)

    for blk in blocks:
        q_matches = q_pattern.findall(blk)
        a_match = a_pattern.search(blk)
        if not q_matches or not a_match:
            continue
        a_text = a_match.group(1).strip().rstrip("\\n")
        for q in q_matches:
            q_text = q.strip()
            qa_map[normalize_text(q_text)] = a_text
            qa_map[q_text] = a_text

    return qa_map


def _load_flow_and_faq():
    """
    Prefer DB data, but merge in file-based entries for anything missing.
    If DB is empty or unavailable, fall back to file.
    """
    flow_db = faq_db = None
    try:
        flow_db = build_flow_from_db()
        faq_db = build_faq_map_from_db()
    except Exception:
        flow_db = faq_db = None

    try:
        flow_file = build_flow_from_file()
    except Exception:
        flow_file = []
    try:
        faq_file = build_faq_map_from_file()
    except Exception:
        faq_file = {}

    # Start with DB data if present.
    flow = list(flow_db or [])
    faq = dict(faq_db or {})

    # Merge missing flow entries from file (by category + subcategory).
    if flow_file:
        existing_keys = {(item.get("category"), item.get("sub_category")) for item in flow}
        for item in flow_file:
            key = (item.get("category"), item.get("sub_category"))
            if key not in existing_keys:
                flow.append(item)

    # Merge FAQ entries; keep DB answers if present.
    if faq_file:
        for q, a in faq_file.items():
            faq.setdefault(q, a)

    # If still empty, fall back to file entirely.
    if not flow and flow_file:
        flow = flow_file
    if not faq and faq_file:
        faq = faq_file

    return flow, faq


FLOW_DATA, FAQ_MAP = _load_flow_and_faq()


# --- Flow handler class ---
class ChatFlowHandler:
    def __init__(self, flow_data=FLOW_DATA, faq_map=FAQ_MAP):
        self.flow = flow_data
        self.faq_map = faq_map
        self._categories = self._extract_categories()

    def _extract_categories(self) -> List[str]:
        """
        Collect unique top-level categories from flow.
        """
        cats = []
        for item in self.flow:
            cat = item.get("category")
            if cat and cat not in cats:
                cats.append(cat)
        return cats

    # Utility: generate a short unique code for a given text
    def _make_code(self, text: str) -> str:
        """
        Generate short 8-character hash code for use as IDs in buttons/URLs.
        This avoids putting full text in the URL.
        """
        return hashlib.md5(text.encode()).hexdigest()[:8]

    def get_categories(self) -> Dict[str, object]:
        """
        Return dict containing global description and list of top-level categories
        in button-friendly format.
        """
        global_desc = self.flow[0].get("global_description", "")
        return {
            "global_description": global_desc,
            # Convert categories into {id, label} pairs
            "buttons": [{"id": self._make_code(cat), "label": cat} for cat in self._categories],
            "selected": None,
        }

    def get_subcategories(self, category: str) -> Dict[str, object]:
        """
        Return dict with sub_category_description and list of subcategories
        in button-friendly format.
        """
        subs = []
        sub_desc = ""
        for item in self.flow:
            if item.get("category") == category:
                if item.get("sub_category") and item.get("sub_category") not in subs:
                    subs.append(item["sub_category"])
                # Pick first available sub_category_description
                if not sub_desc:
                    sub_desc = item.get("sub_category_description", "")

        return {
            "sub_category_description": sub_desc,
            "buttons": [{"id": self._make_code(sub), "label": sub} for sub in subs],
            "selected": None,
        }

    def get_questions(self, category: str, subcategory: str) -> Dict[str, object]:
        """
        Return dict with description and list of questions
        in button-friendly format (id + label).
        """
        for item in self.flow:
            if item.get("category") == category and item.get("sub_category") == subcategory:
                qs = item.get("questions", [])
                return {
                    "description": item.get("description", ""),
                    "buttons": [{"id": self._make_code(q), "label": q} for q in qs],
                    "selected": None,
                }

        return {"description": "", "buttons": [], "selected": None}

    def get_answer(self, question: str, fuzzy_cutoff: float = 0.7) -> Dict[str, object]:
        """
        Return answer for a given question (text-based lookup).
        Strategy:
        1. Try exact text match in FAQ map.
        2. If not found, try fuzzy match using normalized text.
        Returns dict with question, answer.
        """
        import difflib

        # 1) Exact match
        if question in self.faq_map:
            return {"question": question, "answer": self.faq_map[question], "selected": None}

        # 2) Fuzzy fallback
        def normalize_text(text: str) -> str:
            return " ".join(text.lower().split())

        norm_question = normalize_text(question)
        candidates = [normalize_text(k) for k in self.faq_map.keys() if len(k) > 10]
        matches = difflib.get_close_matches(norm_question, candidates, n=1, cutoff=fuzzy_cutoff)

        if matches:
            matched_key = next(k for k in self.faq_map.keys() if normalize_text(k) == matches[0])
            return {
                "question": matched_key,
                "answer": self.faq_map.get(matched_key, "Answer not available"),
                "selected": None,
            }

        # 3) Not found
        return {"question": "", "answer": "Not found", "selected": None}


# Example usage (when running this file directly)
if __name__ == "__main__":
    handler = ChatFlowHandler()

    # --- Categories ---
    cat_data = handler.get_categories()
    print("Global description:", cat_data["global_description"])
    print("Categories (buttons):")
    for btn in cat_data["buttons"]:
        print(" -", btn["label"], f"(id={btn['id']})")

    # Pick the first category button for testing
    if cat_data["buttons"]:
        cat_btn = cat_data["buttons"][0]
        cat_label = cat_btn["label"]
        print("\nChosen category:", cat_label)

        # --- Subcategories ---
        subs_data = handler.get_subcategories(cat_label)
        print("Subcategories (buttons):")
        for btn in subs_data["buttons"]:
            print(" -", btn["label"], f"(id={btn['id']})")

        if subs_data["buttons"]:
            sub_btn = subs_data["buttons"][0]
            sub_label = sub_btn["label"]
            print("\nChosen subcategory:", sub_label)

            # --- Questions ---
            qlist_data = handler.get_questions(cat_label, sub_label)
            print("Questions (buttons):")
            for btn in qlist_data["buttons"]:
                print(" -", btn["label"], f"(id={btn['id']})")

            if qlist_data["buttons"]:
                q_btn = qlist_data["buttons"][0]
                q_id = q_btn["id"]
                q_label = q_btn["label"]

                # Old call (wrong for fuzzy-only)
                # ans_data = handler.get_answer(cat_label, sub_label, q_id)

                # ƒo. New fuzzy-only call
                ans_data = handler.get_answer(q_label)

                print("\nAnswer for:", ans_data["question"])
                print("Answer (HTML snippet):\n", ans_data["answer"][:400])
