from __future__ import annotations

import io, xlsxwriter
import asyncio
import re
from typing import Optional, List, Dict, Any
from datetime import date, datetime, timedelta
from fastapi.responses import StreamingResponse
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from bs4 import BeautifulSoup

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
from app.services.azure_qna import list_qnas, _decode_answer_from_base64, _metadata_to_dict
from app.core.settings import AZURE_QNA_PROJECT_EN, AZURE_QNA_PROJECT_JP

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


def _remove_answer_prefix(html_content: str) -> str:
    """
    Remove the hardcoded prefix "Q) {{input.text}}" from answer content.
    
    Handles various formats:
    - Plain text: "Q) {{input.text}} ..."
    - HTML wrapped: "<b>Q) {{input.text}}</b> <p></p>..."
    - With spaces: "Q) {{input.text}} ..."
    
    Args:
        html_content: HTML content that may contain the prefix
        
    Returns:
        HTML content with prefix removed
    """
    if not html_content:
        return html_content
    
    # Pattern to match the prefix in various formats
    # Matches: "Q) {{input.text}}" with optional HTML tags and whitespace
    patterns = [
        r'<b>Q\)\s*\{\{input\.text\}\}</b>\s*<p></p>\s*',  # HTML format: <b>Q) {{input.text}}</b> <p></p>
        r'<b>Q\)\s*\{\{input\.text\}\}</b>\s*',  # HTML format: <b>Q) {{input.text}}</b>
        r'Q\)\s*\{\{input\.text\}\}\s*',  # Plain text format
    ]
    
    cleaned = html_content
    for pattern in patterns:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE)
    
    # Also handle case where it's at the very start with leading whitespace
    cleaned = re.sub(r'^\s*Q\)\s*\{\{input\.text\}\}\s*', '', cleaned, flags=re.IGNORECASE)
    
    return cleaned.strip()


def _extract_links_and_text(html_content: str) -> Dict[str, Any]:
    """
    Extract text with formatting and links from HTML content.

    Returns:
        Dict with:
        - answer_text: Text with bold/italic markers
        - links: List of dicts with 'text' and 'url'
        - rich_segments: List for Excel rich text formatting
    """
    if not html_content or not html_content.strip():
        return {"answer_text": "", "links": [], "rich_segments": []}

    soup = BeautifulSoup(html_content, 'html.parser')

    # Extract links
    links = []
    for a_tag in soup.find_all('a'):
        link_text = a_tag.get_text(strip=True)
        link_url = a_tag.get('href', '')
        if link_text or link_url:
            links.append({"text": link_text, "url": link_url})

    # Build rich text segments for Excel formatting
    rich_segments = []
    answer_parts = []

    def process_element(element, bold=False, italic=False):
        """Recursively process elements to extract formatted text."""
        if isinstance(element, str):
            text = element.strip()
            if text:
                answer_parts.append(text)
                rich_segments.append({
                    'text': text,
                    'bold': bold,
                    'italic': italic
                })
        else:
            # Check if current element adds formatting
            is_bold = bold or element.name in ['b', 'strong']
            is_italic = italic or element.name in ['i', 'em']

            if element.name == 'a':
                # For links, just get the text
                link_text = element.get_text(strip=True)
                if link_text:
                    answer_parts.append(link_text)
                    rich_segments.append({
                        'text': link_text,
                        'bold': is_bold,
                        'italic': is_italic
                    })
            elif element.name in ['br']:
                answer_parts.append('\n')
                rich_segments.append({
                    'text': '\n',
                    'bold': False,
                    'italic': False
                })
            elif element.name in ['p', 'div']:
                # Process children, add newline after
                for child in element.children:
                    process_element(child, is_bold, is_italic)
                if answer_parts and answer_parts[-1] != '\n':
                    answer_parts.append('\n')
                    rich_segments.append({
                        'text': '\n',
                        'bold': False,
                        'italic': False
                    })
            else:
                # Process children
                for child in element.children:
                    process_element(child, is_bold, is_italic)

    # Process the entire document
    for element in soup.children:
        process_element(element)

    # Clean up the answer text
    answer_text = ' '.join(answer_parts).strip()
    # Remove multiple spaces
    answer_text = re.sub(r'\s+', ' ', answer_text)
    # Clean up newlines
    answer_text = re.sub(r'\n\s*\n+', '\n', answer_text)

    return {
        "answer_text": answer_text,
        "links": links,
        "rich_segments": rich_segments
    }


