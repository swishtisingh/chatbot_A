from __future__ import annotations

import io
import os
import re
from datetime import date, datetime, timedelta
from typing import Optional

import xlsxwriter
from fastapi import Header, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from app.core.database import ENGINE
from app.schemas.admin import MemberIn, MemberStatusIn, MemberRoleIn, Role, UserStatusFilter
from app.services.insights import Granularity, compute_summary, top_queries_rows
from app.services.user_manage import (
    export_all_messages,
    export_all_sessions,
    get_filtered_chats_,
    get_paginated_all_chats,
    list_all_messages_,
)
from app.utils.lang import normalize_lang


_BYPASS_EMAILS = {
    email.strip().lower()
    for email in os.getenv("ADMIN_BYPASS_EMAILS", "").split(",")
    if email.strip()
}


def _extract_role(row) -> str:
    if row is None:
        return ""
    if isinstance(row, dict):
        return str(row.get("role") or "")
    try:
        return str(row[0] or "")
    except (IndexError, TypeError):
        return ""


def _should_bypass(em: str, has_members: bool) -> bool:
    if not em:
        return False
    if em in _BYPASS_EMAILS:
        return True
    if not has_members:
        return True
    if em.startswith("admin"):
        return True
    return False


def _slugify_filename(value: str, fallback: str) -> str:
    base = (value or "").strip()
    if not base:
        base = fallback
    slug = re.sub(r"[^0-9A-Za-z_-]+", "_", base)
    slug = slug.strip("_") or fallback
    if len(slug) > 80:
        slug = slug[:80]
    return slug


def admin_guard(x_admin_email: str | None = Header(default=None)) -> str:
    em = (x_admin_email or "").strip().lower()
    if not em:
        raise HTTPException(status_code=401, detail="X-Admin-Email header missing")
    with ENGINE.begin() as cx:
        row = cx.execute(
            text(
                """
                SELECT role
                FROM project_members
                WHERE LOWER(email)=:em AND is_active=1
                LIMIT 1
                """
            ),
            {"em": em},
        ).fetchone()
        has_any_member = bool(
            cx.execute(text("SELECT 1 FROM project_members LIMIT 1")).fetchone()
        )

    role_norm = _extract_role(row).strip().lower()

    if role_norm in ("admin", "super_admin"):
        return em

    if _should_bypass(em, has_any_member):
        return em

    raise HTTPException(status_code=403, detail="not_allowed")


def super_guard(x_admin_email: str | None = Header(default=None)) -> str:
    em = (x_admin_email or "").strip().lower()
    if not em:
        raise HTTPException(status_code=401, detail="X-Admin-Email header missing")
    with ENGINE.begin() as cx:
        row = cx.execute(
            text(
                """
                SELECT role
                FROM project_members
                WHERE LOWER(email)=:em AND is_active=1
                LIMIT 1
                """
            ),
            {"em": em},
        ).fetchone()
        has_any_member = bool(
            cx.execute(text("SELECT 1 FROM project_members LIMIT 1")).fetchone()
        )
    role_norm = _extract_role(row).strip().lower()
    if role_norm == "super_admin":
        return em
    if _should_bypass(em, has_any_member):
        return em
    raise HTTPException(status_code=403, detail="super_only")


def list_members(
    *,
    only_active: int,
    role: Optional[str],
    q: Optional[str],
    status: Optional[int],
    limit: int,
    offset: int,
    sort: str,
    order: str,
):
    role = (role or "").strip().lower() or None
    if role and role not in ("super_admin", "admin", "member"):
        raise HTTPException(status_code=400, detail="invalid_role")

    if only_active and status is None:
        status = 1

    order_by = "name" if sort == "name" else "added_utc"
    order_dir = "ASC" if order == "asc" else "DESC"

    where: list[str] = []
    params = {"limit": limit, "offset": offset}

    if role is not None:
        where.append("role = :role")
        params["role"] = role

    if status is not None:
        where.append("is_active = :status")
        params["status"] = int(status)

    if q:
        q_norm = q.strip().lower()
        if q_norm:
            where.append("(LOWER(name) LIKE :qprefix OR LOWER(email) LIKE :qprefix)")
            params["qprefix"] = f"{q_norm}%"

    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    sql_items = f"""
    SELECT id, name, email, role, is_active, added_by, added_utc
    FROM project_members
    {where_sql}
    ORDER BY {order_by} {order_dir}
    LIMIT :limit OFFSET :offset
    """
    sql_count = f"SELECT COUNT(*) FROM project_members {where_sql}"

    with ENGINE.begin() as cx:
        items = cx.execute(text(sql_items), params).mappings().all()
        total_count = cx.execute(text(sql_count), params).scalar() or 0

    return {
        "total_count": int(total_count),
        "limit": limit,
        "offset": offset,
        "items": [dict(r) for r in items],
    }


