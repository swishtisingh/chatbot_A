from __future__ import annotations

import csv
import io
import math
import re
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from html import unescape
from html.parser import HTMLParser
from typing import Any, Dict

import xlsxwriter
from sqlalchemy import text

from app.core.database import ENGINE

# Safety limits for export operations to prevent memory exhaustion
MAX_EXPORT_ROWS = 50000  # Maximum rows to export in a single operation
DB_QUERY_TIMEOUT = 120  # Database query timeout in seconds

def _lang_label(raw: str | None) -> str:
    """Convert language code to label."""
    l = (raw or "").lower()
    if l in {"ja", "jp"}:
        return "Japanese"
    return "English"

def _clean_links(raw_html: str | None, raw_text: str | None) -> tuple[str, list[tuple[str, str]]]:
    """Extract links and clean HTML from text."""
    src = raw_html or raw_text or ""
    cleaned, links = _extract_links(src)
    return _html_to_excel_text(cleaned), links

def get_paginated_all_chats(
    page: int = 1,
    page_size: int = 10,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    user_id: str | None = None,
    lang: str | None = None,
):
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 100))
    offset = (page - 1) * page_size

    base_cte = """
        WITH last_act AS (
            SELECT
                s.session_id,
                s.title,
                s.user_id AS owner_user_id,
                s.lang,
                COALESCE(
                    (
                        SELECT m.created_utc
                        FROM messages m
                        WHERE m.session_id = s.session_id
                        {date_filter_msg}
                        ORDER BY m.created_utc DESC
                        LIMIT 1
                    ),
                    s.started_utc
                ) AS last_activity
            FROM sessions s
            {where_sid}
        ),
        fb AS (
            SELECT
            f.session_id,
            SUM(CASE WHEN f.rating > 0 THEN 1 ELSE 0 END) AS positive_feedback,
            SUM(CASE WHEN f.rating < 0 THEN 1 ELSE 0 END) AS negative_feedback
            FROM feedback f
            WHERE EXISTS (
                SELECT 1 FROM sessions s
                WHERE s.session_id = f.session_id
                {where_sid_inner}
            )
            GROUP BY f.session_id
        ),
        fail_cte AS (
            SELECT
            m.session_id,
            COUNT(*) AS failed_message_count
            FROM messages m
            WHERE COALESCE(m.is_failed, 0) <> 0
            {date_filter_fail}
            AND EXISTS (
                SELECT 1 FROM sessions s
                WHERE s.session_id = m.session_id
                {where_sid_inner}
            )
            GROUP BY m.session_id
        )
    """

    where_sub = []
    where_outer = [
        "NULLIF(TRIM(la.title), '') IS NOT NULL",
        "la.title <> 'New chat'",
    ]

    params = {"limit": page_size, "offset": offset}

    if user_id:
        where_sub.append("s.user_id = :uid")
        params["uid"] = user_id

    lang_norm = (lang or "").strip().lower()
    if lang_norm in {"en", "ja", "jp"}:
        lang_value = "ja" if lang_norm in {"ja", "jp"} else "en"
        where_sub.append("LOWER(COALESCE(s.lang, '')) = :lang")
        params["lang"] = lang_value

    # Build date filters for messages
    date_filter_parts = []
    if from_dt:
        date_filter_parts.append("AND m.created_utc >= :from_dt")
        params["from_dt"] = from_dt
    if to_dt:
        date_filter_parts.append("AND m.created_utc < :to_dt")
        params["to_dt"] = to_dt

    date_filter_msg = " ".join(date_filter_parts)
    date_filter_fail = " ".join(date_filter_parts)

    # Still keep outer filter for last_activity in case no messages exist
    if from_dt:
        where_outer.append("la.last_activity >= :from_dt")
    if to_dt:
        where_outer.append("la.last_activity < :to_dt")

    where_sid = ""
    where_sid_inner = ""
    if where_sub:
        where_sid = "WHERE " + " AND ".join(where_sub)
        where_sid_inner = "AND " + " AND ".join(where_sub)

    outer_where = ""
    if where_outer:
        outer_where = "WHERE " + " AND ".join(where_outer)

    data_sql = text(f"""
        {base_cte.format(
            where_sid=where_sid,
            where_sid_inner=where_sid_inner,
            date_filter_msg=date_filter_msg,
            date_filter_fail=date_filter_fail
        )}
        SELECT
        la.session_id,
        la.title,
        la.lang,
        DATE(la.last_activity) AS session_date,
        COALESCE(fb.positive_feedback, 0) AS positive_feedback,
        COALESCE(fb.negative_feedback, 0) AS negative_feedback
        ,
        COALESCE(fc.failed_message_count, 0) AS failed_message_count
        , COUNT(*) OVER() AS total_count
        FROM last_act la
        LEFT JOIN fb ON fb.session_id = la.session_id
        LEFT JOIN fail_cte fc ON fc.session_id = la.session_id
        {outer_where}
        ORDER BY la.last_activity DESC
        LIMIT :limit OFFSET :offset
    """)

    with ENGINE.begin() as conn:
        result_rows = conn.execute(data_sql, params).mappings().all()

    total = result_rows[0]["total_count"] if result_rows else 0
    rows = []
    for r in result_rows:
        r_dict = dict(r)
        r_dict.pop("total_count", None)
        rows.append(r_dict)

    total_pages = math.ceil(total / page_size) if page_size else 1
    return {
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "total_sessions": total,
        "data": rows,
    }