@router.get("/admin/export_qna")
async def export_qna_to_xlsx(
    lang: str = Query("en", description="en | ja"),
    _: str = Depends(admin_guard),
):
    """
    Export all QnA pairs from Azure Custom QnA to Excel.

    Excel format:
    - Question
    - Answer_Text (cleaned HTML with bold/italic formatting preserved)
    - Link_Text_1, Link_URL_1, Link_Text_2, Link_URL_2, ... (dynamic columns based on links)
    """
    # Determine project name based on language
    lang_norm = normalize_lang(lang) or "en"
    project_name = AZURE_QNA_PROJECT_JP if lang_norm == "ja" else AZURE_QNA_PROJECT_EN

    if not project_name:
        raise HTTPException(status_code=400, detail="Azure QnA project not configured")

    try:
        print(f"\n[QnA Export] 📊 Starting export for language: {lang_norm}")
        print(f"[QnA Export] Project: {project_name}")

        # Fetch ALL QnAs using pagination to ensure complete dataset
        all_qnas = []
        skip = 0
        batch_size = 1000  # Azure QnA API supports up to 1000 per request
        max_iterations = 100  # Safety limit to prevent infinite loops (100 * 1000 = 100K QnAs max)
        
        loop = asyncio.get_event_loop()

        batch_num = 1
        while batch_num <= max_iterations:
            print(f"[QnA Export] Fetching batch {batch_num} (skip={skip}, batch_size={batch_size})...")

            # Run blocking list_qnas in thread pool
            result = await loop.run_in_executor(
                None,
                list_qnas,
                project_name,
                None,  # source
                batch_size,
                skip
            )

            if "error" in result:
                print(f"[QnA Export] ❌ Error fetching QnAs: {result['error']}")
                raise HTTPException(status_code=500, detail=f"Failed to fetch QnAs: {result['error']}")

            qnas = result.get("value", [])
            if not qnas:
                print(f"[QnA Export] No more QnAs to fetch (empty batch)")
                break

            all_qnas.extend(qnas)
            print(f"[QnA Export] ✓ Batch {batch_num} fetched: {len(qnas)} QnAs (Total accumulated: {len(all_qnas)})")
            
            # Check if there are more results
            # Azure QnA API may not always return nextLink, so we check:
            # 1. If nextLink exists, continue
            # 2. If returned count equals batch_size, there might be more data (continue)
            # 3. If returned count < batch_size, we've reached the end
            next_link = result.get("nextLink")
            returned_count = len(qnas)
            
            if next_link:
                print(f"[QnA Export] nextLink found - more data available")
            elif returned_count < batch_size:
                print(f"[QnA Export] Partial batch ({returned_count} < {batch_size}) - all data fetched")
                break
            else:
                # Full batch returned but no nextLink - might be more data, continue fetching
                print(f"[QnA Export] Full batch returned but no nextLink - checking for more data...")
            
            # Increment skip for next batch
            skip += len(qnas)  # Use actual count instead of batch_size to handle partial batches
            batch_num += 1

        if batch_num > max_iterations:
            print(f"[QnA Export] ⚠️ Warning: Reached max iterations limit ({max_iterations}). May not have fetched all data.")
            raise HTTPException(status_code=500, detail=f"Export stopped: Too many QnAs (exceeded {max_iterations} batches). Please contact support.")

        print(f"[QnA Export] ✅ Complete dataset fetched: {len(all_qnas)} total QnA pairs")

        # Determine maximum number of links across all QnAs
        max_links = 0
        processed_qnas = []

        for qna in all_qnas:
            questions = qna.get("questions", [])
            answer = qna.get("answer", "")
            qna_id = qna.get("id", "")
            metadata = qna.get("metadata", {})

            # CRITICAL: Decode base64 answer if needed (answers are stored base64-encoded)
            # This is why export was showing blanks - we need to decode first!
            answer = _decode_answer_from_base64(answer, metadata, source=project_name)

            # Remove the "Q) {{input.text}}" prefix from answer before processing
            answer = _remove_answer_prefix(answer)

            # Extract links and formatted text
            extracted = _extract_links_and_text(answer)
            # Fallback: if parsing stripped everything but raw answer has content, use plain text
            if (not extracted.get("answer_text")) and answer and answer.strip():
                fallback_text = BeautifulSoup(answer, "html.parser").get_text(separator=" ", strip=True)
                if fallback_text:
                    extracted["answer_text"] = fallback_text

            max_links = max(max_links, len(extracted["links"]))

            # Store each question as a separate row (without QnA_ID)
            for question in questions:
                processed_qnas.append({
                    "question": question,
                    "answer_text": extracted["answer_text"],
                    "links": extracted["links"],
                    "rich_segments": extracted["rich_segments"]
                })

        # Create Excel file
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {"in_memory": True})
        ws = wb.add_worksheet("QnA Export")

        # Define formats
        header_format = wb.add_format({
            'bold': True,
            'bg_color': '#E6F2F5',
            'border': 1,
            'align': 'center',
            'valign': 'vcenter'
        })
        cell_format = wb.add_format({
            'border': 1,
            'text_wrap': True,
            'valign': 'top'
        })
        bold_format = wb.add_format({'bold': True})
        italic_format = wb.add_format({'italic': True})
        bold_italic_format = wb.add_format({'bold': True, 'italic': True})

        # Write headers (without QnA_ID)
        headers = ["Question", "Answer_Text"]
        for i in range(max_links):
            headers.append(f"Link_Text_{i+1}")
            headers.append(f"Link_URL_{i+1}")

        for col, header in enumerate(headers):
            ws.write(0, col, header, header_format)

        # Write data
        row = 1
        for qna_data in processed_qnas:
            # Question
            ws.write(row, 0, qna_data["question"], cell_format)

            # Answer with rich text formatting
            if qna_data["rich_segments"]:
                # Build rich string for Excel
                rich_string_parts = []
                for segment in qna_data["rich_segments"]:
                    text = segment['text']
                    if segment['bold'] and segment['italic']:
                        rich_string_parts.append(bold_italic_format)
                    elif segment['bold']:
                        rich_string_parts.append(bold_format)
                    elif segment['italic']:
                        rich_string_parts.append(italic_format)
                    else:
                        rich_string_parts.append(text)
                        continue
                    rich_string_parts.append(text)

                # Write rich text if we have formatting, otherwise plain text
                if len(rich_string_parts) > 1:
                    ws.write_rich_string(row, 1, *rich_string_parts, cell_format)
                else:
                    ws.write(row, 1, qna_data["answer_text"], cell_format)
            else:
                ws.write(row, 1, qna_data["answer_text"], cell_format)

            # Links
            col = 2
            for link in qna_data["links"]:
                ws.write(row, col, link["text"], cell_format)
                ws.write(row, col + 1, link["url"], cell_format)
                col += 2

            row += 1

        # Set column widths
        ws.set_column(0, 0, 50)  # Question
        ws.set_column(1, 1, 60)  # Answer_Text
        for i in range(max_links):
            ws.set_column(2 + i*2, 2 + i*2, 30)      # Link_Text
            ws.set_column(2 + i*2 + 1, 2 + i*2 + 1, 50)  # Link_URL

        print(f"[QnA Export] Processing complete, writing Excel file...")
        wb.close()
        buf.seek(0)

        filename = f"qna_export_{lang_norm}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        file_size = buf.getbuffer().nbytes / 1024  # KB

        print(f"[QnA Export] ✅ Excel file created: {filename} ({file_size:.1f} KB)")
        print(f"[QnA Export]    Total rows: {row}")
        print(f"[QnA Export]    Max links per answer: {max_links}\n")

        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    except Exception as e:
        print(f"[QnA Export] ❌ Export failed: {str(e)}\n")
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")


__all__ = ["router"]
