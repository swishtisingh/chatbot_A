# logic for button flows

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import difflib
import hashlib

from pathlib import Path

# backend/app/flow_handler_en.py → go up to backend/, then into data/
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

FLOW_PATH = DATA_DIR / "flow_en.json"
FAQ_MD_PATH = DATA_DIR / "HR_FAQ_en.md"

if not FLOW_PATH.exists():
    raise FileNotFoundError(f"flow.json not found at {FLOW_PATH}")
if not FAQ_MD_PATH.exists():
    raise FileNotFoundError(f"FAQ file not found at {FAQ_MD_PATH}")

#FLOW_PATH = Path(r"..\data\flow_en.json")
#FAQ_MD_PATH = Path(r"..\data\HR_FAQ_en.md")

print("Checking paths:")
print(" FLOW_PATH ->", FLOW_PATH)
print("  exists?  ->", FLOW_PATH.exists())
print(" FAQ_MD_PATH ->", FAQ_MD_PATH)
print("  exists?  ->", FAQ_MD_PATH.exists())

if not FLOW_PATH.exists():
    raise FileNotFoundError(f"flow.json not found at {FLOW_PATH}")
if not FAQ_MD_PATH.exists():
    raise FileNotFoundError(f"HR_FAQ_en.md not found at {FAQ_MD_PATH}")


# --- Load flow.json ---
with open(FLOW_PATH, "r", encoding="utf-8") as f:
    FLOW_DATA = json.load(f)


# --- Parse markdown FAQ into a mapping question -> answer_html ---
def parse_md_faq(md_path: Path) -> Dict[str, str]:
    """
    Parse a markdown file where each QA block looks like:
    ## <ID>
    **Q:** question text
    **A:** answer html (may contain newlines / links / html)
    ---
    Returns dict mapping question_text -> answer_html (raw)
    """
    text = md_path.read_text(encoding="utf-8")
    # Split entries by the standard separator line '---' used in your file
    blocks = re.split(r"\n-{3,}\s*\n", text)

    qa_map: Dict[str, str] = {}
    q_pattern = re.compile(r"\*\*Q:\*\*\s*(.+?)\s*(?:\n|$)", re.DOTALL)
    a_pattern = re.compile(r"\*\*A:\*\*\s*(.+)", re.DOTALL)

    for blk in blocks:
        # try to find Q and A inside each block
        q_match = q_pattern.search(blk)
        a_match = a_pattern.search(blk)
        if q_match and a_match:
            q_text = q_match.group(1).strip()
            a_text = a_match.group(1).strip()
            # Strip trailing separators if present
            a_text = a_text.rstrip("\n")
            # Normalize question whitespace to create a cleaner key
            qa_map[normalize_text(q_text)] = a_text
            # Also keep the original question as key for exact lookup
            qa_map[q_text] = a_text

    return qa_map


def normalize_text(s: str) -> str:
    """Simple normalization: collapse whitespace, lower, strip punctuation at ends."""
    s2 = re.sub(r"\s+", " ", s).strip()
    s2 = s2.strip('"\' ')
    return s2.lower()


FAQ_MAP = parse_md_faq(FAQ_MD_PATH)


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

    # 🔹 Utility: generate a short unique code for a given text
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
            "selected": None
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
            "selected": None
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
                    "selected": None
                }

        return {
            "description": "",
            "buttons": [],
            "selected": None
        }

    def get_answer(self, category: str, subcategory: str, question_id: str, fuzzy_cutoff: float = 0.7) -> Dict[str, object]:
        """
        Return answer for a given question_id (short code).
        Strategy:
        1. Match ID against questions in flow.
        2. Lookup answer in FAQ_MAP using full text.
        3. If not found, try fuzzy match using normalized text.
        Returns dict with question, answer, selected=id.
        """
        # 1️⃣ Exact match by ID
        for item in self.flow:
            if item.get("category") == category and item.get("sub_category") == subcategory:
                for q in item.get("questions", []):
                    if self._make_code(q) == question_id:
                        return {
                            "question": q,
                            "answer": self.faq_map.get(q, "Answer not available"),
                            "selected": question_id
                        }

        # 2️⃣ Fuzzy fallback (normalize + difflib)
        def normalize_text(text: str) -> str:
            return " ".join(text.lower().split())

        norm_question = normalize_text(question_id)  # assuming user typed the question text if ID fails
        candidates = [k for k in self.faq_map.keys() if len(k) > 10]
        matches = difflib.get_close_matches(norm_question, candidates, n=1, cutoff=fuzzy_cutoff)

        if matches:
            matched_key = matches[0]
            return {
                "question": matched_key,
                "answer": self.faq_map.get(matched_key, "Answer not available"),
                "selected": self._make_code(matched_key)
            }

        # 3️⃣ Not found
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
                print("\nChosen question:", q_label, f"(id={q_id})")

                # --- Answer ---
                ans_data = handler.get_answer(cat_label, sub_label, q_id)
                print("\nAnswer for:", ans_data["question"])
                print("Matched id:", ans_data["selected"])
                print("Answer (HTML snippet):\n", ans_data["answer"][:400])
