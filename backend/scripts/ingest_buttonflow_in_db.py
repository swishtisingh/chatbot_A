
"""
Ingests HR button-flow data into MySQL.

- Reads categories, subcategories, and questions from JSON.
- Reads matching question codes and answers from markdown.
- Generates stable UUIDv5 IDs using normalized text (prevents duplicates).
- Inserts data with INSERT IGNORE (safe to re-run).
- Stores full hierarchy: category → subcategory → question → answer.
- Supports multiple languages via the LANG setting.
"""

import os, re, json, uuid, urllib.parse
from datetime import datetime, timezone
from dotenv import load_dotenv
from sqlalchemy import create_engine, MetaData, Table, insert

# ----------------------------------------------------
# CONFIG
# ----------------------------------------------------
BUTTON_FLOW_FILE = "./data/flow_jp.json"
ANSWER_FILE = "./data/HR_FAQ_jp.md"
LANG = "jp"
NAMESPACE = uuid.NAMESPACE_URL

# ----------------------------------------------------
# ENV & DATABASE
# ----------------------------------------------------
load_dotenv()
host = os.getenv("MYSQL_HOST")
user = os.getenv("MYSQL_USER")
password = os.getenv("MYSQL_PASS")
database = os.getenv("MYSQL_DB")
port = os.getenv("MYSQL_PORT", "3306")

encoded_pw = urllib.parse.quote_plus(password)
conn_str = f"mysql+mysqlconnector://{user}:{encoded_pw}@{host}:{port}/{database}"

engine = create_engine(conn_str, future=True)
metadata = MetaData()

categories = Table("categories", metadata, autoload_with=engine)
subcategories = Table("sub_categories", metadata, autoload_with=engine)
questions = Table("questions", metadata, autoload_with=engine)
answers = Table("answers", metadata, autoload_with=engine)

# ----------------------------------------------------
# HELPERS
# ----------------------------------------------------
def uuid5(seed: str):
    return str(uuid.uuid5(NAMESPACE, seed))

def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def norm(s: str) -> str:
    """Normalize text for stable UUID generation."""
    return re.sub(r"\s+", " ", s.strip()).lower()

# Parse answer markdown blocks (### CODE + Q + A)
def parse_answers(md_text):
    blocks = md_text.split("---")
    mapping = {}

    q_code_re = re.compile(r"^##\s*(.+)", re.MULTILINE)
    q_text_re = re.compile(r"\*\*Q:\*\*\s*(.+)")
    a_text_re = re.compile(r"\*\*A:\*\*\s*(.+?)(?=\n---|$)", re.DOTALL)   # non-greedy & stops at next block

    for block in blocks:
        code = q_code_re.search(block)
        qtxt = q_text_re.search(block)
        ans = a_text_re.search(block)

        if not (code and qtxt and ans):
            continue

        mapping[qtxt.group(1).strip()] = {
            "code": code.group(1).strip(),
            "answer_html": ans.group(1).strip(),
        }

    return mapping

# ----------------------------------------------------
# LOAD DATA
# ----------------------------------------------------
with open(BUTTON_FLOW_FILE, "r", encoding="utf-8") as f:
    flow = json.load(f)

with open(ANSWER_FILE, "r", encoding="utf-8") as f:
    answer_map = parse_answers(f.read())

# ----------------------------------------------------
# INGEST LOGIC
# ----------------------------------------------------
with engine.begin() as conn:
    for c_idx, item in enumerate(flow):

        # CATEGORY
        cat_name = item["category"]
        cat_id = uuid5(f"category:{LANG}:{norm(cat_name)}")

        conn.execute(insert(categories).prefix_with("IGNORE"), {
            "id": cat_id,
            "name": cat_name,
            "global_description": item["global_description"],
            "language": LANG,
            "sort_order": c_idx, #sort_order controls how items should be displayed to the user
            "createdAt": now(),
            "updatedAt": now(),
        })

        # SUBCATEGORY
        sub_name = item["sub_category"]
        sub_id = uuid5(f"subcategory:{LANG}:{norm(cat_name)}:{norm(sub_name)}")

        conn.execute(insert(subcategories).prefix_with("IGNORE"), {
            "id": sub_id,
            "categoryId": cat_id,
            "name": sub_name,
            "description": item["sub_category_description"],
            "language": LANG,
            "sort_order": 0,
            "createdAt": now(),
            "updatedAt": now(),
        })

        # QUESTIONS & ANSWERS
        for q_idx, q_text in enumerate(item["questions"]):

            q_id = uuid5(
                f"question:{LANG}:{norm(cat_name)}:{norm(sub_name)}:{norm(q_text)}"
            )

            # Lookup answer
            found = answer_map.get(q_text, {})
            q_code = found.get("code")
            ans_html = found.get("answer_html", "")

            # Save question
            conn.execute(insert(questions).prefix_with("IGNORE"), {
                "id": q_id,
                "subCategoryId": sub_id,
                "question_text": q_text,
                "question_code": q_code,
                "language": LANG,
                "sort_order": q_idx,
                "createdAt": now(),
                "updatedAt": now(),
            })

            # Save answer
            if ans_html:
                a_id = uuid5(f"answer:{LANG}:{norm(q_text)}")
                conn.execute(insert(answers).prefix_with("IGNORE"), {
                    "id": a_id,
                    "questionId": q_id,
                    "answer_html": ans_html,
                    "language": LANG,
                    "createdAt": now(),
                    "updatedAt": now(),
                })

print("✓ Ingestion completed successfully.")
