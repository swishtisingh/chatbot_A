# @app.get("/get_all_chats"):
# def get_all_chats(page: int = Query(1, ge=1)):

from typing import Dict, Any
import math
from sqlalchemy import text
from db import ENGINE
import csv
import io
from datetime import datetime
#----------------------chats-------------------------

def get_paginated_all_chats(
    page: int = 1,
    page_size: int = 10,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    user_id: str | None = None,
):
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 100))
    offset = (page - 1) * page_size

    # Build WHERE clauses
    # We compute last_activity = MAX(message.ts) fallback to session start (same pattern you already use)
    base_cte = """
        WITH last_act AS (
          SELECT
            s.session_id,
            s.title,
            s.user_id AS owner_user_id,
            COALESCE(MAX(m.created_utc), s.started_utc) AS last_activity
          FROM sessions s
          LEFT JOIN messages m
            ON m.session_id = s.session_id
          {where_sid}
          GROUP BY s.session_id, s.title, s.user_id
        ),
        fb AS (
          SELECT
            f.session_id,
            SUM(CASE WHEN f.rating > 0 THEN 1 ELSE 0 END) AS positive_feedback,
            SUM(CASE WHEN f.rating < 0 THEN 1 ELSE 0 END) AS negative_feedback
          FROM feedback f
          GROUP BY f.session_id
        )
    """

    # dynamic filters
    where_sub = []        # filters applied inside the CTE (on sessions)
    where_outer = []      # filters applied after CTE (on last_activity)

    params = {"limit": page_size, "offset": offset}

    if user_id:
        # session owner filter (your schema stores user_id on sessions too)
        where_sub.append("s.user_id = :uid")
        params["uid"] = user_id

    if from_dt:
        where_outer.append("la.last_activity >= :from_dt")
        params["from_dt"] = from_dt
    if to_dt:
        where_outer.append("la.last_activity < :to_dt")
        params["to_dt"] = to_dt


    where_sid = ""
    if where_sub:
        where_sid = "WHERE " + " AND ".join(where_sub)

    outer_where = ""
    if where_outer:
        outer_where = "WHERE " + " AND ".join(where_outer)

    data_sql = text(f"""
        {base_cte.format(where_sid=where_sid)}
        SELECT
          la.session_id,
          la.title,
          DATE(la.last_activity) AS session_date,
          COALESCE(fb.positive_feedback, 0) AS positive_feedback,
          COALESCE(fb.negative_feedback, 0) AS negative_feedback
        FROM last_act la
        LEFT JOIN fb ON fb.session_id = la.session_id
        {outer_where}
        ORDER BY la.last_activity DESC
        LIMIT :limit OFFSET :offset
    """)

    count_sql = text(f"""
        {base_cte.format(where_sid=where_sid)}
        SELECT COUNT(*) AS total
        FROM last_act la
        {outer_where}
    """)

    with ENGINE.begin() as conn:
        rows = conn.execute(data_sql, params).mappings().all()
        total = conn.execute(count_sql, params).mappings().first()["total"]

    total_pages = math.ceil(total / page_size) if page_size else 1
    return {
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "total_sessions": total,
        "data": rows,
    }

def export_all_sessions() -> bytes:
    """
    Return CSV (bytes) for sessions export WITHOUT the `session_id` column.
    Columns: title, session_date, positive_feedback, negative_feedback
    """
    # NOTE: keep your existing SQL as-is if you like; we will just not write session_id.
    sql = text("""
        WITH last_act AS (
          SELECT
            s.session_id,
            s.title,
            COALESCE(MAX(m.created_utc), s.started_utc) AS last_activity
          FROM sessions s
          LEFT JOIN messages m ON m.session_id = s.session_id
          GROUP BY s.session_id, s.title
        ),
        fb AS (
          SELECT
            f.session_id,
            SUM(CASE WHEN f.rating > 0 THEN 1 ELSE 0 END) AS positive_feedback,
            SUM(CASE WHEN f.rating < 0 THEN 1 ELSE 0 END) AS negative_feedback
          FROM feedback f
          GROUP BY f.session_id
        )
        SELECT
          la.session_id,                                -- we SELECT it but won't write it
          la.title,
          DATE(la.last_activity) AS session_date,
          COALESCE(fb.positive_feedback, 0) AS positive_feedback,
          COALESCE(fb.negative_feedback, 0) AS negative_feedback
        FROM last_act la
        LEFT JOIN fb ON fb.session_id = la.session_id
        ORDER BY la.last_activity DESC
    """)

    with ENGINE.begin() as conn:
        rows = conn.execute(sql).mappings().all()

    # Build CSV without session_id
    buf = io.StringIO()
    writer = csv.writer(buf)
    headers = ["title", "session_date", "positive_feedback", "negative_feedback"]
    writer.writerow(headers)

    for r in rows:
        writer.writerow([
            (r.get("title") or ""),
            (str(r.get("session_date") or "")),
            int(r.get("positive_feedback") or 0),
            int(r.get("negative_feedback") or 0),
        ])

    data = buf.getvalue().encode("utf-8-sig")  # BOM for Excel friendliness
    buf.close()
    return data

