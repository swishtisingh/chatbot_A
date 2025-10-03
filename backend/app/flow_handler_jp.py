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

FLOW_PATH = DATA_DIR / "flow_jp.json"
FAQ_MD_PATH = DATA_DIR / "HR_FAQ_jp.md"

if not FLOW_PATH.exists():
    raise FileNotFoundError(f"flow.json not found at {FLOW_PATH}")
if not FAQ_MD_PATH.exists():
    raise FileNotFoundError(f"FAQ file not found at {FAQ_MD_PATH}")

#FLOW_PATH = Path(r"..\data\flow_jp.json")
#FAQ_MD_PATH = Path(r"..\data\HR_FAQ_jp.md")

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
    **Q:** question (one or more Q lines)
    **A:** answer (may contain newlines / links / html)
    ---
    Returns dict mapping question_text -> answer_html (raw).
    """
    text = md_path.read_text(encoding="utf-8")
    # Split entries by the standard separator line '---' used in your file
    blocks = re.split(r"\n-{3,}\s*\n", text)

    qa_map: Dict[str, str] = {}

    # Find each Q: up to the next Q: or A: or end-of-block
    q_pattern = re.compile(r"\*\*Q:\*\*\s*(.+?)(?=\n\*\*Q:|\n\*\*A:|$)", re.DOTALL)
    # Capture A: content up to the next block separator or end-of-block
    a_pattern = re.compile(r"\*\*A:\*\*\s*(.+?)(?=\n-{3,}\s*\n|$)", re.DOTALL)

    for blk in blocks:
        q_matches = q_pattern.findall(blk)   # <-- ensures q_matches is defined (list, maybe empty)
        a_match = a_pattern.search(blk)
        if not q_matches or not a_match:
            # skip blocks that don't have both Q and A
            continue

        a_text = a_match.group(1).strip().rstrip("\n")
        for q in q_matches:
            q_text = q.strip()
            # store both normalized and original forms so lookups work either way
            qa_map[normalize_text(q_text)] = a_text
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

    def get_answer(self, question: str, fuzzy_cutoff: float = 0.7) -> Dict[str, object]:
        """
        Return answer for a given question text using fuzzy matching.
        Strategy:
        1. Try exact match using the text.
        2. Normalize text (lowercase, collapse spaces) and check again.
        3. Use difflib.get_close_matches for fuzzy match if still not found.
        Returns dict with question, answer, selected=hash of question.
        """
        def normalize_text(text: str) -> str:
            return " ".join(text.lower().split())

        # 1️⃣ Exact match
        if question in self.faq_map:
            return {
                "question": question,
                "answer": self.faq_map[question],
                "selected": self._make_code(question)
            }

        # 2️⃣ Normalized match
        norm_q = normalize_text(question)
        if norm_q in self.faq_map:
            return {
                "question": norm_q,
                "answer": self.faq_map[norm_q],
                "selected": self._make_code(norm_q)
            }

        # 3️⃣ Fuzzy match
        candidates = [k for k in self.faq_map.keys() if len(k) > 10]  # consider full questions only
        matches = difflib.get_close_matches(norm_q, candidates, n=1, cutoff=fuzzy_cutoff)
        if matches:
            matched_key = matches[0]
            return {
                "question": matched_key,
                "answer": self.faq_map[matched_key],
                "selected": self._make_code(matched_key)
            }

        # Not found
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

                # ✅ New fuzzy-only call
                ans_data = handler.get_answer(q_label)

                print("\nAnswer for:", ans_data["question"])
                print("Answer (HTML snippet):\n", ans_data["answer"][:400])