async def export_all_sessions(
    *,
    user_id: str | None = None,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    lang: str | None = None,
) -> bytes:
    """
    Export chats (respecting filters) in the same layout as the sessions table.
    Columns: Chat Title, Date, Positive Ratings, Negative Ratings, Failed Conversations
    """
    lang_norm = (lang or "").strip().lower()
    params: Dict[str, Any] = {}

    date_filter_parts = []
    if from_dt:
        date_filter_parts.append("AND m.created_utc >= :from_dt")
        params["from_dt"] = from_dt
    if to_dt:
        date_filter_parts.append("AND m.created_utc < :to_dt")
        params["to_dt"] = to_dt
    date_filter_msg = " ".join(date_filter_parts)

    where_sub = []
    where_outer = ["NULLIF(TRIM(la.title), '') IS NOT NULL", "la.title <> 'New chat'"]

    if user_id:
        where_sub.append("s.user_id = :uid")
        params["uid"] = user_id

    if lang_norm in {"en", "ja", "jp"}:
        lang_value = "ja" if lang_norm in {"ja", "jp"} else "en"
        where_sub.append("LOWER(COALESCE(s.lang, '')) = :lang")
        params["lang"] = lang_value

    if from_dt:
        where_outer.append("la.last_activity >= :from_dt")
    if to_dt:
        where_outer.append("la.last_activity < :to_dt")

    where_sid = "WHERE " + " AND ".join(where_sub) if where_sub else ""
    where_outer_sql = "WHERE " + " AND ".join(where_outer) if where_outer else ""
    where_sid_inner = ("AND " + " AND ".join(where_sub)) if where_sub else ""

    base_cte = """
        WITH last_act AS (
            SELECT
                s.session_id,
                s.title,
                s.user_id AS owner_user_id,
                s.lang,
                COALESCE(
                    (
                        SELECT m.created_utc
                        FROM messages m
                        WHERE m.session_id = s.session_id
                        {date_filter_msg}
                        ORDER BY m.created_utc DESC
                        LIMIT 1
                    ),
                    s.started_utc
                ) AS last_activity
            FROM sessions s
            {where_sid}
        ),
        fb AS (
            SELECT
                f.session_id,
                SUM(CASE WHEN f.rating > 0 THEN 1 ELSE 0 END) AS positive_feedback,
                SUM(CASE WHEN f.rating < 0 THEN 1 ELSE 0 END) AS negative_feedback
            FROM feedback f
            WHERE EXISTS (
                SELECT 1 FROM sessions s
                WHERE s.session_id = f.session_id
                {where_sid_inner}
            )
            GROUP BY f.session_id
        ),
        fail_cte AS (
            SELECT
                m.session_id,
                COUNT(*) AS failed_message_count
            FROM messages m
            WHERE COALESCE(m.is_failed, 0) <> 0
            {date_filter_msg}
            AND EXISTS (
                SELECT 1 FROM sessions s
                WHERE s.session_id = m.session_id
                {where_sid_inner}
            )
            GROUP BY m.session_id
        )
    """

    data_sql = text(f"""
        {base_cte.format(
            where_sid=where_sid,
            where_sid_inner=where_sid_inner,
            date_filter_msg=date_filter_msg,
        )}
        SELECT
            la.title,
            DATE(la.last_activity) AS session_date,
            COALESCE(fb.positive_feedback, 0) AS positive_feedback,
            COALESCE(fb.negative_feedback, 0) AS negative_feedback,
            COALESCE(fc.failed_message_count, 0) AS failed_message_count
        FROM last_act la
        LEFT JOIN fb ON fb.session_id = la.session_id
        LEFT JOIN fail_cte fc ON fc.session_id = la.session_id
        {where_outer_sql}
        ORDER BY la.last_activity DESC
        LIMIT {MAX_EXPORT_ROWS}
    """)

    # Execute query asynchronously
    loop = asyncio.get_event_loop()

    def execute_query():
        with ENGINE.begin() as conn:
            return conn.execute(data_sql, params).mappings().all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        rows = await loop.run_in_executor(executor, execute_query)

    buf = io.BytesIO()
    # Use constant_memory mode for large datasets to reduce memory usage
    wb = xlsxwriter.Workbook(buf, {"in_memory": True, "constant_memory": True})
    ws = wb.add_worksheet("Chats")

    header_fmt = wb.add_format({"bold": True, "bg_color": "#F9E5E5", "border": 1, "align": "center", "valign": "vcenter"})
    text_fmt = wb.add_format({"border": 1, "valign": "top"})
    date_fmt = wb.add_format({"border": 1, "num_format": "dd/mm/yyyy", "valign": "top"})
    number_fmt = wb.add_format({"border": 1, "valign": "top"})

    headers = ["Chat Title", "Date", "Positive Ratings", "Negative Ratings", "Failed Conversations"]
    for col, header in enumerate(headers):
        ws.write(0, col, header, header_fmt)

    ws.set_column(0, 0, 60)
    ws.set_column(1, 1, 14)
    ws.set_column(2, 4, 18)

    row_idx = 1
    for row in rows:
        title = (row.get("title") or "").strip()
        if not title:
            continue
        ws.write(row_idx, 0, title, text_fmt)

        session_date = row.get("session_date")
        if isinstance(session_date, datetime):
            date_value = session_date.date()
        elif isinstance(session_date, date):
            date_value = session_date
        else:
            date_value = None

        if date_value:
            ws.write_datetime(row_idx, 1, datetime.combine(date_value, datetime.min.time()), date_fmt)
        else:
            ws.write(row_idx, 1, "", date_fmt)

        ws.write_number(row_idx, 2, int(row.get("positive_feedback") or 0), number_fmt)
        ws.write_number(row_idx, 3, int(row.get("negative_feedback") or 0), number_fmt)
        ws.write_number(row_idx, 4, int(row.get("failed_message_count") or 0), number_fmt)
        row_idx += 1

    wb.close()
    buf.seek(0)
    return buf.getvalue()


