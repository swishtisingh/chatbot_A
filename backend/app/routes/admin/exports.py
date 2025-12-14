from __future__ import annotations

import io, xlsxwriter
import asyncio
from typing import Optional
from datetime import date, datetime, timedelta
from fastapi.responses import StreamingResponse
from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.utils.lang import normalize_lang
from app.services.admin_service import admin_guard, resolve_user_id
from app.utils.admin_utils import slugify_filename
from app.services.user_manage import (
    export_all_messages,
    export_all_sessions,
    export_failed_sessions,
    export_failed_messages_all,
    export_failed_messages_for_session,
)
from app.services.insights import Granularity, top_queries_rows

router = APIRouter(tags=["admin"])

# Timeout configuration for export operations (in seconds)
EXPORT_TIMEOUT = 150  # 5 minutes - adjust based on your production data size


@router.get("/admin/export_sessions")
async def export_sessions_to_xlsx(
    user_id: str | None = Query(None, description="User email ID"),
    lang: str | None = Query(None, description="en | ja | all"),
    from_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    to_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    _: str = Depends(admin_guard),
):
    canon_uid: str | None = None
    if user_id:
        canon_uid = resolve_user_id(user_id)
        if not canon_uid:
            raise HTTPException(status_code=404, detail="user_not_found")

    from_dt = datetime.combine(from_date, datetime.min.time()) if from_date else None
    to_dt = datetime.combine(to_date + timedelta(days=1), datetime.min.time()) if to_date else None

    try:
        xlsx_data = await asyncio.wait_for(
            export_all_sessions(
                user_id=canon_uid,
                from_dt=from_dt,
                to_dt=to_dt,
                lang=lang,
            ),
            timeout=EXPORT_TIMEOUT
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail=f"Export operation timed out after {EXPORT_TIMEOUT} seconds. Please apply more specific filters or contact support."
        )

    lang_norm = (lang or "").strip().lower()
    lang_filter = lang_norm in {"ja", "jp", "en"}
    has_filter = any([
        user_id,
        lang_filter and lang_norm not in {"", "all"},
        from_date,
        to_date,
    ])
    if not has_filter:
        safe_name = "all_chats.xlsx"
    else:
        name_parts = ["all_chats"]
        if lang_filter:
            name_parts.append(lang_norm)
        if user_id:
            name_parts.append(slugify_filename(user_id, "user"))
        if from_date:
            name_parts.append(f"from_{from_date.isoformat()}")
        if to_date:
            name_parts.append(f"to_{to_date.isoformat()}")
        safe_name = slugify_filename("_".join(name_parts), "all_chats") + ".xlsx"

    buf = io.BytesIO(xlsx_data)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.get("/admin/export_messages")
async def export_messages_to_xlsx(session_id: str, lang: str | None = Query(None, description="en | ja"), _: str = Depends(admin_guard)):
    try:
        xlsx_data, title = await asyncio.wait_for(
            export_all_messages(session_id, lang=lang),
            timeout=EXPORT_TIMEOUT
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail=f"Export operation timed out after {EXPORT_TIMEOUT} seconds. This conversation may have too many messages."
        )
    lang_norm = (lang or "").strip().lower()
    trimmed_title = (title or "").strip()[:20]
    if trimmed_title:
        safe_title = slugify_filename(trimmed_title, "all_conversation")
        name_parts = ["all_conversation", safe_title]
        if lang_norm in {"ja", "jp", "en"}:
            name_parts.append(lang_norm)
        safe_name = "_".join(name_parts) + ".xlsx"
    else:
        safe_name = "all_conversation.xlsx"
    buf = io.BytesIO(xlsx_data)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.get("/admin/export_failed_sessions")
