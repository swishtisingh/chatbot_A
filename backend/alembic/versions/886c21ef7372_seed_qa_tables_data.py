from alembic import op
import sqlalchemy as sa
import json
from pathlib import Path

# revision identifiers
revision = '886c21ef7372'
down_revision = '88120b1924dc'
branch_labels = None
depends_on = None

# Path to alembic/data folder
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

def _load(name: str):
    file_path = DATA_DIR / f"{name}.json"
    if not file_path.exists():
        print(f"WARNING: {file_path} not found")
        return []
    return json.loads(file_path.read_text(encoding="utf-8"))


def upgrade():
    conn = op.get_bind()

    # ------------------------------------------------------------
    # 1) CATEGORIES
    # ------------------------------------------------------------
    for row in _load("categories"):
        conn.execute(sa.text("""
            INSERT INTO categories (
                id, name, global_description, language,
                sort_order, createdAt, updatedAt
            )
            VALUES (
                :id, :name, :global_description, :language,
                :sort_order, :createdAt, :updatedAt
            )
            ON DUPLICATE KEY UPDATE
                name = VALUES(name),
                global_description = VALUES(global_description),
                language = VALUES(language),
                sort_order = VALUES(sort_order),
                createdAt = VALUES(createdAt),
                updatedAt = VALUES(updatedAt)
        """), row)

    # ------------------------------------------------------------
    # 2) SUB CATEGORIES
    # ------------------------------------------------------------
    for row in _load("sub_categories"):
        conn.execute(sa.text("""
            INSERT INTO sub_categories (
                id, categoryId, name, description, language,
                sort_order, createdAt, updatedAt
            )
            VALUES (
                :id, :categoryId, :name, :description, :language,
                :sort_order, :createdAt, :updatedAt
            )
            ON DUPLICATE KEY UPDATE
                name = VALUES(name),
                description = VALUES(description),
                language = VALUES(language),
                sort_order = VALUES(sort_order),
                createdAt = VALUES(createdAt),
                updatedAt = VALUES(updatedAt)
        """), row)

    # ------------------------------------------------------------
    # 3) QUESTIONS
    # ------------------------------------------------------------
    for row in _load("questions"):
        conn.execute(sa.text("""
            INSERT INTO questions (
                id, subCategoryId, question_text, description,
                question_code, language, sort_order,
                createdAt, updatedAt
            )
            VALUES (
                :id, :subCategoryId, :question_text, :description,
                :question_code, :language, :sort_order,
                :createdAt, :updatedAt
            )
            ON DUPLICATE KEY UPDATE
                question_text = VALUES(question_text),
                description = VALUES(description),
                question_code = VALUES(question_code),
                language = VALUES(language),
                sort_order = VALUES(sort_order),
                createdAt = VALUES(createdAt),
                updatedAt = VALUES(updatedAt)
        """), row)

    # ------------------------------------------------------------
    # 4) ANSWERS
    # ------------------------------------------------------------
    for row in _load("answers"):
        conn.execute(sa.text("""
            INSERT INTO answers (
                id, questionId, answer_html, language,
                createdAt, updatedAt
            )
            VALUES (
                :id, :questionId, :answer_html, :language,
                :createdAt, :updatedAt
            )
            ON DUPLICATE KEY UPDATE
                answer_html = VALUES(answer_html),
                language = VALUES(language),
                createdAt = VALUES(createdAt),
                updatedAt = VALUES(updatedAt)
        """), row)


def downgrade():
    # Usually we don't delete seed data
    pass
