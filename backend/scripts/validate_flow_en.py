
# validate_flow.py
"""
Validation script that directly loads backend/app/flow_handler_en.py by file path
(avoids package import issues caused by folder names like 'Jinji-san').
Run from repo root like:
    python backend/scripts/validate_flow_en.py
"""

from pathlib import Path
import importlib.util
import sys

# 1) Determine paths relative to this script
HERE = Path(__file__).resolve().parent                 # .../backend/scripts
FLOW_HANDLER_PATH = HERE.parent / "app" / "flow_handler_en.py"  # .../backend/app/flow_handler_en.py

print("[validate_flow] expect flow_handler_en at:", FLOW_HANDLER_PATH)
if not FLOW_HANDLER_PATH.exists():
    raise FileNotFoundError(f"Could not find flow_handler_en.py at: {FLOW_HANDLER_PATH}")

# 2) Dynamically load the flow_handler module from file (no package import)
spec = importlib.util.spec_from_file_location("flow_handler_mod", str(FLOW_HANDLER_PATH))
flow_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flow_mod)

# 3) Get ChatFlowHandler class
try:
    ChatFlowHandler = getattr(flow_mod, "ChatFlowHandler")
except AttributeError:
    raise AttributeError("flow_handler_en.py does not define ChatFlowHandler. Check the file.")

def main():
    handler = ChatFlowHandler()
    total_q = 0
    matched = 0
    fuzzy_matches = 0
    missing = []

    for cat in handler.get_categories():
        for sub in handler.get_subcategories(cat):
            qlist = handler.get_questions(cat, sub)
            for q in qlist:
                total_q += 1
                matched_key, answer = handler.get_answer(q)
                if matched_key is None:
                    missing.append({"category": cat, "subcategory": sub, "question": q})
                else:
                    matched += 1
                    # crude heuristic to count fuzzy vs exact
                    if matched_key.lower() != q.lower() and matched_key != q:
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
        print("\nTip: check the exact Q text in HR_FAQ_en.md or increase fuzzy cutoff in handler.get_answer().")
    else:
        print("\nAll questions in flow.json have at least one matched answer.")

if __name__ == "__main__":
    main()