async def export_failed_sessions(
    *,
    user_id: str | None = None,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    lang: str | None = None,
) -> bytes:
    """
    Export every failed bot message (is_failed=1) with its immediate previous user prompt.
    OPTIMIZED: Two-query approach - fast failed message fetch + batch user message lookup.
    """
    params: Dict[str, Any] = {}

    # Build optional filters
    lang_norm = (lang or "").strip().lower()
    lang_filter = f"AND LOWER(COALESCE(s.lang, '')) = :lang" if lang_norm in {"ja", "jp", "en"} else ""
    user_filter = "AND s.user_id = :uid" if user_id else ""
    from_filter = "AND m.created_utc >= :from_dt" if from_dt else ""
    to_filter = "AND m.created_utc < :to_dt" if to_dt else ""

    if lang_norm in {"ja", "jp", "en"}:
        lang_value = "ja" if lang_norm in {"ja", "jp"} else "en"
        params["lang"] = lang_value
    if user_id:
        params["uid"] = user_id
    if from_dt:
        params["from_dt"] = from_dt
    if to_dt:
        params["to_dt"] = to_dt

    # STEP 1: Fast query to get failed messages (no correlated subqueries!)
    failed_sql = text(f"""
        SELECT
            m.session_id,
            m.id AS msg_id,
            m.message_text AS bot_message,
            m.message_html AS bot_html,
            m.created_utc,
            s.title,
            s.lang,
            s.user_id,
            pm.name AS user_name
        FROM messages m
        INNER JOIN sessions s ON s.session_id = m.session_id
        LEFT JOIN project_members pm ON pm.chat_user_id = s.user_id
        WHERE m.is_failed = 1
          AND m.role = 'bot'
          AND NULLIF(TRIM(s.title), '') IS NOT NULL
          AND s.title <> 'New chat'
          {lang_filter}
          {user_filter}
          {from_filter}
          {to_filter}
        ORDER BY m.created_utc DESC
        LIMIT {MAX_EXPORT_ROWS}
    """)

    # Execute query asynchronously
    loop = asyncio.get_event_loop()

    def execute_failed_query():
        with ENGINE.begin() as conn:
            return conn.execute(failed_sql, params).mappings().all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        failed_rows = await loop.run_in_executor(executor, execute_failed_query)

    if not failed_rows:
        # No failed messages, return empty workbook
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {"in_memory": True})
        ws = wb.add_worksheet("Failed Messages")
        ws.write(0, 0, "No failed messages found")
        wb.close()
        buf.seek(0)
        return buf.getvalue()

    # STEP 2: Batch fetch user messages for all sessions
    # Build a map of (session_id, msg_id) -> (created_utc) for lookup
    session_msg_map = {
        (row["session_id"], row["msg_id"]): row["created_utc"]
        for row in failed_rows
    }

    unique_sessions = list(set(row["session_id"] for row in failed_rows))

    # Fetch all user messages for these sessions in one query
    def execute_user_query():
        with ENGINE.begin() as conn:
            placeholders = ','.join([':sid' + str(i) for i in range(len(unique_sessions))])
            user_params = {f'sid{i}': sid for i, sid in enumerate(unique_sessions)}

            user_sql = text(f"""
                SELECT
                    session_id,
                    id,
                    created_utc,
                    message_text,
                    message_html
                FROM messages
                WHERE session_id IN ({placeholders})
                  AND role = 'user'
                ORDER BY session_id, created_utc DESC, id DESC
            """)
            return conn.execute(user_sql, user_params).mappings().all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        user_rows = await loop.run_in_executor(executor, execute_user_query)

    # Build lookup dict: {session_id: [user messages sorted by time desc]}
    user_msgs_by_session = {}
    for row in user_rows:
        sid = row["session_id"]
        if sid not in user_msgs_by_session:
            user_msgs_by_session[sid] = []
        user_msgs_by_session[sid].append(row)

    # STEP 3: Match each failed message with its previous user message
    rows = []
    for failed in failed_rows:
        session_id = failed["session_id"]
        msg_id = failed["msg_id"]
        bot_created = failed["created_utc"]

        # Find the most recent user message before this bot message
        user_message = None
        user_html = None

        if session_id in user_msgs_by_session:
            for umsg in user_msgs_by_session[session_id]:
                # Check if user message is before bot message
                if umsg["created_utc"] < bot_created or (
                    umsg["created_utc"] == bot_created and umsg["id"] < msg_id
                ):
                    user_message = umsg["message_text"]
                    user_html = umsg["message_html"]
                    break

        rows.append({
            "title": failed["title"],
            "lang": failed["lang"],
            "bot_message": failed["bot_message"],
            "bot_html": failed["bot_html"],
            "created_utc": failed["created_utc"],
            "user_name": failed["user_name"] or failed["user_id"],
            "user_message": user_message,
            "user_html": user_html,
        })

    buf = io.BytesIO()
    # Use constant_memory mode for large datasets to reduce memory usage
    wb = xlsxwriter.Workbook(buf, {"in_memory": True, "constant_memory": True})
    ws = wb.add_worksheet("Failed Messages")

    header_fmt = wb.add_format({"bold": True, "bg_color": "#F9E5E5", "border": 1, "align": "center", "valign": "vcenter"})
    bot_fmt = wb.add_format({"border": 1, "bg_color": "#EEF4FF", "valign": "top", "text_wrap": True})
    user_fmt = wb.add_format({"border": 1, "bg_color": "#FFFFFF", "valign": "top", "text_wrap": True})
    meta_fmt = wb.add_format({"border": 1, "valign": "top"})
    date_fmt = wb.add_format({"border": 1, "num_format": "yyyy-mm-dd hh:mm:ss", "valign": "top"})

    headers = ["Chat Title", "User", "DateTime (UTC)", "Language", "Message", "Remarks", "Status", "Links"]
    for idx, header in enumerate(headers):
        ws.write(0, idx, header, header_fmt)

    ws.set_column(0, 0, 45)
    ws.set_column(1, 1, 18)
    ws.set_column(2, 2, 22)
    ws.set_column(3, 3, 12)
    ws.set_column(4, 4, 80)
    ws.set_column(5, 5, 30)
    ws.set_column(6, 6, 12)
    ws.set_column(7, 7, 60)

    row_idx = 1
    for row in rows:
        title = (row.get("title") or "").strip()
        if not title:
            continue

        display_name = row.get("user_name") or ""
        created = row.get("created_utc")
        lang_val = _lang_label(row.get("lang"))
        bot_body, bot_links = _clean_links(row.get("bot_html"), row.get("bot_message"))
        user_body, user_links = _clean_links(row.get("user_html"), row.get("user_message"))

        # Always write user row first (even if empty), then bot row
        ws.write(row_idx, 0, title, user_fmt)
        ws.write(row_idx, 1, display_name or "user", user_fmt)
        if isinstance(created, datetime):
            ws.write_datetime(row_idx, 2, created, date_fmt)
        else:
            ws.write(row_idx, 2, created or "", meta_fmt)
        ws.write(row_idx, 3, lang_val, meta_fmt)
        ws.write(row_idx, 4, user_body, user_fmt)
        ws.write(row_idx, 5, "", meta_fmt)
        ws.write(row_idx, 6, "", meta_fmt)
        if user_links:
            url, label = user_links[0]
            ws.write_url(row_idx, 7, url, user_fmt, label or url)
        else:
            ws.write(row_idx, 7, "", user_fmt)
        row_idx += 1

        ws.write(row_idx, 0, title, bot_fmt)
        ws.write(row_idx, 1, "bot", bot_fmt)
        if isinstance(created, datetime):
            ws.write_datetime(row_idx, 2, created, date_fmt)
        else:
            ws.write(row_idx, 2, created or "", meta_fmt)
        ws.write(row_idx, 3, lang_val, meta_fmt)
        ws.write(row_idx, 4, bot_body, bot_fmt)
        ws.write(row_idx, 5, "", meta_fmt)
        ws.write(row_idx, 6, "Failed", meta_fmt)
        if bot_links:
            url, label = bot_links[0]
            ws.write_url(row_idx, 7, url, bot_fmt, label or url)
        else:
            ws.write(row_idx, 7, "", bot_fmt)
        row_idx += 1

    wb.close()
    buf.seek(0)
    return buf.getvalue()


