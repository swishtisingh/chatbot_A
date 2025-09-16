# validate_flow.py
"""

Usage (run from repo root):
    # Validate English only
    python backend/scripts/validate_flow.py --lang en

    # Validate Japanese only
    python backend/scripts/validate_flow.py --lang jp

    # Validate all available flow_handler_*.py
    python backend/scripts/validate_flow.py --lang all
"""

import argparse
from pathlib import Path
import importlib.util
import sys


def extract_question_text(q_item):
    """Extract usable question string from different possible formats."""
    if q_item is None:
        return ""
    if isinstance(q_item, str):
        return q_item.strip()
    if isinstance(q_item, dict):
        for k in ("question", "q", "text", "label", "title", "name"):
            v = q_item.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        # fallback: first non-empty string value
        for v in q_item.values():
            if isinstance(v, str) and v.strip():
                return v.strip()
        return ""
    return str(q_item).strip()


def validate_flow(lang: str):
    """Validate a single language flow handler file."""
    HERE = Path(__file__).resolve().parent
    flow_file = HERE.parent / "app" / f"flow_handler_{lang}.py"

    print(f"\n[validate_flow] Checking flow_handler_{lang}.py at:", flow_file)
    if not flow_file.exists():
        print(f"❌ Could not find {flow_file.name}, skipping.")
        return

    # dynamic import
    spec = importlib.util.spec_from_file_location("flow_handler_mod", str(flow_file))
    flow_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(flow_mod)

    try:
        ChatFlowHandler = getattr(flow_mod, "ChatFlowHandler")
    except AttributeError:
        print(f"❌ {flow_file.name} does not define ChatFlowHandler. Skipping.")
        return

    handler = ChatFlowHandler()

    # categories can be dict {"categories": [...]} or list
    cats_ret = handler.get_categories()
    categories = cats_ret.get("categories", []) if isinstance(cats_ret, dict) else cats_ret

    total_q = 0
    matched = 0
    fuzzy_matches = 0
    missing = []

    normalize = getattr(flow_mod, "normalize_text", lambda s: str(s).lower().strip())

    for cat in categories:
        subs_ret = handler.get_subcategories(cat)
        subcategories = subs_ret.get("subcategories", []) if isinstance(subs_ret, dict) else subs_ret

        for sub in subcategories:
            qdata = handler.get_questions(cat, sub)
            qlist = qdata.get("questions", []) if isinstance(qdata, dict) else qdata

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
                    mk_norm = normalize(matched_key)
                    q_norm = normalize(q_text)
                    if mk_norm != q_norm and matched_key != q_text:
                        fuzzy_matches += 1

    print("\nFlow validation results")
    print("=======================")
    print(f"Language                : {lang}")
    print(f"Total questions scanned : {total_q}")
    print(f"Matched (exact/fuzzy)   : {matched}")
    print(f" - of which fuzzy       : {fuzzy_matches}")
    print(f"Missing answers         : {len(missing)}")

    if missing:
        print("\nList of missing (first 50 shown):")
        for m in missing[:50]:
            print(f" - [{m['category']} > {m['subcategory']}] {m['question']}")
        print(f"\nTip: check the exact Q text in HR_FAQ_{lang}.md "
              f"or increase fuzzy cutoff in handler.get_answer().")
    else:
        print("\n✅ All questions in flow.json have at least one matched answer.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate flow handler files.")
    parser.add_argument("--lang", required=True,
                        help="Language code (en, jp, etc.) or 'all' to validate all.")
    args = parser.parse_args()

    if args.lang == "all":
        HERE = Path(__file__).resolve().parent
        app_dir = HERE.parent / "app"
        for flow_file in sorted(app_dir.glob("flow_handler_*.py")):
            lang_code = flow_file.stem.replace("flow_handler_", "")
            validate_flow(lang_code)
    else:
        validate_flow(args.lang)
