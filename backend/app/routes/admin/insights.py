from __future__ import annotations

import io, xlsxwriter
from typing import Optional
from fastapi.responses import StreamingResponse
from fastapi import APIRouter, Depends, Query

from app.services.admin_service import admin_guard
from app.services.insights import Granularity, compute_summary

router = APIRouter(tags=["admin"])


@router.get("/insights/summary")
def insights_summary(
    view: Granularity = "weekly",
    year: Optional[int] = None,
    month: Optional[int] = None,
    week: Optional[int] = None,
    lang: Optional[str] = Query(None, description="language filter: en | ja"),
    active_window_seconds: int = 120,
    download: Optional[str] = Query(None, description="top = export Top Queries as Excel"),
    _: str = Depends(admin_guard),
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


__all__ = ["router"]