def export_all_messages(session_id: int):
    query = text("""
    SELECT 
            m.MESSAGE_TEXT, 
            f.comments, 
            m.is_failed  
        FROM messages m 
        LEFT JOIN feedback f ON m.id = f.message_id
        WHERE m.session_id =:session_id;
    """)
    session_title = text("select title from sessions where session_id = :session_id")
    with ENGINE.begin() as conn:
        rows = conn.execute(query, {"session_id": session_id}).mappings().all()
        title = conn.execute(session_title, {"session_id": session_id}).mappings().first()
    output = io.StringIO()
    writer = csv.writer(output)
    # Write header
    writer.writerow(["conversation", "remarks", "status"])
    # Write data rows
    for row in rows:
        writer.writerow([row["MESSAGE_TEXT"], row["comments"], row["is_failed"]])

    output.seek(0)
    csv_data = output.getvalue()
    return csv_data, title['title']

def get_filtered_chats_(chat_id: str | None,
                        to_date: datetime,
                        from_date: datetime,
                        page: int = 1,
                        page_size: int = 10):
    page       = max(1, int(page))
    page_size  = max(1, min(int(page_size), 100))
    offset     = (page - 1) * page_size

    # Subquery: per-session last_activity = last message time or session start
    sub_sql = """
        SELECT
          s.session_id,
          s.title,
          COALESCE(MAX(m.created_utc), s.started_utc) AS last_activity
        FROM sessions s
        LEFT JOIN messages m
          ON m.session_id = s.session_id
        {where_sid}
        GROUP BY s.session_id, s.title
    """

    # Optional filter by a specific chat (session)
    where_sid = "WHERE s.session_id = :sid" if chat_id else ""
    sub_sql   = sub_sql.format(where_sid=where_sid)

    # Feedback aggregate per session (optional but cheap)
    fb_sql = """
        SELECT
          f.session_id,
          SUM(CASE WHEN f.rating > 0 THEN 1 ELSE 0 END) AS positive_feedback,
          SUM(CASE WHEN f.rating < 0 THEN 1 ELSE 0 END) AS negative_feedback
        FROM feedback f
        GROUP BY f.session_id
    """

    # Final (filtered + paged) data query
    data_sql = f"""
        WITH last_act AS (
          {sub_sql}
        ),
        fb AS (
          {fb_sql}
        )
        SELECT
          la.session_id,
          la.title,
          DATE(la.last_activity) AS session_date,
          COALESCE(fb.positive_feedback, 0) AS positive_feedback,
          COALESCE(fb.negative_feedback, 0) AS negative_feedback
        FROM last_act la
        LEFT JOIN fb ON fb.session_id = la.session_id
        WHERE la.last_activity >= :from_dt AND la.last_activity < :to_dt
        ORDER BY la.last_activity DESC
        LIMIT :limit OFFSET :offset
    """

    # Count uses the SAME filter so pagination is correct
    count_sql = f"""
        SELECT COUNT(*) AS total
        FROM (
          {sub_sql}
        ) t
        WHERE t.last_activity >= :from_dt AND t.last_activity < :to_dt
    """

    params = {
        "from_dt": from_date,
        "to_dt":   to_date,
        "limit":   page_size,
        "offset":  offset,
    }
    if chat_id:
        params["sid"] = chat_id

    with ENGINE.begin() as conn:
        rows = conn.execute(text(data_sql), params).mappings().all()
        total_sessions = conn.execute(text(count_sql), params).mappings().first()["total"]

    total_pages = math.ceil(total_sessions / page_size) if page_size else 1

    return {
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "total_sessions": total_sessions,
        "data": rows,
    }

def list_all_messages_(chat_id: str, page: int = 1, page_size: int = 10, status: str | None = None):
    """
    List messages for a session with optional Success/Failed filter.
    status:
      - None/'' -> all messages
      - 'success' -> only bot messages with is_failed = 0
      - 'failed'  -> only bot messages with is_failed <> 0
    """
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 10), 200))
    offset = (page - 1) * page_size

    # build WHERE conditions
    where = ["m.session_id = :sid"]
    params = {"sid": chat_id, "limit": page_size, "offset": offset}

    if status == "success":
        where.append("m.role = 'bot' AND COALESCE(m.is_failed,0) = 0")
    elif status == "failed":
        where.append("m.role = 'bot' AND COALESCE(m.is_failed,0) <> 0")

    where_sql = " AND ".join(where)

    # count
    count_sql = text(f"SELECT COUNT(*) FROM messages m WHERE {where_sql}")
    # data
    data_sql = text(f"""
        SELECT
          m.id,
          m.session_id,
          m.role,
          m.message_text,
          m.intent,
          COALESCE(m.is_failed,0) AS is_failed,
          m.created_utc
        FROM messages m
        WHERE {where_sql}
        ORDER BY m.created_utc ASC, m.id ASC
        LIMIT :limit OFFSET :offset
    """)

    with ENGINE.begin() as cx:
        total = cx.execute(count_sql, params).scalar() or 0
        rows  = cx.execute(data_sql, params).mappings().all()

    # decorate with human status (only for bot rows)
    data = []
    for r in rows:
        is_failed = int(r["is_failed"] or 0)
        human = ""
        if r["role"] == "bot":
            human = "Success" if is_failed == 0 else "Failed"
        data.append({
            "id": r["id"],
            "session_id": r["session_id"],
            "role": r["role"],
            "message_text": r["message_text"],
            "intent": r["intent"],
            "is_failed": is_failed,
            "status": human,                 # <-- for UI 'Success/Failed'
            "created_utc": r["created_utc"],
        })

    return {
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if page_size else 1,
        "total": total,
        "data": data,
    }
    

    