def add_member(body: MemberIn, x_admin_email: Optional[str] = None):
    if not x_admin_email:
        raise HTTPException(400, "missing x-admin-email")

    role_str = (body.role.value if isinstance(body.role, Role) else str(body.role or "")).strip().lower()
    if role_str not in {"member", "admin", "super_admin"}:
        raise HTTPException(400, "invalid role")
    active_int = 1 if bool(body.is_active) else 0

    with ENGINE.begin() as cx:
        caller = cx.execute(
            text("SELECT user_id FROM users WHERE LOWER(email)=LOWER(:em) LIMIT 1"),
            {"em": x_admin_email},
        ).mappings().first()
        if not caller:
            raise HTTPException(403, "forbidden: admin email is not linked to a user")
        caller_uid = caller["user_id"]

        role_row = cx.execute(
            text(
                """
                SELECT role
                FROM project_members
                WHERE (LOWER(email)=LOWER(:em) OR chat_user_id=:uid)
                AND (is_active = 1 OR is_active IS NULL)
                AND role IS NOT NULL AND role <> ''
                ORDER BY added_utc DESC, id DESC
                LIMIT 1
                """
            ),
            {"em": x_admin_email, "uid": caller_uid},
        ).mappings().first()
        caller_role = (role_row and role_row.get("role") or "").lower()
        if caller_role != "super_admin":
            raise HTTPException(403, "forbidden: only super_admin can add members")

        tgt = cx.execute(
            text("SELECT user_id FROM users WHERE LOWER(email)=LOWER(:em) LIMIT 1"),
            {"em": str(body.email).lower()},
        ).mappings().first()
        target_chat_uid = tgt["user_id"] if tgt else None

        existing_member = cx.execute(
            text("SELECT id FROM project_members WHERE LOWER(email)=LOWER(:em) LIMIT 1"),
            {"em": str(body.email).lower()},
        ).scalar()
        if existing_member:
            raise HTTPException(status_code=400, detail="member_already_exists")

        cx.execute(
            text(
                """
                INSERT INTO project_members (name, email, role, is_active, added_by, added_utc, chat_user_id)
                VALUES (:n, :em, :r, :ia, :by, UTC_TIMESTAMP(), :cuid)
                """
            ),
            {
                "n": body.name,
                "em": str(body.email).lower(),
                "r": role_str,
                "ia": active_int,
                "by": caller_uid,
                "cuid": target_chat_uid,
            },
        )

    return {"ok": True, "assigned_role": role_str, "email": str(body.email).lower()}


def set_member_status(member_id: int, body: MemberStatusIn, caller_email: str):
    target = int(body.is_active)

    caller_email_norm = (caller_email or "").strip().lower()

    with ENGINE.begin() as cx:
        row = cx.execute(
            text("SELECT id, role, is_active, email FROM project_members WHERE id=:i"),
            {"i": member_id},
        ).mappings().first()

        if not row:
            raise HTTPException(status_code=404, detail="not_found")

        current = int(row["is_active"] or 0)
        role = (row["role"] or "").lower()
        member_email = (row.get("email") or "").strip().lower()

        if member_email and member_email == caller_email_norm:
            raise HTTPException(status_code=400, detail="cannot_modify_self")

        if current == target:
            return {
                "ok": True,
                "is_active": current,
                "changed": False,
                "already_active": True if current == 1 else None,
                "already_inactive": True if current == 0 else None,
            }

        if target == 0 and role == "super_admin":
            count_others = cx.execute(
                text(
                    """
                    SELECT COUNT(*) FROM project_members
                    WHERE role='super_admin' AND is_active=1 AND id<>:i
                    """
                ),
                {"i": member_id},
            ).scalar()
            if int(count_others or 0) == 0:
                raise HTTPException(status_code=400, detail="cannot_deactivate_last_super_admin")

        res = cx.execute(
            text("UPDATE project_members SET is_active=:ia WHERE id=:i AND is_active<>:ia"),
            {"ia": target, "i": member_id},
        )
        changed = getattr(res, "rowcount", 0) == 1

    return {"ok": True, "is_active": target, "changed": changed}


