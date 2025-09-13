# logic for button flows

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import difflib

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
        cats = []
        for item in self.flow:
            cat = item.get("category")
            if cat and cat not in cats:
                cats.append(cat)
        return cats

    def get_categories(self) -> Dict[str, object]:
        """
        Return dict containing global description and list of top-level categories.
        """
        # Use the first global_description (they are same across items in your JSON)
        global_desc = self.flow[0].get("global_description", "")
        return {
            "global_description": global_desc,
            "categories": self._categories
        }

    def get_subcategories(self, category: str) -> Dict[str, object]:
        """
        Return dict with sub_category_description and list of subcategories.
        """
        subs = []
        sub_desc = ""
        for item in self.flow:
            if item.get("category") == category:
                if item.get("sub_category") and item.get("sub_category") not in subs:
                    subs.append(item["sub_category"])
                # pick sub_category_description from first matching
                if not sub_desc:
                    sub_desc = item.get("sub_category_description", "")
        return {
            "sub_category_description": sub_desc,
            "subcategories": subs
        }

    def get_questions(self, category: str, subcategory: str) -> Dict[str, object]:
        """
        Return dict with description and list of questions for given category+subcategory.
        """
        for item in self.flow:
            if item.get("category") == category and item.get("sub_category") == subcategory:
                return {
                    "description": item.get("description", ""),
                    "questions": item.get("questions", [])
                }
        return {
            "description": "",
            "questions": []
        }

    def get_answer(self, question: str, fuzzy_cutoff: float = 0.7) -> Tuple[Optional[str], Optional[str]]:
        """
        Return (matched_question_text, answer_html) if found.
        Strategy:
          1. Exact match using given question text.
          2. Normalized exact (lower + whitespace).
          3. difflib.get_close_matches against keys in FAQ_MAP to find a near match.
        Returns (matched_key, answer) or (None, None) if nothing found.
        """
        # 1. exact
        if question in self.faq_map:
            return question, self.faq_map[question]

        # 2. normalized
        norm = normalize_text(question)
        if norm in self.faq_map:
            return norm, self.faq_map[norm]

        # 3. fuzzy match
        # Build candidate list of human questions from faq_map (prefer the original Q form if available)
        # We'll extract keys that look like full sentences (contain spaces) to search
        candidates = [k for k in self.faq_map.keys() if len(k) > 10]
        matches = difflib.get_close_matches(norm, candidates, n=3, cutoff=fuzzy_cutoff)
        if matches:
            matched_key = matches[0]
            return matched_key, self.faq_map[matched_key]

        # Not found
        return None, None


# Example usage (when running this file directly)
if __name__ == "__main__":
    handler = ChatFlowHandler()

    print("Loaded categories:")
    for c in handler.get_categories():
        print(" -", c)

    # Example: pick a category/subcategory from flow.json (adjust if not present)
    cat_data = handler.get_categories()
    print("Global description:", cat_data["global_description"])
    print("Categories:", cat_data["categories"])

    # pick the first category for testing
    cat = cat_data["categories"][0]
    subs_data = handler.get_subcategories(cat)
    print("\nSubcategories for", cat, ":", subs_data["subcategories"])

    # Example: questions under a subcategory (if any)
    if subs_data["subcategories"]:
        qlist_data = handler.get_questions(cat, subs_data["subcategories"][0])
        print("\nQuestions under", subs_data["subcategories"][0], ":", qlist_data["questions"])

        if qlist_data["questions"]:
            q = qlist_data["questions"][0]
            matched, answer = handler.get_answer(q)
            print("\nQuestion:", q)
            if answer:
                print("Matched key:", matched)
                print("Answer (HTML snippet):\n", answer[:400])
            else:
                print("No answer found for question:", q)
