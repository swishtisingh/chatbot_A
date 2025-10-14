# conversation_services.py
from sqlalchemy import text
from db import ENGINE

def get_context_for_conversation(session_id: str, limit: int = 6) -> str:
    """
    Retrieve and format the last `limit` messages of a conversation using raw SQL.
    """
    sql = text("""
        SELECT role, message_text
        FROM messages
        WHERE session_id = :sid
        ORDER BY created_utc DESC
        LIMIT :lim
    """)

    with ENGINE.begin() as conn:
        rows = conn.execute(sql, {"sid": session_id, "lim": limit}).mappings().all()

    # Reverse for chronological order (oldest → newest)
    rows.reverse()

    # Debug: print raw rows
    print(f"[DEBUG] Retrieved {len(rows)} messages for session {session_id}")
    for i, r in enumerate(rows, 1):
        print(f"Message {i}: role={r['role']}, text={r['message_text'][:100]}")  # truncate to 100 chars

    # Format the conversation into readable text
    formatted = "\n".join(
        f"{'User:' if r['role'] == 'user' else 'Bot:'} {r['message_text']}"
        for r in rows if r['message_text']
    )

    # Debug: print formatted context
    print(f"[DEBUG] Formatted session context:\n{formatted}\n=== END OF SESSION CONTEXT ===\n")

    return formatted

