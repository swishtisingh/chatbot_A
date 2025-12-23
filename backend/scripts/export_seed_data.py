# scripts/export_seed_data.py
import json
from pathlib import Path

from sqlalchemy import create_engine, text

SRC_DB_URL = "mysql+pymysql://user:pass@host:3306/dbname"  # <- dev/uat DB

engine = create_engine(SRC_DB_URL)

TABLES = [
    "answers",
    "questions",
    "sub_categories",
    "categories"
]

OUT_DIR = Path("alembic/data")  # repo ke andar rakho

def export_table(table: str):
    with engine.connect() as conn:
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
