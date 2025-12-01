from __future__ import annotations

from sqlalchemy import text
from app.core.database import ENGINE
from app.utils.lang import normalize_lang
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple, Literal

Granularity = Literal["weekly", "monthly", "yearly"]


def _utc_now() -> datetime:
    return datetime.utcnow()


def _weekly_window_in_month(year: int, month: int, week_start_day: int) -> Tuple[datetime, datetime]:
    first = date(year, month, 1)
    if month == 12:
        first_next = date(year + 1, 1, 1)
    else:
        first_next = date(year, month + 1, 1)
    last_day_of_month = (first_next - timedelta(days=1)).day
    start_day = max(1, min(last_day_of_month, week_start_day))
    start_date = date(year, month, start_day)
    end_date = min(start_date + timedelta(days=7), first_next)
    return (
        datetime.combine(start_date, datetime.min.time()),
        datetime.combine(end_date, datetime.min.time()),
    )


def window_for(
    view: Granularity = "weekly",
    year: Optional[int] = None,
    month: Optional[int] = None,
    week: Optional[int] = None,
) -> Tuple[datetime, datetime]:
    today = _utc_now().date()

    if view == "yearly":
        y = year or today.year
        start_d = date(y, 1, 1)
        end_d = date(y + 1, 1, 1)
    elif view == "monthly":
        y = year or today.year
        m = month or today.month
        start_d = date(y, m, 1)
        end_d = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    else:
        if year and month and week:
            return _weekly_window_in_month(int(year), int(month), int(week))
        if year and week:
            start_d = date.fromisocalendar(int(year), int(week), 1)
            end_d = start_d + timedelta(days=7)
        else:
            start_d = today - timedelta(days=today.weekday())
            end_d = start_d + timedelta(days=7)

    return (
        datetime.combine(start_d, datetime.min.time()),
        datetime.combine(end_d, datetime.min.time()),
    )


def series_labels(view: Granularity, year: Optional[int] = None, month: Optional[int] = None) -> List[str]:
    if view == "weekly":
        return [f"D{i}" for i in range(1, 8)]
    if view == "yearly":
        return ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    if view == "monthly" and year and month:
        import calendar

        days_in_month = calendar.monthrange(year, month)[1]
        num_weeks = (days_in_month + 6) // 7
        return [f"W{i}" for i in range(1, num_weeks + 1)]
    return [f"W{i}" for i in range(1, 5)]


def bucket_sql(
    view: Granularity,
    dt_expr: str,
    start_date: Optional[datetime] = None,
    year: Optional[int] = None,
    month: Optional[int] = None,
) -> str:
    if view == "weekly":
        if start_date:
            start_day = start_date.day
            return f"(DAY({dt_expr}) - {start_day} + 1)"
        return f"(((DAYOFWEEK({dt_expr}) + 5) % 7) + 1)"
    if view == "yearly":
        return f"MONTH({dt_expr})"
    if view == "monthly" and year and month:
        import calendar

        days_in_month = calendar.monthrange(year, month)[1]
        num_weeks = (days_in_month + 6) // 7
        return f"LEAST(FLOOR((DAY({dt_expr}) - 1)/7) + 1, {num_weeks})"
    return f"LEAST(FLOOR((DAY({dt_expr}) - 1)/7) + 1, 4)"


