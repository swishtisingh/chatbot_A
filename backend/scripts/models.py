"""
Schema definitions for HR button-flow data.

Tables: categories → sub_categories → questions → answers
(using UUIDv5 IDs and timestamps)

- Matches the column names used in ingest_buttonflow_in_db.py
- Supports multilingual content via `language`
- Used by create_tables.py to generate MySQL tables
Keep this file in sync with the ingestion logic.
"""


from sqlalchemy import (
    Table,
    Column,
    MetaData,
    String,
    Text,
    Integer,
    DateTime,
    ForeignKey,
)

metadata = MetaData()

# --- CATEGORIES ---
categories = Table(
    "categories",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("name", String(255), nullable=False),
    Column("global_description", Text),
    Column("language", String(10), nullable=False),
    Column("sort_order", Integer, nullable=False, default=0),
    Column("createdAt", DateTime, nullable=False),
    Column("updatedAt", DateTime, nullable=False),
)

# --- SUB-CATEGORIES ---
subcategories = Table(
    "sub_categories",  # ⬅ matches: Table("sub_categories", ...) in your script
    metadata,
    Column("id", String(36), primary_key=True),
    Column("categoryId", String(36), ForeignKey("categories.id"), nullable=False),
    Column("name", String(255), nullable=False),
    Column("description", Text),
    Column("language", String(10), nullable=False),
    Column("sort_order", Integer, nullable=False, default=0),
    Column("createdAt", DateTime, nullable=False),
    Column("updatedAt", DateTime, nullable=False),
)

# --- QUESTIONS ---
questions = Table(
    "questions",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("subCategoryId", String(36), ForeignKey("sub_categories.id"), nullable=False),
    Column("question_text", Text, nullable=False),
    Column("description", Text),
    Column("question_code", String(255)),
    Column("language", String(10), nullable=False),
    Column("sort_order", Integer, nullable=False, default=0),
    Column("createdAt", DateTime, nullable=False),
    Column("updatedAt", DateTime, nullable=False),
)

# --- ANSWERS ---
answers = Table(
    "answers",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("questionId", String(36), ForeignKey("questions.id"), nullable=False),
    Column("answer_html", Text, nullable=False),
    Column("language", String(10), nullable=False),
    Column("createdAt", DateTime, nullable=False),
    Column("updatedAt", DateTime, nullable=False),
)