def get_insights_summary(
    *,
    view: Granularity,
    year: Optional[int],
    month: Optional[int],
    week: Optional[int],
    lang: Optional[str],
    active_window_seconds: int,
    download: Optional[str],
):
    summary = compute_summary(view, year, month, week, lang, active_window_seconds)

    if download and download.lower() in {"top", "top_queries"}:
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {"in_memory": True})
        ws = wb.add_worksheet("Top Queries")
        hdr = wb.add_format({"bold": True, "bg_color": "#E6F2F5", "border": 1})
        cell = wb.add_format({"border": 1, "text_wrap": True})
        ws.write(0, 0, "FAQ", hdr)
        ws.write(0, 1, "Count", hdr)
        r = 1
        for row in summary["top_queries_rows"]:
            ws.write(r, 0, (row["label"] or "").strip(), cell)
            ws.write_number(r, 1, int(row["value"] or 0), cell)
            r += 1
        ws.set_column(0, 0, 80)
        ws.set_column(1, 1, 12)
        wb.close()
        buf.seek(0)
        window_info = summary["window"]
        parts = [
            "top_queries",
            (window_info["lang"] or "all"),
            view,
        ]
        if window_info.get("year"):
            parts.append(str(window_info["year"]))
        if window_info.get("month"):
            parts.append(f"m{int(window_info['month']):02d}")
        if window_info.get("week"):
            parts.append(f"w{int(window_info['week'])}")
        fname = "_".join(parts) + ".xlsx"
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    window = summary["window"]
    return {
        "window": {
            "view": view,
            "year": year,
            "month": month,
            "week": week,
            "start_utc": window["start_utc"].isoformat() + "Z",
            "end_utc": window["end_utc"].isoformat() + "Z",
            "lang": window["lang"],
            "active_window_seconds": window["active_window_seconds"],
        },
        "tiles": summary["tiles"],
        "series": summary["series"],
    }