async def export_failed_sessions_to_xlsx(
    user_id: str | None = Query(None, description="User email ID"),
    lang: str | None = Query(None, description="en | ja | all"),
    from_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    to_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    _: str = Depends(admin_guard),
):
    canon_uid: str | None = None
    if user_id:
        canon_uid = resolve_user_id(user_id)
        if not canon_uid:
            raise HTTPException(status_code=404, detail="user_not_found")

    from_dt = datetime.combine(from_date, datetime.min.time()) if from_date else None
    to_dt = datetime.combine(to_date + timedelta(days=1), datetime.min.time()) if to_date else None

    try:
        xlsx_data = await asyncio.wait_for(
            export_failed_sessions(
                user_id=canon_uid,
                from_dt=from_dt,
                to_dt=to_dt,
                lang=lang,
            ),
            timeout=EXPORT_TIMEOUT
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail=f"Export operation timed out after {EXPORT_TIMEOUT} seconds. Please apply more specific filters."
        )

    lang_norm = (lang or "").strip().lower()
    lang_filter = lang_norm in {"ja", "jp", "en"}
    has_filter = any([
        user_id,
        lang_filter and lang_norm not in {"", "all"},
        from_date,
        to_date,
    ])
    if not has_filter:
        safe_name = "all_failed_chats_with_conversation.xlsx"
    else:
        name_parts = ["all_failed_chats_with_conversation"]
        if lang_filter:
            name_parts.append(lang_norm)
        if user_id:
            name_parts.append(slugify_filename(user_id, "user"))
        if from_date:
            name_parts.append(f"from_{from_date.isoformat()}")
        if to_date:
            name_parts.append(f"to_{to_date.isoformat()}")
        safe_name = slugify_filename("_".join(name_parts), "all_failed_chats_with_conversation") + ".xlsx"

    return Response(
        content=xlsx_data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.get("/admin/export_failed_messages")
async def export_failed_messages_to_xlsx(
    user_id: str | None = Query(None, description="User email ID"),
    lang: str | None = Query(None, description="en | ja | all"),
    from_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    to_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    _: str = Depends(admin_guard),
):
    canon_uid: str | None = None
    if user_id:
        canon_uid = resolve_user_id(user_id)
        if not canon_uid:
            raise HTTPException(status_code=404, detail="user_not_found")

    from_dt = datetime.combine(from_date, datetime.min.time()) if from_date else None
    to_dt = datetime.combine(to_date + timedelta(days=1), datetime.min.time()) if to_date else None

    try:
        xlsx_data = await asyncio.wait_for(
            export_failed_sessions(
                user_id=canon_uid,
                from_dt=from_dt,
                to_dt=to_dt,
                lang=lang,
            ),
            timeout=EXPORT_TIMEOUT
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail=f"Export operation timed out after {EXPORT_TIMEOUT} seconds. Please apply more specific filters."
        )

    lang_norm = (lang or "").strip().lower()
    lang_filter = lang_norm in {"ja", "jp", "en"}
    has_filter = any([
        user_id,
        lang_filter and lang_norm not in {"", "all"},
        from_date,
        to_date,
    ])
    if not has_filter:
        safe_name = "all_failed_chats_with_conversation.xlsx"
    else:
        name_parts = ["all_failed_chats_with_conversation"]
        if lang_filter:
            name_parts.append(lang_norm)
        if user_id:
            name_parts.append(slugify_filename(user_id, "user"))
        if from_date:
            name_parts.append(f"from_{from_date.isoformat()}")
        if to_date:
            name_parts.append(f"to_{to_date.isoformat()}")
        safe_name = slugify_filename("_".join(name_parts), "all_failed_chats_with_conversation") + ".xlsx"

    buf = io.BytesIO(xlsx_data)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename=\"{safe_name}\"'},
    )


@router.get("/admin/export_failed_messages_by_session")
async def export_failed_messages_by_session(
    session_id: str,
    lang: str | None = Query(None, description="en | ja | all"),
    _: str = Depends(admin_guard),
):
    try:
        xlsx_data, title = await asyncio.wait_for(
            export_failed_messages_for_session(session_id=session_id, lang=lang),
            timeout=EXPORT_TIMEOUT
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail=f"Export operation timed out after {EXPORT_TIMEOUT} seconds. This session may have too many failed messages."
        )

    lang_norm = (lang or "").strip().lower()
    trimmed_title = (title or "").strip()[:20]
    if trimmed_title:
        safe_title = slugify_filename(trimmed_title, "failed_conversation")
        name_parts = ["failed_conversation", safe_title]
        if lang_norm in {"ja", "jp", "en"}:
            name_parts.append(lang_norm)
        safe_name = "_".join(name_parts) + ".xlsx"
    else:
        safe_name = "failed_conversation.xlsx"

    return Response(
        content=xlsx_data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.get("/admin/export_top_queries")
def export_top_queries_excel(
    view: Granularity = "weekly",
    year: int | None = None,
    month: int | None = None,
    week: int | None = None,
    lang: str | None = Query(None, description="en | ja"),
    limit: int = Query(50, ge=1, le=500),
    active_window_seconds: int = Query(120, ge=5, le=3600),
    _: str = Depends(admin_guard),
):
    rows = top_queries_rows(view, year, month, week, lang, limit)

    buf = io.BytesIO()
    # Use constant_memory mode for large datasets to reduce memory usage
    wb = xlsxwriter.Workbook(buf, {"in_memory": True, "constant_memory": True})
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


__all__ = ["router"]
