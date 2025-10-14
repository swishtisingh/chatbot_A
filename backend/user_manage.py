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

def get_paginated_all_chats(page: int = 1, page_size: int = 10):
    # page_size = rows per page
    offset = (page - 1) * page_size

    query = text("""
        SELECT
          s.session_id,
          s.title,
          DATE(s.updated_at) AS session_date,
          SUM(CASE WHEN f.rating > 0 THEN 1 ELSE 0 END) AS positive_feedback,
          SUM(CASE WHEN f.rating < 0 THEN 1 ELSE 0 END) AS negative_feedback
        FROM feedback f
        JOIN sessions s ON f.session_id = s.session_id
        GROUP BY s.session_id, s.title, session_date
        ORDER BY session_date DESC
        LIMIT :limit OFFSET :offset;
    """)

    count_query = text("SELECT COUNT(*) AS total FROM sessions;")

    with ENGINE.begin() as conn:
        data = conn.execute(query, {"limit": page_size, "offset": offset}).mappings().all()
        total_sessions = conn.execute(count_query).mappings().first()["total"]

        # 🔄 Example: update session activity timestamp (optional)
        # conn.execute(
        #     text("UPDATE sessions SET last_activity_at = UTC_TIMESTAMP(), updated_at = UTC_TIMESTAMP() WHERE session_id = :sid"),
        #     {"sid": "your_session_id_here"}
        # )

    total_pages = math.ceil(total_sessions / page_size)

    return {
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "total_sessions": total_sessions,
        "data": data
    }

def export_all_sessions():
    query = text("""
        SELECT
        s.session_id,
        s.title,
        DATE(s.started_utc) AS session_date,
        COALESCE(SUM(CASE WHEN f.rating > 0 THEN 1 ELSE 0 END), 0) AS positive_feedback,
        COALESCE(SUM(CASE WHEN f.rating < 0 THEN 1 ELSE 0 END), 0) AS negative_feedback
        FROM sessions s
        LEFT JOIN feedback f ON f.session_id = s.session_id
        GROUP BY s.session_id, s.title, session_date
        ORDER BY session_date DESC;
        """)
    with ENGINE.begin() as conn:
        rows = conn.execute(query).mappings().all()
    output = io.StringIO()
    writer = csv.writer(output)
    # Write header
    writer.writerow(["session_id", "title", "session_date", "positive_feedback", "negative_feedback"])
    # Write data rows
    for row in rows:
        writer.writerow([row["session_id"], row["title"], row["session_date"], row["positive_feedback"], row["negative_feedback"]])

    # Move to beginning of stream
    output.seek(0)
    csv_data = output.getvalue()
    return csv_data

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

def get_filtered_chats_(chat_id: str, to_date: datetime, from_date: datetime, page: int = 1, page_size: int = 10):
    offset = (page - 1) * page_size
    query = """
    SELECT
        s.session_id,
        s.title,
        DATE(s.updated_at) AS session_date,
        SUM(CASE WHEN f.rating > 0 THEN 1 ELSE 0 END) AS positive_feedback,
        SUM(CASE WHEN f.rating < 0 THEN 1 ELSE 0 END) AS negative_feedback
        FROM sessions s
        LEFT JOIN feedback f ON f.session_id = s.session_id
        WHERE DATE(s.updated_at) BETWEEN :from_date AND :to_date
        GROUP BY s.session_id, s.title, session_date
        ORDER BY session_date DESC;
    """

    count_query = text("SELECT COUNT(*) AS total FROM sessions;")

    with ENGINE.begin() as conn:
        data = conn.execute(query, {"from_date": from_date, "to_date": to_date}).mappings().all()
        total_sessions = conn.execute(count_query).mappings().first()["total"]

    total_pages = math.ceil(total_sessions / page_size)

    return {
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "total_sessions": total_sessions,
        "data": data
    }

def list_all_messages_(session_id: str, page: int = 1, page_size: int = 10):

    offset = (page - 1) * page_size
    query = text("""
    SELECT 
            m.message_text, 
            f.comments, 
            m.is_failed  
        FROM messages m 
        LEFT JOIN feedback f ON m.id = f.message_id
        WHERE m.session_id =:session_id limit :limit offset :offset;
    """)
    total_count = text("""SELECT 
           count(*) as total
        FROM messages m 
        LEFT JOIN feedback f ON m.id = f.message_id
        WHERE m.session_id =:session_id""")
    with ENGINE.begin() as conn:
        data = conn.execute(query, {"session_id": session_id, "limit": page_size, "offset": offset}).mappings().all()
        total_msgs = conn.execute(total_count, {"session_id": session_id}).mappings().first()["total"]
    
    total_pages = math.ceil(total_msgs / page_size) if total_msgs else 1

    return {
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "total_msgs": total_msgs,
        "data": data
    }

    

    