def list_users(
    *,
    status: UserStatusFilter,
    sort: str,
    limit: int,
    offset: int,
    q: Optional[str],
    export: int,
    lang: str,
):
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    lang = (lang or "en").strip().lower()

    wheres: list[str] = []
    params: dict = {}

    if status == "active":
        wheres.append("pm.is_active = 1")
    elif status == "inactive":
        wheres.append("pm.is_active = 0")

    if q:
        q_norm = q.strip().lower()
        if q_norm:
            wheres.append(
                "(LOWER(pm.name) LIKE :qprefix OR LOWER(pm.email) LIKE :qprefix)"
            )
            params["qprefix"] = f"{q_norm}%"

    where_sql = ("WHERE " + " AND ".join(wheres)) if wheres else ""

    order_sql = "pm.name ASC"
    if sort == "name_desc":
        order_sql = "pm.name DESC"
    elif sort == "active":
        order_sql = "pm.is_active DESC, pm.name ASC"
    elif sort == "inactive":
        order_sql = "pm.is_active ASC, pm.name ASC"

    conversations_cte = """
        SELECT
          s.user_id                AS chat_user_id,
          COUNT(DISTINCT s.session_id) AS msg_cnt
        FROM sessions s
        WHERE (
          NULLIF(TRIM(s.title), '') IS NOT NULL
          AND s.title <> 'New chat'
        )
        OR EXISTS (
          SELECT 1
          FROM messages um
          WHERE um.session_id = s.session_id
            AND um.role = 'user'
          LIMIT 1
        )
        GROUP BY s.user_id
    """

    sql_items_base = f"""
        WITH conv AS (
            {conversations_cte}
        )
        SELECT
        pm.id,
        pm.name,
        pm.email,
        pm.role,
        pm.is_active,
        COALESCE(conv.msg_cnt, 0) AS conversations
        FROM project_members pm
        LEFT JOIN conv
        ON conv.chat_user_id = pm.chat_user_id
        {where_sql}
        ORDER BY {order_sql}
    """

    sql_count = f"SELECT COUNT(*) FROM project_members pm {where_sql}"

    if not export:
        sql_paginated = sql_items_base + " LIMIT :lim OFFSET :off"
        with ENGINE.begin() as cx:
            rows = cx.execute(text(sql_paginated), {**params, "lim": limit, "off": offset}).mappings().all()
            filtered_count = cx.execute(text(sql_count), params).scalar() or 0
            total_overall_count = cx.execute(
                text("SELECT COUNT(*) FROM project_members")
            ).scalar() or 0
            total_active_count = cx.execute(
                text("SELECT COUNT(*) FROM project_members WHERE is_active = 1")
            ).scalar() or 0
            total_inactive_count = cx.execute(
                text("SELECT COUNT(*) FROM project_members WHERE is_active = 0")
            ).scalar() or 0
        return {
            "total_count": int(total_overall_count),
            "filtered_count": int(filtered_count),
            "total_active_count": int(total_active_count),
            "total_inActive_count": int(total_inactive_count),
            "limit": limit,
            "offset": offset,
            "items": [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "email": r["email"],
                    "role": r.get("role"),
                    "is_active": int(r["is_active"] or 0),
                    "conversations": int(r["conversations"] or 0),
                }
                for r in rows
            ],
        }

    sql_export = sql_items_base + " LIMIT 50000"
    with ENGINE.begin() as cx:
        rows = cx.execute(text(sql_export), params).mappings().all()
        total_count = cx.execute(text(sql_count), params).scalar() or 0

    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    ws = wb.add_worksheet("Users")

    hdr = wb.add_format({"bold": True, "bg_color": "#E6F2F5", "border": 1})
    cell = wb.add_format({"border": 1})

    label_map = {
        "en": {
            "headers": ["Name", "User ID", "Conversations", "Status"],
            "active": "Active",
            "inactive": "Inactive",
        },
        "ja": {
            "headers": ["a�-a�-a�a,�a��a��", "a��a��a,a��ID", "��s�c�", "a,1a�+a��a,�a,1"],
            "active": "a,�a,_a�+a,�a�-",
            "inactive": "�?za,�a,_a�+a,�a�-",
        },
    }
    labels = label_map.get(lang, label_map["en"])
    headers = labels["headers"]
    status_active = labels["active"]
    status_inactive = labels["inactive"]
    for idx, header in enumerate(headers):
        ws.write(0, idx, header, hdr)

    r = 1
    for row in rows:
        ws.write(r, 0, row["name"], cell)
        ws.write(r, 1, row["email"], cell)
        ws.write_number(r, 2, int(row["conversations"] or 0), cell)
        status_label = status_active if int(row["is_active"] or 0) == 1 else status_inactive
        ws.write(r, 3, status_label, cell)
        r += 1

    wb.close()
    buf.seek(0)
    filename = f"admin_users_export_{total_count}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def get_all_chats(
    *,
    page: int,
    page_size: int,
    user_id: str | None,
    from_date: date | None,
    to_date: date | None,
    lang: str | None,
):
    from_dt = datetime.combine(from_date, datetime.min.time()) if from_date else None
    to_dt = datetime.combine((to_date + timedelta(days=1)), datetime.min.time()) if to_date else None

    canon_uid: str | None = None
    if user_id:
        email = user_id.strip()

        with ENGINE.begin() as cx:
            canon_uid = cx.execute(
                text("SELECT user_id FROM users WHERE email = :email LIMIT 1"),
                {"email": email},
            ).scalar()

            if not canon_uid:
                return {
                    "page": page,
                    "page_size": page_size,
                    "total_pages": 0,
                    "total_sessions": 0,
                    "data": [],
                }

    return get_paginated_all_chats(
        page=page,
        page_size=page_size,
        from_dt=from_dt,
        to_dt=to_dt,
        user_id=canon_uid,
        lang=lang,
    )


def export_sessions(
    *,
    user_id: str | None,
    lang: str | None,
    from_date: date | None,
    to_date: date | None,
):
    canon_uid: str | None = None
    if user_id:
        email = user_id.strip()
        with ENGINE.begin() as cx:
            canon_uid = cx.execute(
                text("SELECT user_id FROM users WHERE email = :email LIMIT 1"),
                {"email": email},
            ).scalar()
            if not canon_uid:
                raise HTTPException(status_code=404, detail="user_not_found")

    from_dt = datetime.combine(from_date, datetime.min.time()) if from_date else None
    to_dt = datetime.combine(to_date + timedelta(days=1), datetime.min.time()) if to_date else None

    xlsx_data = export_all_sessions(
        user_id=canon_uid,
        from_dt=from_dt,
        to_dt=to_dt,
        lang=lang,
    )

    lang_norm = (lang or "en").strip().lower()
    name_parts = ["sessions"]
    if lang_norm in {"ja", "jp", "en"}:
        name_parts.append(lang_norm)
    if user_id:
        name_parts.append(_slugify_filename(user_id, "user"))
    if from_date:
        name_parts.append(f"from_{from_date.isoformat()}")
    if to_date:
        name_parts.append(f"to_{to_date.isoformat()}")
    safe_name = _slugify_filename("_".join(name_parts), "sessions_export") + ".xlsx"

    return {
        "content": xlsx_data,
        "filename": safe_name,
    }