def compute_summary(
    view: Granularity,
    year: Optional[int],
    month: Optional[int],
    week: Optional[int],
    lang: Optional[str],
    active_window_seconds: int,
) -> Dict[str, Any]:
    start_utc, end_utc = window_for(view, year, month, week)
    s_str = start_utc.strftime("%Y-%m-%d %H:%M:%S")
    e_str = end_utc.strftime("%Y-%m-%d %H:%M:%S")

    labels = series_labels(view, year, month)
    dt_expr = "COALESCE(m.created_utc, m.ts)"
    bucket = bucket_sql(view, dt_expr, start_utc, year, month)

    lang_norm = normalize_lang(lang) if lang else None
    cond_lang = " AND s.lang = :lang" if lang_norm else ""
    bind_lang = {"lang": lang_norm} if lang_norm else {}

    aw = max(5, min(active_window_seconds, 3600))

    session_activity_filter = """(
        (s.title IS NOT NULL AND LENGTH(TRIM(s.title)) > 0)
        OR EXISTS (
            SELECT 1
            FROM messages um
            WHERE um.session_id = s.session_id
            AND um.role = 'user'
            LIMIT 1
        )
    )"""

    def expand_simple(rows: List[dict]) -> List[dict]:
        by = {int(r["b"]): int(r["c"]) for r in rows}
        return [{"label": lab, "value": by.get(i, 0)} for i, lab in enumerate(labels, start=1)]

    def expand_um(rows: List[dict]) -> List[dict]:
        by = {int(r["b"]): (int(r["ok"]), int(r["mis"])) for r in rows}
        out: List[dict] = []
        for i, lab in enumerate(labels, start=1):
            ok, mis = by.get(i, (0, 0))
            out.append({"label": lab, "understood": ok, "misunderstood": mis})
        return out

    with ENGINE.begin() as cx:
        total_users = cx.execute(
            text("SELECT COUNT(*) FROM project_members WHERE is_active=1")
        ).scalar() or 0

        active_users = cx.execute(
            text(
                """
                SELECT COUNT(DISTINCT m.user_id)
                FROM messages m
                WHERE m.role = 'user'
                AND m.created_utc >= (NOW() - INTERVAL :aw SECOND)
                """
            ),
            {"aw": aw},
        ).scalar() or 0

        chats_total = cx.execute(
            text(
                f"""
                SELECT COUNT(*) FROM sessions s
                WHERE s.started_utc >= :s AND s.started_utc < :e
                {cond_lang}
                AND {session_activity_filter}
                """
            ),
            {"s": s_str, "e": e_str, **bind_lang},
        ).scalar() or 0

        understood_pct = cx.execute(
            text(
                f"""
                SELECT AVG(CASE WHEN m.is_failed = 0 THEN 1 ELSE 0 END)*100
                FROM messages m
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE m.role = 'bot'
                AND {dt_expr} >= :s AND {dt_expr} < :e
                {cond_lang}
                AND COALESCE(m.answer_source, '') <> 'system_welcome'
                AND {session_activity_filter}
                """
            ),
            {"s": s_str, "e": e_str, **bind_lang},
        ).scalar() or 0
        understood_pct = round(float(understood_pct), 2)

        positive_ratings = cx.execute(
            text(
                f"""
                SELECT COUNT(*)
                FROM feedback f
                WHERE f.rating > 0
                AND f.created_utc >= :s AND f.created_utc < :e
                AND EXISTS (
                        SELECT 1
                        FROM sessions s
                        WHERE s.session_id = f.session_id
                        {cond_lang}
                        AND {session_activity_filter}
                )
                """
            ),
            {"s": s_str, "e": e_str, **bind_lang},
        ).scalar() or 0

        rows_chats = cx.execute(
            text(
                f"""
                SELECT {bucket} AS b, COUNT(*) AS c
                FROM messages m
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE {dt_expr} >= :s AND {dt_expr} < :e
                {cond_lang}
                AND {session_activity_filter}
                GROUP BY b
                """
            ),
            {"s": s_str, "e": e_str, **bind_lang},
        ).mappings().all()

        rows_new_users = cx.execute(
            text(
                f"""
                SELECT {bucket} AS b,
                COUNT(DISTINCT m.user_id) AS c
                FROM messages m
                JOIN project_members pm ON pm.chat_user_id = m.user_id
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE m.role = 'user'
                AND m.user_id IS NOT NULL
                AND {dt_expr} >= :s AND {dt_expr} < :e
                {cond_lang}
                AND {session_activity_filter}
                GROUP BY b
                """
            ),
            {"s": s_str, "e": e_str, **bind_lang},
        ).mappings().all()

        rows_um = cx.execute(
            text(
                f"""
                SELECT {bucket} AS b,
                SUM(CASE WHEN m.is_failed = 0 THEN 1 ELSE 0 END) AS ok,
                SUM(CASE WHEN m.is_failed <> 0 THEN 1 ELSE 0 END) AS mis
                FROM messages m
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE m.role='bot'
                AND {dt_expr} >= :s AND {dt_expr} < :e
                {cond_lang}
                AND COALESCE(m.answer_source, '') <> 'system_welcome'
                AND {session_activity_filter}
                GROUP BY b
                """
            ),
            {"s": s_str, "e": e_str, **bind_lang},
        ).mappings().all()

        rows_top = cx.execute(
            text(
                f"""
                SELECT
                COALESCE(NULLIF(m.intent,''), LEFT(TRIM(m.message_text), 80)) AS label,
                COUNT(*) AS c
                FROM messages m
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE m.role='user'
                AND {dt_expr} >= :s AND {dt_expr} < :e
                {cond_lang}
                GROUP BY label
                ORDER BY c DESC
                LIMIT 10
                """
            ),
            {"s": s_str, "e": e_str, **bind_lang},
        ).mappings().all()

        rows_top = [
            row
            for row in rows_top
            if (row["label"] or "").strip().lower() not in {"show categories", "show category"}
        ]

    return {
        "window": {
            "view": view,
            "year": year,
            "month": month,
            "week": week,
            "start_utc": start_utc,
            "end_utc": end_utc,
            "lang": lang_norm,
            "active_window_seconds": aw,
        },
        "tiles": {
            "total_users": int(total_users),
            "active_users": int(active_users),
            "chats": int(chats_total),
            "understood_pct": understood_pct,
            "positive_ratings": int(positive_ratings),
        },
        "series": {
            "chats": expand_simple(rows_chats),
            "new_users": expand_simple(rows_new_users),
            "understood_vs_mis": expand_um(rows_um),
            "top_queries": [{"label": r["label"], "value": int(r["c"])} for r in rows_top],
        },
        "top_queries_rows": [{"label": r["label"], "value": int(r["c"])} for r in rows_top],
    }


def top_queries_rows(
    view: Granularity,
    year: Optional[int],
    month: Optional[int],
    week: Optional[int],
    lang: Optional[str],
    limit: int,
) -> List[Dict[str, Any]]:
    start_dt, end_dt = window_for(view=view, year=year, month=month, week=week)
    cond_lang = " AND s.lang = :lang" if (lang and normalize_lang(lang)) else ""
    params = {
        "start": start_dt,
        "end": end_dt,
        "limit": limit,
    }
    if cond_lang:
        params["lang"] = normalize_lang(lang)

    sql = text(
        f"""
        SELECT
            m.message_text AS label,
            COUNT(*)       AS value
        FROM messages m
        LEFT JOIN sessions s ON s.session_id = m.session_id
        WHERE m.role = 'user'
        AND m.created_utc >= :start
        AND m.created_utc <  :end
        {cond_lang}
        GROUP BY m.message_text
        ORDER BY value DESC
        LIMIT :limit
    """
    )

    with ENGINE.begin() as cx:
        rows = cx.execute(sql, params).mappings().all()

    filtered = [
        row for row in rows if (row["label"] or "").strip().lower() not in {"show categories", "show category"}
    ]
    return [{"label": (row["label"] or "").strip(), "value": int(row["value"] or 0)} for row in filtered]


__all__ = [
    "Granularity",
    "compute_summary",
    "series_labels",
    "top_queries_rows",
    "window_for",
]
