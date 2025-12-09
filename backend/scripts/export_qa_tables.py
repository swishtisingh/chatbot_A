# scripts/export_qa_tables.py
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # .../backend
if str(BASE_DIR) not in sys.path:
    sys.path.append(str(BASE_DIR))

from app.core.database import ENGINE, text  

TABLES = [
    "categories",
    "sub_categories",
    "questions",
    "answers",
]

OUT_DIR = BASE_DIR / "alembic" / "data"  


def export_table(table: str):
    with ENGINE.connect() as conn:
        result = conn.execute(text(f"SELECT * FROM {table}"))
        rows = [dict(row._mapping) for row in result]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = OUT_DIR / f"{table}.json"
    out_file.write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    print(f"{table}: exported {len(rows)} rows -> {out_file}")


def main():
    for t in TABLES:
        export_table(t)


if __name__ == "__main__":
    main()
