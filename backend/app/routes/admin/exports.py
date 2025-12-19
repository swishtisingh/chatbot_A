from __future__ import annotations

import io, xlsxwriter
import asyncio
import re
import base64
import logging
import time
from typing import Optional, List, Dict, Any
from datetime import date, datetime, timedelta
from fastapi.responses import StreamingResponse
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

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
    Handles bold, italic, lists (ul/ol/li), and links.

    Returns:
        Dict with:
        - answer_text: Text with formatting preserved (lists converted to readable format)
        - links: List of dicts with 'text' and 'url'
        - rich_segments: List for Excel rich text formatting
    """
    if not html_content or not html_content.strip():
        return {"answer_text": "", "links": [], "rich_segments": []}

    try:
        soup = BeautifulSoup(html_content, 'html.parser')
    except Exception as e:
        logger.warning(f"[QnA Export] HTML parsing failed: {str(e)[:100]}")
        plain_text = re.sub(r'<[^>]+>', '', html_content).strip()
        return {
            "answer_text": plain_text,
            "links": [],
            "rich_segments": [{'text': plain_text, 'bold': False, 'italic': False}] if plain_text else []
        }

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

    def process_element(element, bold=False, italic=False, in_list=False, list_type=None, ol_counter=None):
        """Recursively process elements to extract formatted text, handling lists."""
        if ol_counter is None:
            ol_counter = [0]  # Use list to allow modification in nested calls
        
        if isinstance(element, str):
            text = element.strip()
            if text:
                answer_parts.append(text)
                rich_segments.append({
                    'text': text,
                    'bold': bold,
                    'italic': italic
                })
        elif hasattr(element, 'name') and element.name:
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
            elif element.name == 'ul':
                # Unordered list - process children and add bullet markers
                if answer_parts and answer_parts[-1] not in ['\n', '']:
                    answer_parts.append('\n')
                    rich_segments.append({'text': '\n', 'bold': False, 'italic': False})
                # Find all <li> elements directly (handles whitespace nodes properly)
                for li_item in element.find_all('li', recursive=False):
                    answer_parts.append('• ')
                    rich_segments.append({'text': '• ', 'bold': False, 'italic': False})
                    # Process all children of the <li> element
                    for li_child in li_item.children:
                        process_element(li_child, is_bold, is_italic, in_list=True, list_type='ul', ol_counter=ol_counter)
                    answer_parts.append('\n')
                    rich_segments.append({'text': '\n', 'bold': False, 'italic': False})
            elif element.name == 'ol':
                # Ordered list - process children and add number markers
                if answer_parts and answer_parts[-1] not in ['\n', '']:
                    answer_parts.append('\n')
                    rich_segments.append({'text': '\n', 'bold': False, 'italic': False})
                ol_counter[0] = 0  # Reset counter for this list
                # Find all <li> elements directly (handles whitespace nodes properly)
                for li_item in element.find_all('li', recursive=False):
                    ol_counter[0] += 1
                    number_marker = f'{ol_counter[0]}. '
                    answer_parts.append(number_marker)
                    rich_segments.append({'text': number_marker, 'bold': False, 'italic': False})
                    # Process all children of the <li> element
                    for li_child in li_item.children:
                        process_element(li_child, is_bold, is_italic, in_list=True, list_type='ol', ol_counter=ol_counter)
                    answer_parts.append('\n')
                    rich_segments.append({'text': '\n', 'bold': False, 'italic': False})
            elif element.name == 'li':
                # List item - process children (markers are added by parent ul/ol)
                for child in element.children:
                    process_element(child, is_bold, is_italic, in_list=True, list_type=list_type, ol_counter=ol_counter)
            elif element.name in ['br']:
                answer_parts.append('\n')
                rich_segments.append({
                    'text': '\n',
                    'bold': False,
                    'italic': False
                })
            elif element.name in ['p', 'div']:
                # Process children, add newline after (unless we're in a list)
                for child in element.children:
                    process_element(child, is_bold, is_italic, in_list=in_list, list_type=list_type, ol_counter=ol_counter)
                if not in_list and answer_parts and answer_parts[-1] != '\n':
                    answer_parts.append('\n')
                    rich_segments.append({
                        'text': '\n',
                        'bold': False,
                        'italic': False
                    })
            else:
                # Process children
                if hasattr(element, 'children'):
                    for child in element.children:
                        process_element(child, is_bold, is_italic, in_list=in_list, list_type=list_type, ol_counter=ol_counter)

    # Process the entire document
    try:
        # Check if soup has any children
        if not list(soup.children):
            # No children - might be plain text or empty
            plain_text = soup.get_text(strip=True)
            if plain_text:
                return {
                    "answer_text": plain_text,
                    "links": links,
                    "rich_segments": [{'text': plain_text, 'bold': False, 'italic': False}]
                }
        
        for element in soup.children:
            process_element(element)
    except Exception as e:
        logger.warning(f"[QnA Export] Error processing HTML elements: {str(e)[:100]}")
        # Fallback to simple text extraction
        plain_text = soup.get_text(separator=' ', strip=True)
        return {
            "answer_text": plain_text,
            "links": links,
            "rich_segments": [{'text': plain_text, 'bold': False, 'italic': False}] if plain_text else []
        }

    # Clean up the answer text
    answer_text = ''.join(answer_parts).strip()  # Use join without space to preserve formatting
    # Remove multiple spaces (but preserve newlines)
    answer_text = re.sub(r'[ \t]+', ' ', answer_text)  # Only collapse spaces/tabs, not newlines
    # Clean up excessive newlines (more than 2 consecutive)
    answer_text = re.sub(r'\n{3,}', '\n\n', answer_text)

    # Final fallback: if we got nothing but soup has text, use get_text
    if not answer_text:
        fallback_text = soup.get_text(separator=' ', strip=True)
        if fallback_text:
            answer_text = fallback_text
            rich_segments = [{'text': fallback_text, 'bold': False, 'italic': False}]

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
        logger.info(f"[QnA Export] Starting export for language: {lang_norm}, project: {project_name}")

        # Fetch ALL QnAs using pagination to ensure complete dataset
        all_qnas = []
        skip = 0
        batch_size = 1000  # Azure QnA API supports up to 1000 per request
        max_iterations = 100  # Safety limit to prevent infinite loops (100 * 1000 = 100K QnAs max)
        
        loop = asyncio.get_event_loop()

        batch_num = 1
        while batch_num <= max_iterations:
            # Add delay between requests to avoid rate limiting (except for first request)
            if batch_num > 1:
                delay_seconds = 1.2  # Slightly more than Azure's 1 second requirement
                logger.debug(f"[QnA Export] Waiting {delay_seconds}s before next batch to avoid rate limiting...")
                await asyncio.sleep(delay_seconds)
            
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
                logger.error(f"[QnA Export] Error fetching QnAs: {result['error']}")
                raise HTTPException(status_code=500, detail=f"Failed to fetch QnAs: {result['error']}")

            qnas = result.get("value", [])
            if not qnas:
                break

            all_qnas.extend(qnas)
            
            # Check if there are more results
            next_link = result.get("nextLink")
            returned_count = len(qnas)
            
            if not next_link and returned_count < batch_size:
                break
            
            # Increment skip for next batch
            skip += len(qnas)
            batch_num += 1

        if batch_num > max_iterations:
            logger.warning(f"[QnA Export] Reached max iterations limit ({max_iterations})")
            raise HTTPException(status_code=500, detail=f"Export stopped: Too many QnAs (exceeded {max_iterations} batches). Please contact support.")

        logger.info(f"[QnA Export] Fetched {len(all_qnas)} total QnA pairs")

        # Determine maximum number of links across all QnAs
        max_links = 0
        processed_qnas = []
        empty_answer_count = 0
        base64_decoded_count = 0
        total_processed = 0

        for qna in all_qnas:
            questions = qna.get("questions", [])
            original_answer = qna.get("answer", "")
            metadata = qna.get("metadata", {})
            total_processed += 1

            # Ensure answer is a string
            if not isinstance(original_answer, str):
                original_answer = str(original_answer) if original_answer else ""
            
            # Check metadata for base64 flag
            meta_dict = _metadata_to_dict(metadata) if metadata else {}
            base64_flag = meta_dict.get('base64_encoded', '')

            # Decode base64 answer if needed
            answer = original_answer
            should_force_decode = False
            is_html_like_original = '<' in original_answer and '>' in original_answer if original_answer else False
            
            if base64_flag and (base64_flag == 'true' or base64_flag is True or str(base64_flag).lower() == 'true'):
                should_force_decode = not is_html_like_original
            
            # Call the standard decode function
            answer = _decode_answer_from_base64(original_answer, metadata, source=project_name)
            
            # Ensure answer is a string after decoding
            if not isinstance(answer, str):
                answer = str(answer) if answer else ""
            
            # Check if decoding happened
            if answer != original_answer:
                base64_decoded_count += 1
            else:
                # Try aggressive decoding if metadata says base64 but standard decode didn't work
                if should_force_decode and original_answer and len(original_answer) > 10:
                    answer_stripped = original_answer.strip().replace('\n', '').replace('\r', '').replace(' ', '').replace('\t', '')
                    base64_pattern = r'^[A-Za-z0-9+/]+=*$'
                    looks_like_base64 = bool(re.match(base64_pattern, answer_stripped)) and len(answer_stripped) >= 10
                    
                    if not looks_like_base64 and len(answer_stripped) >= 10:
                        base64_chars = sum(1 for c in answer_stripped if c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=')
                        if base64_chars / len(answer_stripped) >= 0.8:
                            looks_like_base64 = True
                    
                    if looks_like_base64 and '<' not in original_answer:
                        try:
                            for attempt_value in [answer_stripped, original_answer.strip().replace('\n', '').replace('\r', ''), original_answer.strip()]:
                                if not attempt_value:
                                    continue
                                try:
                                    clean_value = attempt_value.replace('\n', '').replace('\r', '').replace(' ', '').replace('\t', '')
                                    missing_padding = len(clean_value) % 4
                                    if missing_padding:
                                        clean_value = clean_value + '=' * (4 - missing_padding)
                                    
                                    decoded_bytes = base64.b64decode(clean_value, validate=True)
                                    decoded_str = decoded_bytes.decode('utf-8', errors='strict')
                                    
                                    if decoded_str and decoded_str.strip():
                                        is_html = '<' in decoded_str and '>' in decoded_str
                                        is_shorter = len(decoded_str) < len(original_answer) * 0.9
                                        has_readable_text = bool(re.search(r'[a-zA-ZÀ-ÿ]{2,}', decoded_str))
                                        
                                        if is_html or is_shorter or has_readable_text:
                                            answer = decoded_str
                                            base64_decoded_count += 1
                                            break
                                except UnicodeDecodeError:
                                    try:
                                        decoded_str = decoded_bytes.decode('latin-1', errors='ignore')
                                        if decoded_str and decoded_str.strip():
                                            answer = decoded_str
                                            base64_decoded_count += 1
                                            break
                                    except:
                                        continue
                                except Exception:
                                    continue
                        except Exception:
                            pass
            
            # Remove the "Q) {{input.text}}" prefix from answer before processing
            answer = _remove_answer_prefix(answer)

            # Extract links and formatted text
            if not answer or not answer.strip():
                extracted = {"answer_text": "", "links": [], "rich_segments": []}
            else:
                extracted = _extract_links_and_text(answer)
            
            extracted_answer_text = extracted.get("answer_text", "").strip()
            
            # Track empty answers
            if not extracted_answer_text:
                empty_answer_count += 1

            max_links = max(max_links, len(extracted.get("links", [])))

            # Ensure questions is a list
            if not isinstance(questions, list):
                questions = [questions] if questions else []
            
            # Store each question as a separate row
            for question in questions:
                question_str = str(question) if question else ""
                processed_qnas.append({
                    "question": question_str,
                    "answer_text": extracted_answer_text,
                    "links": extracted.get("links", []),
                    "rich_segments": extracted.get("rich_segments", [])
                })

        logger.info(f"[QnA Export] Processed {total_processed} QnAs: {base64_decoded_count} decoded, {empty_answer_count} empty, {len(processed_qnas)} rows to export")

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
            question_str = qna_data.get("question", "")
            ws.write(row, 0, question_str, cell_format)

            # Answer with rich text formatting
            answer_text_to_write = qna_data.get("answer_text", "") or ""
            
            # Write answer_text to Excel
            rich_segments = qna_data.get("rich_segments", [])
            has_bold_italic = any(seg.get('bold') or seg.get('italic') for seg in rich_segments) if rich_segments else False
            
            if has_bold_italic:
                # Build rich string for Excel (preserves bold/italic formatting)
                rich_string_parts = []
                for segment in rich_segments:
                    text = segment.get('text', '')
                    if not text:
                        continue
                    if segment.get('bold') and segment.get('italic'):
                        rich_string_parts.extend([bold_italic_format, text])
                    elif segment.get('bold'):
                        rich_string_parts.extend([bold_format, text])
                    elif segment.get('italic'):
                        rich_string_parts.extend([italic_format, text])
                    else:
                        rich_string_parts.append(text)

                # Write rich text only if we have at least 2 format/text pairs (4+ items)
                if len(rich_string_parts) >= 4:
                    try:
                        ws.write_rich_string(row, 1, *rich_string_parts, cell_format)
                    except Exception as e:
                        # Fallback to plain text if rich string fails
                        logger.warning(f"[QnA Export] Rich string write failed for row {row}: {str(e)[:100]}")
                        ws.write(row, 1, answer_text_to_write, cell_format)
                else:
                    ws.write(row, 1, answer_text_to_write, cell_format)
            else:
                # No bold/italic formatting, but may have lists - write plain text (which includes list markers)
                ws.write(row, 1, answer_text_to_write, cell_format)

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

        wb.close()
        buf.seek(0)

        filename = f"qna_export_{lang_norm}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        file_size = buf.getbuffer().nbytes / 1024  # KB

        logger.info(f"[QnA Export] Excel file created: {filename} ({file_size:.1f} KB, {row} rows)")

        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    except Exception as e:
        logger.error(f"[QnA Export] Export failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")


__all__ = ["router"]
