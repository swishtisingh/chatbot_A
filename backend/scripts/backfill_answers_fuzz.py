import os, re, difflib, urllib.parse, uuid
from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# -------- Config --------
LANG = "jp"  # change to "jp" for Japanese
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
FAQ_MD_PATH = DATA_DIR / f"HR_FAQ_{LANG}.md"

# -------- DB connection --------
load_dotenv()
host = os.getenv("MYSQL_HOST")
user = os.getenv("MYSQL_USER")
password = urllib.parse.quote_plus(os.getenv("MYSQL_PASS") or "")
db = os.getenv("MYSQL_DB")
port = os.getenv("MYSQL_PORT", "3306")

engine = create_engine(
    f"mysql+mysqlconnector://{user}:{password}@{host}:{port}/{db}",
    future=True,
)

# -------- Helpers --------
def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().strip('"\' ').lower()

def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def parse_md(path: Path):
    text_md = path.read_text(encoding="utf-8")
    blocks = re.split(r"\n-{3,}\s*\n", text_md)
    q_re = re.compile(r"\*\*Q:\*\*\s*(.+?)\s*(?:\n|$)", re.DOTALL)
    a_re = re.compile(r"\*\*A:\*\*\s*(.+)", re.DOTALL)

    out = {}
    for blk in blocks:
        q, a = q_re.search(blk), a_re.search(blk)
        if q and a:
            q_text = q.group(1).strip()
            a_text = a.group(1).strip()
            out[q_text] = a_text          # exact
            out[norm(q_text)] = a_text     # normalized
    return out

FAQ = parse_md(FAQ_MD_PATH)
FAQ_KEYS = list(FAQ.keys())

def fetch_unanswered():
    sql = """
        SELECT q.id, q.question_text
        FROM questions q
        LEFT JOIN answers a ON a.questionId = q.id AND a.language = q.language
        WHERE q.language = :lang AND a.id IS NULL
    """
    with engine.begin() as c:
        return c.execute(text(sql), {"lang": LANG}).fetchall()

def insert_answer(qid, html):
    with engine.begin() as c:
        c.execute(
            text("""
                INSERT INTO answers (id, questionId, answer_html, language, createdAt, updatedAt)
                VALUES (:id, :qid, :ans, :lang, :ca, :ua)
            """),
            {
                "id": str(uuid.uuid4()),
                "qid": qid,
                "ans": html,
                "lang": LANG,
                "ca": now(),
                "ua": now(),
            },
        )

# -------- Main --------
UNANSWERED = fetch_unanswered()
no_match = []

print(f"Found {len(UNANSWERED)} unanswered questions for lang={LANG}")

for qid, qtext in UNANSWERED:
    # exact
    ans = FAQ.get(qtext)
    matched_key = qtext

    # normalized
    if not ans:
        nq = norm(qtext)
        ans = FAQ.get(nq)
        matched_key = nq if ans else matched_key

    # fuzzy
    if not ans:
        nq = norm(qtext)
        m = difflib.get_close_matches(nq, FAQ_KEYS, n=1, cutoff=0.6)
        if m:
            ans = FAQ[m[0]]
            matched_key = m[0]

    if not ans:
        no_match.append(qtext)
        print("❌ No match:", qtext)
        continue

    insert_answer(qid, ans)
    print(f"✔ Inserted for '{qtext}' (matched '{matched_key}')")

print("\n===== DONE =====")
print("Questions missing answers:", len(UNANSWERED))
print("Inserted:", len(UNANSWERED) - len(no_match))
print("Unmatched:", len(no_match))
for q in no_match:
    print(" -", q)