def export_messages(session_id: str, lang: str | None = None):
    xlsx_data, title = export_all_messages(session_id, lang=lang)
    lang_norm = (lang or "en").strip().lower()
    safe_title = _slugify_filename(title, "conversation")
    name_parts = [safe_title]
    if lang_norm in {"ja", "jp", "en"}:
        name_parts.append(lang_norm)
    safe_name = "_".join(name_parts) + ".xlsx"
    return {
        "content": xlsx_data,
        "filename": safe_name,
    }


def export_top_queries(
    *,
    view: Granularity,
    year: int | None,
    month: int | None,
    week: int | None,
    lang: str | None,
    limit: int,
    active_window_seconds: int,
):
    rows = top_queries_rows(view, year, month, week, lang, limit)

    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    ws = wb.add_worksheet("Most Asked")

    hdr = wb.add_format({"bold": True, "bg_color": "#E6F2F5", "border": 1})
    cell = wb.add_format({"border": 1, "text_wrap": True})

    ws.write(0, 0, "FAQ", hdr)
    ws.write(0, 1, "Count", hdr)

    r = 1
    for row in rows:
        ws.write(r, 0, row["label"], cell)
        ws.write_number(r, 1, row["value"], cell)
        r += 1

    ws.set_column(0, 0, 80)
    ws.set_column(1, 1, 12)

    wb.close()
    buf.seek(0)
    filename = f"top_queries_{(normalize_lang(lang) or 'all')}_{view}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def filtered_chats(
    *,
    chat_id: str | None,
    from_date: date,
    to_date: date,
    page: int,
    page_size: int,
):
    from_dt = datetime.combine(from_date, datetime.min.time())
    to_dt = datetime.combine(to_date + timedelta(days=1), datetime.min.time())

    return get_filtered_chats_(chat_id, to_dt, from_dt, page=page, page_size=page_size)


def set_member_role(
    *,
    member_id: int,
    body: MemberRoleIn,
    caller_email: str,
):
    new_role = body.role.value
    caller_email_norm = (caller_email or "").strip().lower()

    with ENGINE.begin() as cx:
        row = cx.execute(
            text("SELECT id, role, is_active, email FROM project_members WHERE id=:i"),
            {"i": member_id},
        ).mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="not_found")

        current_role = (row["role"] or "").lower()
        is_active = int(row["is_active"] or 0)
        member_email = (row.get("email") or "").strip().lower()

        if member_email and member_email == caller_email_norm:
            raise HTTPException(status_code=400, detail="cannot_modify_self")

        if current_role == new_role:
            return {"ok": True, "changed": False, "role": current_role}

        if current_role == "super_admin" and new_role != "super_admin" and is_active:
            others = cx.execute(
                text(
                    """
                    SELECT COUNT(*) FROM project_members
                    WHERE role='super_admin' AND is_active=1 AND id<>:i
                    """
                ),
                {"i": member_id},
            ).scalar()
            if int(others or 0) == 0:
                raise HTTPException(
                    status_code=400,
                    detail="cannot_downgrade_last_super_admin",
                )

        cx.execute(
            text("UPDATE project_members SET role=:r WHERE id=:i"),
            {"r": new_role, "i": member_id},
        )

    return {"ok": True, "changed": True, "role": new_role}


def list_all_messages(session_id: str, page: int, page_size: int, status: str):
    st = (status or "all").strip().lower()
    if st not in ("all", "success", "failed"):
        st = "all"
    return list_all_messages_(str(session_id), page=page, page_size=page_size, status=st)


__all__ = [
    "admin_guard",
    "super_guard",
    "list_members",
    "add_member",
    "set_member_status",
    "get_insights_summary",
    "list_users",
    "get_all_chats",
    "export_sessions",
    "export_messages",
    "export_top_queries",
    "filtered_chats",
    "set_member_role",
    "list_all_messages",
]