async def export_failed_messages_all(
    *,
    user_id: str | None = None,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    lang: str | None = None,
) -> bytes:
    """
    Return an Excel export of all failed bot messages (is_failed != 0), with filters.
    Columns: Chat Title, Session ID, Message ID, DateTime (UTC), Lang, Message Text
    """
    where_clauses = ["COALESCE(m.is_failed, 0) <> 0", "m.role = 'bot'"]
    params: Dict[str, Any] = {}

    if user_id:
        where_clauses.append("s.user_id = :uid")
        params["uid"] = user_id

    lang_norm = (lang or "").strip().lower()
    if lang_norm in {"ja", "jp", "en"}:
        lang_value = "ja" if lang_norm in {"ja", "jp"} else "en"
        where_clauses.append("LOWER(COALESCE(s.lang, '')) = :lang")
        params["lang"] = lang_value

    if from_dt:
        where_clauses.append("m.created_utc >= :from_dt")
        params["from_dt"] = from_dt
    if to_dt:
        where_clauses.append("m.created_utc < :to_dt")
        params["to_dt"] = to_dt

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    # Optimized query using window function instead of correlated subquery
    sql = text(f"""
        WITH user_messages_ranked AS (
            SELECT
                m2.session_id,
                m2.message_id,
                m2.message_text,
                m2.created_utc,
                ROW_NUMBER() OVER (
                    PARTITION BY m2.session_id
                    ORDER BY m2.created_utc DESC
                ) AS rn
            FROM messages m2
            WHERE m2.role = 'user'
        )
        SELECT
            s.title,
            COALESCE(s.lang, '') AS lang,
            m.message_text,
            m.created_utc,
            COALESCE(
                (SELECT um.message_text
                 FROM user_messages_ranked um
                 WHERE um.session_id = m.session_id
                   AND um.created_utc <= m.created_utc
                   AND um.rn = 1),
                ''
            ) AS user_message
        FROM messages m
        JOIN sessions s ON s.session_id = m.session_id
        {where_sql}
        ORDER BY m.created_utc DESC
        LIMIT {MAX_EXPORT_ROWS}
    """)

    # Execute query asynchronously
    loop = asyncio.get_event_loop()

    def execute_query():
        with ENGINE.begin() as conn:
            return conn.execute(sql, params).mappings().all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        rows = await loop.run_in_executor(executor, execute_query)

    # Process rows in parallel batches for Excel generation
    def process_row_batch(batch, start_idx):
        results = []
        for idx, row in enumerate(batch):
            title = (row.get("title") or "").strip()
            lang_val = (row.get("lang") or "").strip()
            message_text = _html_to_excel_text(row.get("message_text") or "")
            user_message = _html_to_excel_text(row.get("user_message") or "")
            created = row.get("created_utc")

            results.append({
                'row_idx': start_idx + idx,
                'title': title,
                'lang_val': lang_val,
                'message_text': message_text,
                'user_message': user_message,
                'created': created
            })
        return results

    # Process in batches
    batch_size = max(100, len(rows) // 4) if rows else 100
    batches = [(rows[i:i + batch_size], i + 1) for i in range(0, len(rows), batch_size)]

    with ThreadPoolExecutor(max_workers=4) as executor:
        batch_futures = [loop.run_in_executor(executor, process_row_batch, batch, start_idx)
                        for batch, start_idx in batches]
        processed_batches = await asyncio.gather(*batch_futures)

    # Flatten results
    processed_rows = []
    for batch_result in processed_batches:
        processed_rows.extend(batch_result)

    # Sort by row_idx to maintain order
    processed_rows.sort(key=lambda x: x['row_idx'])

    buf = io.BytesIO()
    # Use constant_memory mode for large datasets to reduce memory usage
    wb = xlsxwriter.Workbook(buf, {"in_memory": True, "constant_memory": True})
    ws = wb.add_worksheet("Failed Messages")

    header_fmt = wb.add_format({"bold": True, "bg_color": "#F9E5E5", "border": 1, "align": "center", "valign": "vcenter"})
    text_fmt = wb.add_format({"border": 1, "valign": "top"})
    date_fmt = wb.add_format({"border": 1, "num_format": "yyyy-mm-dd hh:mm:ss", "valign": "top"})

    headers = ["Chat Title", "DateTime (UTC)", "Lang", "User Message", "Failed Answer"]
    for col, header in enumerate(headers):
        ws.write(0, col, header, header_fmt)

    ws.set_column(0, 0, 60)
    ws.set_column(1, 1, 22)
    ws.set_column(2, 2, 8)
    ws.set_column(3, 4, 80)

    for prow in processed_rows:
        row_idx = prow['row_idx']
        ws.write(row_idx, 0, prow['title'], text_fmt)

        if isinstance(prow['created'], datetime):
            ws.write_datetime(row_idx, 1, prow['created'], date_fmt)
        else:
            ws.write(row_idx, 1, "", text_fmt)

        ws.write(row_idx, 2, prow['lang_val'], text_fmt)
        ws.write(row_idx, 3, prow['user_message'], text_fmt)
        ws.write(row_idx, 4, prow['message_text'], text_fmt)

    wb.close()
    buf.seek(0)
    return buf.getvalue()



async def export_failed_messages_for_session(
    session_id: str,
    *,
    lang: str | None = None,
) -> tuple[bytes, str]:
    """
    Export failed bot messages for a single session with paired user prompt.
    Columns: Speaker, DateTime (UTC), Language, Message, Remarks, Status, Links
    """
    where_clauses = ["COALESCE(m.is_failed, 0) <> 0", "m.role = 'bot'", "m.session_id = :sid"]
    params: Dict[str, Any] = {"sid": session_id}

    lang_norm = (lang or "").strip().lower()
    if lang_norm in {"ja", "jp", "en"}:
        lang_value = "ja" if lang_norm in {"ja", "jp"} else "en"
        where_clauses.append("LOWER(COALESCE(s.lang, '')) = :lang")
        params["lang"] = lang_value

    where_sql = "WHERE " + " AND ".join(where_clauses)

    sql = text(f"""
        SELECT
            s.title,
            COALESCE(s.lang, '') AS lang,
            m.message_text AS bot_message,
            m.message_html AS bot_html,
            m.created_utc,
            (
                SELECT pm.name
                FROM project_members pm
                WHERE pm.chat_user_id = s.user_id
                LIMIT 1
            ) AS user_name,
            (
                SELECT m2.message_text
                FROM messages m2
                WHERE m2.session_id = m.session_id
                  AND m2.role = 'user'
                  AND m2.created_utc <= m.created_utc
                ORDER BY m2.created_utc DESC
                LIMIT 1
            ) AS user_message,
            (
                SELECT m2.message_html
                FROM messages m2
                WHERE m2.session_id = m.session_id
                  AND m2.role = 'user'
                  AND m2.created_utc <= m.created_utc
                ORDER BY m2.created_utc DESC
                LIMIT 1
            ) AS user_html
        FROM messages m
        JOIN sessions s ON s.session_id = m.session_id
        {where_sql}
        ORDER BY m.created_utc DESC, m.id DESC
        LIMIT {MAX_EXPORT_ROWS}
    """)

    # Execute query asynchronously to prevent blocking
    loop = asyncio.get_event_loop()

    def execute_query():
        with ENGINE.begin() as conn:
            return conn.execute(sql, params).mappings().all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        rows = await loop.run_in_executor(executor, execute_query)

    buf = io.BytesIO()
    # Use constant_memory mode for large datasets to reduce memory usage
    wb = xlsxwriter.Workbook(buf, {"in_memory": True, "constant_memory": True})
    ws = wb.add_worksheet("Failed Messages")

    header_fmt = wb.add_format({"bold": True, "bg_color": "#F9E5E5", "border": 1, "align": "center", "valign": "vcenter"})
    bot_fmt = wb.add_format({"border": 1, "bg_color": "#EEF4FF", "valign": "top", "text_wrap": True})
    user_fmt = wb.add_format({"border": 1, "bg_color": "#FFFFFF", "valign": "top", "text_wrap": True})
    meta_fmt = wb.add_format({"border": 1, "valign": "top"})
    date_fmt = wb.add_format({"border": 1, "num_format": "yyyy-mm-dd hh:mm:ss", "valign": "top"})

    headers = ["User", "DateTime (UTC)", "Language", "Message", "Remarks", "Status", "Links"]
    for idx, header in enumerate(headers):
        ws.write(0, idx, header, header_fmt)

    ws.set_column(0, 0, 18)
    ws.set_column(1, 1, 22)
    ws.set_column(2, 2, 12)
    ws.set_column(3, 3, 80)
    ws.set_column(4, 4, 30)
    ws.set_column(5, 5, 12)
    ws.set_column(6, 6, 60)

    def lang_label(raw: str | None) -> str:
        l = (raw or "").lower()
        if l in {"ja", "jp"}:
            return "Japanese"
        return "English"

    def _clean_links(raw_html: str | None, raw_text: str | None) -> tuple[str, list[tuple[str, str]]]:
        src = raw_html or raw_text or ""
        cleaned, links = _extract_links(src)
        return _html_to_excel_text(cleaned), links

    row_idx = 1
    for row in rows:
        bot_body, bot_links = _clean_links(row.get("bot_html"), row.get("bot_message"))
        user_body, user_links = _clean_links(row.get("user_html"), row.get("user_message"))
        lang_val = lang_label(row.get("lang"))
        created = row.get("created_utc")

        if user_body:
            ws.write(row_idx, 0, row.get("user_name") or "user", user_fmt)
            if isinstance(created, datetime):
                ws.write_datetime(row_idx, 1, created, date_fmt)
            else:
                ws.write(row_idx, 1, created or "", meta_fmt)
            ws.write(row_idx, 2, lang_val, meta_fmt)
            ws.write(row_idx, 3, user_body, user_fmt)
            ws.write(row_idx, 4, "", meta_fmt)
            ws.write(row_idx, 5, "", meta_fmt)
            if user_links:
                url, label = user_links[0]
                ws.write_url(row_idx, 6, url, user_fmt, label or url)
            else:
                ws.write(row_idx, 6, "", user_fmt)
            row_idx += 1
            if user_links and len(user_links) > 1:
                for url, label in user_links[1:]:
                    ws.write(row_idx, 0, "", user_fmt)
                    ws.write(row_idx, 1, "", meta_fmt)
                    ws.write(row_idx, 2, "", meta_fmt)
                    ws.write(row_idx, 3, "", user_fmt)
                    ws.write(row_idx, 4, "", meta_fmt)
                    ws.write(row_idx, 5, "", meta_fmt)
                    ws.write_url(row_idx, 6, url, user_fmt, label or url)
                    row_idx += 1

        ws.write(row_idx, 0, "bot", bot_fmt)
        if isinstance(created, datetime):
            ws.write_datetime(row_idx, 1, created, date_fmt)
        else:
            ws.write(row_idx, 1, created or "", meta_fmt)
        ws.write(row_idx, 2, lang_val, meta_fmt)
        ws.write(row_idx, 3, bot_body, bot_fmt)
        ws.write(row_idx, 4, "", meta_fmt)
        ws.write(row_idx, 5, "Failed", meta_fmt)
        if bot_links:
            url, label = bot_links[0]
            ws.write_url(row_idx, 6, url, bot_fmt, label or url)
        else:
            ws.write(row_idx, 6, "", bot_fmt)
        row_idx += 1
        if bot_links and len(bot_links) > 1:
            for url, label in bot_links[1:]:
                ws.write(row_idx, 0, "", bot_fmt)
                ws.write(row_idx, 1, "", meta_fmt)
                ws.write(row_idx, 2, "", meta_fmt)
                ws.write(row_idx, 3, "", bot_fmt)
                ws.write(row_idx, 4, "", meta_fmt)
                ws.write(row_idx, 5, "", meta_fmt)
                ws.write_url(row_idx, 6, url, bot_fmt, label or url)
                row_idx += 1

    wb.close()
    buf.seek(0)
    title = (rows[0].get("title") or "").strip() if rows else ""
    return buf.getvalue(), title


class _LinkToMarkdownParser(HTMLParser):
    """Translate anchor tags into Markdown links while leaving other markup intact."""

    def __init__(self):
        super().__init__()
        self._parts: list[str] = []
        self._anchor_stack: list[str | None] = []


    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            href = None
            for attr, val in attrs:
                if attr.lower() == "href":
                    href = val
                    break
            self._anchor_stack.append(href)


    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._anchor_stack:
            self._anchor_stack.pop()


    def handle_data(self, data):
        if not data:
            return
        href = self._anchor_stack[-1] if self._anchor_stack else None
        if href:
            self._parts.append(f"[{data}]({href})")
        else:
            self._parts.append(data)


    def get_text(self) -> str:
        return "".join(self._parts)


def _rewrite_links_to_markdown(html_text: str) -> str:
    parser = _LinkToMarkdownParser()
    try:
        parser.feed(html_text)
        parser.close()
        return parser.get_text()
    except Exception:
        return html_text


def _html_to_excel_text(value: str) -> str:
    if not value:
        return ""
    text = unescape(value)
    text = _rewrite_links_to_markdown(text)
    text = re.sub(r"(?is)<style[^>]*>.*?</style>", "", text)
    text = re.sub(r"(?is)<script[^>]*>.*?</script>", "", text)
    text = re.sub(r"(?is)<br\s*/?>", "\n", text)
    text = re.sub(r"(?is)<li[^>]*>", "\n• ", text)
    text = re.sub(r"(?is)<(p|div|h[1-6])[^>]*>", "", text)
    text = re.sub(r"(?is)</(p|div|h[1-6])>", "\n", text)
    text = re.sub(r"(?is)<ul[^>]*>|</ul>|<ol[^>]*>|</ol>", "", text)
    text = re.sub(r"(?is)<table[^>]*>", "", text)
    text = re.sub(r"(?is)</table>", "", text)
    text = re.sub(r"(?is)<thead[^>]*>|</thead>|<tbody[^>]*>|</tbody>", "", text)
    text = re.sub(r"(?is)<tr[^>]*>", "", text)
    text = re.sub(r"(?is)<th[^>]*>", "", text)
    text = re.sub(r"(?is)</th>", "\t", text)
    text = re.sub(r"(?is)<td[^>]*>", "", text)
    text = re.sub(r"(?is)</td>", "\t", text)
    text = re.sub(r"(?is)<hr\s*/?>", "\n" + "-" * 20 + "\n", text)
    text = re.sub(r"(?is)<[^>]+>", "", text)
    text = re.sub(r"\t+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip()
    return text


_PARA_SPLIT_RE = re.compile(r"\n{2,}")
_LINK_MD_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
_LINK_HTML_RE = re.compile(r'<a[^>]*href=["\'](https?://[^"\']+)["\'][^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)


def _split_for_rows(text: str, max_len: int = 1800) -> list[str]:
    """
    Break a long answer into chunks so each chunk maps to one Excel row.
    Prefer splitting on paragraph gaps; fall back to soft-wrapping by length.
    """
    if not text:
        return [""]

    segments = [seg.strip() for seg in _PARA_SPLIT_RE.split(text) if seg.strip()]
    if not segments:
        segments = [text.strip()]

    chunks: list[str] = []
    for seg in segments:
        remainder = seg
        while len(remainder) > max_len:
            split_idx = remainder.rfind("\n", 0, max_len)
            if split_idx <= 0:
                split_idx = remainder.rfind(" ", 0, max_len)
            if split_idx <= 0:
                split_idx = max_len
            chunks.append(remainder[:split_idx].strip())
            remainder = remainder[split_idx:].lstrip()
        if remainder:
            chunks.append(remainder)
    return chunks or [""]


def _extract_links(text: str) -> tuple[str, list[tuple[str, str]]]:
    """
    Replace markdown/html links with their labels while collecting link targets.
    """
    links: list[tuple[str, str]] = []

    def _md_repl(match: re.Match[str]) -> str:
        label = match.group(1).strip()
        url = match.group(2).strip()
        if url:
            links.append((url, label))
        return label

    def _html_repl(match: re.Match[str]) -> str:
        url = (match.group(1) or "").strip()
        label = (match.group(2) or "").strip()
        if url:
            links.append((url, label))
        return label

    text = _LINK_MD_RE.sub(_md_repl, text)
    text = _LINK_HTML_RE.sub(_html_repl, text)
    return text, links



async def export_all_messages(session_id: str, lang: str | None = None):
    """
    Export all messages for a session.
    Columns: Speaker, DateTime (UTC), Language, Message, Remarks, Status, Links
    """
    query = text(
        """
        SELECT
        m.role,
        m.MESSAGE_TEXT,
        m.message_html,
        f.comments,
        m.is_failed,
        m.created_utc,
        s.user_id AS session_user_id,
        (
            SELECT pm.name
            FROM project_members pm
            WHERE pm.chat_user_id = s.user_id
            LIMIT 1
        ) AS user_name,
        s.lang
        FROM messages m
        LEFT JOIN feedback f ON m.id = f.message_id
        JOIN sessions s ON s.session_id = m.session_id
        WHERE m.session_id = :session_id
        ORDER BY m.created_utc ASC, m.id ASC
        LIMIT :max_rows
        """
    )
    session_title = text("select title, user_id from sessions where session_id = :session_id")

    # Execute queries asynchronously to prevent blocking
    loop = asyncio.get_event_loop()

    def execute_queries():
        with ENGINE.begin() as conn:
            rows = conn.execute(query, {"session_id": session_id, "max_rows": MAX_EXPORT_ROWS}).mappings().all()
            title_row = conn.execute(session_title, {"session_id": session_id}).mappings().first()
            return rows, title_row

    with ThreadPoolExecutor(max_workers=1) as executor:
        rows, title_row = await loop.run_in_executor(executor, execute_queries)

    export_title = ""
    if title_row:
        export_title = (title_row.get("title") or "").strip()

    if not export_title:
        for msg_row in rows:
            raw_html = msg_row.get("message_html")
            raw_text = msg_row.get("MESSAGE_TEXT") or ""
            source_text = raw_html or raw_text
            cleaned_source, _ = _extract_links(source_text or "")
            snippet = _html_to_excel_text(cleaned_source).strip()
            if snippet:
                export_title = snippet.replace("\n", " ")
                if len(export_title) > 60:
                    export_title = export_title[:60].rstrip() + "..."
                break
    if not export_title:
        export_title = "conversation"

    buf = io.BytesIO()
    # Use constant_memory mode for large datasets to reduce memory usage
    wb = xlsxwriter.Workbook(buf, {"in_memory": True, "constant_memory": True})
    ws = wb.add_worksheet("Conversation")

    hdr = wb.add_format({"bold": True, "bg_color": "#F9E5E5", "border": 1, "align": "center", "valign": "vcenter"})
    bot_fmt = wb.add_format({"border": 1, "bg_color": "#EEF4FF", "valign": "top", "text_wrap": True})
    user_fmt = wb.add_format({"border": 1, "bg_color": "#FFFFFF", "valign": "top", "text_wrap": True})
    meta_fmt = wb.add_format({"border": 1, "valign": "top"})
    date_fmt = wb.add_format({"border": 1, "num_format": "yyyy-mm-dd hh:mm:ss", "valign": "top"})

    headers = ["User", "DateTime (UTC)", "Language", "Message", "Remarks", "Status", "Links"]
    for idx, header in enumerate(headers):
        ws.write(0, idx, header, hdr)

    ws.set_column(0, 0, 18)
    ws.set_column(1, 1, 22)
    ws.set_column(2, 2, 12)
    ws.set_column(3, 3, 80)
    ws.set_column(4, 4, 30)
    ws.set_column(5, 5, 12)
    ws.set_column(6, 6, 60)

    session_user_id = (title_row.get("user_id") if title_row else "") or "user"

    def lang_label(raw: str | None) -> str:
        l = (raw or "").lower()
        if l in {"ja", "jp"}:
            return "Japanese"
        return "English"

    row_idx = 1
    for row in rows:
        role = (row.get("role") or "").strip().lower()
        is_bot = role == "bot"
        raw_html = row.get("message_html")
        raw_text = row.get("MESSAGE_TEXT") or ""
        source_text = raw_html or raw_text
        cleaned_source, links = _extract_links(source_text or "")
        message_body = _html_to_excel_text(cleaned_source)
        status = "Failed" if int(row.get("is_failed") or 0) else "Success"
        fmt = bot_fmt if is_bot else user_fmt
        speaker = "bot" if is_bot else (row.get("user_name") or session_user_id)

        ws.write(row_idx, 0, speaker, fmt)
        created = row.get("created_utc")
        if isinstance(created, datetime):
            ws.write_datetime(row_idx, 1, created, date_fmt)
        else:
            ws.write(row_idx, 1, created or "", meta_fmt)
        ws.write(row_idx, 2, lang_label(row.get("lang")), meta_fmt)
        ws.write(row_idx, 3, message_body, fmt)
        ws.write(row_idx, 4, row.get("comments") or "", meta_fmt)
        ws.write(row_idx, 5, status if is_bot else "", meta_fmt)

        if links:
            url, label = links[0]
            ws.write_url(row_idx, 6, url, fmt, label or url)
        else:
            ws.write(row_idx, 6, "", fmt)
        row_idx += 1

        if links and len(links) > 1:
            for url, label in links[1:]:
                ws.write(row_idx, 0, "", fmt)
                ws.write(row_idx, 1, "", meta_fmt)
                ws.write(row_idx, 2, "", meta_fmt)
                ws.write(row_idx, 3, "", fmt)
                ws.write(row_idx, 4, "", meta_fmt)
                ws.write(row_idx, 5, "", meta_fmt)
                ws.write_url(row_idx, 6, url, fmt, label or url)
                row_idx += 1

    wb.close()
    buf.seek(0)
    return buf.getvalue(), export_title


def get_filtered_chats_(chat_id: str | None,
                        to_date: datetime,
                        from_date: datetime,
                        page: int = 1,
                        page_size: int = 10):
    page       = max(1, int(page))
    page_size  = max(1, min(int(page_size), 100))
    offset     = (page - 1) * page_size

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

    where_sid = "WHERE s.session_id = :sid" if chat_id else ""
    sub_sql   = sub_sql.format(where_sid=where_sid)

    fb_sql = """
        SELECT
        f.session_id,
        SUM(CASE WHEN f.rating > 0 THEN 1 ELSE 0 END) AS positive_feedback,
        SUM(CASE WHEN f.rating < 0 THEN 1 ELSE 0 END) AS negative_feedback
        FROM feedback f
        GROUP BY f.session_id
    """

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


def strip_html_tags(text: str) -> str:
    """Remove HTML tags from a string."""
    if not text:
        return text
    clean = re.compile('<.*?>')
    return re.sub(clean, '', text)


def list_all_messages_(session_id: str, page: int = 1, page_size: int = 10, status: str = "all"):
    """
    Returns messages of a conversation with ONLY feedback.comments (if present).
    status: all | success | failed
    """
    page = max(1, int(page or 1))
    page_size = max(1, min(200, int(page_size or 10)))
    offset = (page - 1) * page_size

    status = (status or "all").strip().lower()
    if status == "success":
        status_sql = "AND m.role='bot' AND COALESCE(m.is_failed,0)=0"
    elif status == "failed":
        status_sql = "AND m.role='bot' AND COALESCE(m.is_failed,0)<>0"
    else:
        status_sql = ""

    sql = text(f"""
        WITH fb AS (
            SELECT f.*
            FROM feedback f
            JOIN (
            SELECT message_id, MAX(created_utc) AS max_utc
            FROM feedback
            GROUP BY message_id
            ) x ON x.message_id = f.message_id AND x.max_utc = f.created_utc
        )
        SELECT
        m.id,
        m.session_id,
        m.role,
        m.message_text,
        m.message_html,
        COALESCE(m.is_failed,0) AS is_failed,
        m.intent,
        m.created_utc,
        fb.comments AS feedback_comments,
        fb.rating   AS feedback_rating
        FROM messages m
        LEFT JOIN fb ON fb.message_id = m.id
        WHERE m.session_id = :sid
        {status_sql}
        ORDER BY m.created_utc ASC, m.id ASC
        LIMIT :limit OFFSET :offset
    """)

    count_sql = text(f"""
        SELECT COUNT(*)
        FROM messages m
        WHERE m.session_id = :sid
        {status_sql}
    """)
    owner_sql = text(
        """
        SELECT
        COALESCE(pm.name, s.user_id) AS display_name
        FROM sessions s
        LEFT JOIN project_members pm ON pm.chat_user_id = s.user_id
        WHERE s.session_id = :sid
        LIMIT 1
        """
    )

    with ENGINE.begin() as cx:
        owner_row = cx.execute(owner_sql, {"sid": session_id}).mappings().first()
        session_user_name = owner_row["display_name"] if owner_row else None
        total = int(cx.execute(count_sql, {"sid": session_id}).scalar() or 0)
        rows  = cx.execute(sql, {"sid": session_id, "limit": page_size, "offset": offset}).mappings().all()

    def _to_datetime(value):
        if isinstance(value, datetime):
            return value
        if not value:
            return None
        if isinstance(value, str):
            for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
                try:
                    return datetime.strptime(value[:19], fmt)
                except ValueError:
                    continue
        return None

    groups: list[list[dict]] = []
    current_group: list[dict] = []
    prev_dt: datetime | None = None

    for r in rows:
        clean_text = r["message_text"] if r["message_text"] else None
        created_dt = _to_datetime(r["created_utc"])
        created_iso = created_dt.isoformat() if isinstance(created_dt, datetime) else r["created_utc"]

        feedback_rating = r.get("feedback_rating")
        if feedback_rating is not None:
            try:
                feedback_rating = int(feedback_rating)
            except Exception:
                feedback_rating = None

        message_payload = {
            "id": int(r["id"]),
            "session_id": r["session_id"],
            "role": r["role"],
            "user_name": session_user_name,
            "message_text": clean_text,
            "message_html": r.get("message_html"),
            "is_failed": int(r["is_failed"] or 0),
            "created_utc": created_iso,
            "comments": (r.get("feedback_comments") or "").strip() if r.get("feedback_comments") else None,
            "rating": feedback_rating,
        }

        if prev_dt and created_dt and (created_dt - prev_dt).total_seconds() >= 300:
            if current_group:
                groups.append(current_group)
            current_group = [message_payload]
        else:
            current_group.append(message_payload)

        prev_dt = created_dt or prev_dt

    if current_group:
        groups.append(current_group)

    return {
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if page_size else 1,
        "total": total,
        "user_name": session_user_name,
        "data": groups,
    }

__all__ = [
    "get_paginated_all_chats",
    "export_all_sessions",
    "export_failed_sessions",
    "export_failed_messages_all",
    "export_failed_messages_for_session",
    "export_all_messages",
    "get_filtered_chats_",
    "list_all_messages_",
    "strip_html_tags",
]
