"""
Creates all database tables defined in models.py.

- Loads MySQL credentials from .env
- Builds a SQLAlchemy engine
- Calls metadata.create_all() to create categories, sub_categories,
  questions, and answers tables
Run this once to initialize the schema before running the ingestion script.
"""

import os
import urllib.parse
from dotenv import load_dotenv
from sqlalchemy import create_engine
from models import metadata

load_dotenv()

host = os.getenv("MYSQL_HOST")
user = os.getenv("MYSQL_USER")
password = os.getenv("MYSQL_PASS")
database = os.getenv("MYSQL_DB")
port = os.getenv("MYSQL_PORT", "3306")

encoded_pw = urllib.parse.quote_plus(password or "")
conn_str = f"mysql+mysqlconnector://{user}:{encoded_pw}@{host}:{port}/{database}"

engine = create_engine(conn_str, future=True)

if __name__ == "__main__":
    print("🚀 Creating tables (categories, sub_categories, questions, answers)...")
    metadata.create_all(engine)
    print("✅ Done.")
