# validate_flow_jp.py
"""
Validation script that directly loads backend/app/flow_handler_jp.py by file path.
Run from repo root like:
    python backend/scripts/validate_flow_jp.py
"""

from pathlib import Path
import importlib.util
import sys

HERE = Path(__file__).resolve().parent                 # .../backend/scripts
FLOW_HANDLER_PATH = HERE.parent / "app" / "flow_handler_jp.py"

print("[validate_flow] expect flow_handler at:", FLOW_HANDLER_PATH)
if not FLOW_HANDLER_PATH.exists():
    raise FileNotFoundError(f"Could not find flow_handler_jp.py at: {FLOW_HANDLER_PATH}")

# Dynamically load the flow_handler module from file (no package import)
spec = importlib.util.spec_from_file_location("flow_handler_mod", str(FLOW_HANDLER_PATH))
flow_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flow_mod)

# Get ChatFlowHandler class
try:
    ChatFlowHandler = getattr(flow_mod, "ChatFlowHandler")
except AttributeError:
    raise AttributeError("flow_handler_jp.py does not define ChatFlowHandler. Check the file.")

# Helper to extract a usable question string from different possible question item types
def extract_question_text(q_item):
    if q_item is None:
        return ""
    if isinstance(q_item, str):
        return q_item.strip()
    if isinstance(q_item, dict):
        # common possible keys where the question text might live:
        for k in ("question", "q", "text", "label", "title", "name"):
            v = q_item.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        # fallback to first string value we can find
        for v in q_item.values():
            if isinstance(v, str) and v.strip():
                return v.strip()
        return ""
    # fallback to str conversion
    return str(q_item).strip()

def main():
    handler = ChatFlowHandler()

    # get_categories returns a dict like {"global_description": "...", "categories": [...]}
    cats_ret = handler.get_categories()
    if isinstance(cats_ret, dict):
        categories = cats_ret.get("categories", [])
    else:
        # backward compatibility: if handler returns a plain list
        categories = cats_ret

    total_q = 0
    matched = 0
    fuzzy_matches = 0
    missing = []

    # get a normalize function from the loaded module if available (used for fuzzy heuristic)
    normalize = getattr(flow_mod, "normalize_text", lambda s: s.lower().strip())

    for cat in categories:
        subs_ret = handler.get_subcategories(cat)
        # subs_ret is expected to be a dict {"sub_category_description": "...", "subcategories": [...]}
        if isinstance(subs_ret, dict):
            subcategories = subs_ret.get("subcategories", [])
        else:
            subcategories = subs_ret

        for sub in subcategories:
            qdata = handler.get_questions(cat, sub)
            # qdata expected to be {"description": "...", "questions": [...]}
            if isinstance(qdata, dict):
                qlist = qdata.get("questions", [])
            else:
                qlist = qdata

            for q_item in qlist:
                q_text = extract_question_text(q_item)
                if not q_text:
                    continue
                total_q += 1
                matched_key, answer = handler.get_answer(q_text)
                if matched_key is None:
                    missing.append({"category": cat, "subcategory": sub, "question": q_text})
                else:
                    matched += 1
                    # crude fuzzy heuristic using normalize_text
                    try:
                        mk_norm = normalize(matched_key)
                    except Exception:
                        mk_norm = str(matched_key).lower().strip()
                    try:
                        q_norm = normalize(q_text)
                    except Exception:
                        q_norm = str(q_text).lower().strip()
                    if mk_norm != q_norm and matched_key != q_text:
                        fuzzy_matches += 1

    print("\nFlow validation results")
    print("=======================")
    print(f"Total questions scanned : {total_q}")
    print(f"Matched (exact or fuzzy) : {matched}")
    print(f" - of which fuzzy matches : {fuzzy_matches}")
    print(f"Missing answers          : {len(missing)}")

    if missing:
        print("\nList of missing (first 50 shown):")
        for m in missing[:50]:
            print(f" - [{m['category']} > {m['subcategory']}] {m['question']}")
        print("\nTip: check the exact Q text in HR_FAQ_jp.md or increase fuzzy cutoff in handler.get_answer().")
    else:
        print("\nAll questions in flow.json have at least one matched answer.")

if __name__ == "__main__":
    main()
