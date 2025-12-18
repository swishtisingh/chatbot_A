from __future__ import annotations

import io, xlsxwriter
import asyncio
import re
import base64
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

    try:
        soup = BeautifulSoup(html_content, 'html.parser')
    except Exception as e:
        # If HTML parsing fails, try to extract plain text
        print(f"[QnA Export] ⚠️ BeautifulSoup parsing failed: {str(e)[:100]}")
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
                if hasattr(element, 'children'):
                    for child in element.children:
                        process_element(child, is_bold, is_italic)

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
        print(f"[QnA Export] ⚠️ Error processing HTML elements: {str(e)[:100]}")
        # Fallback to simple text extraction
        plain_text = soup.get_text(separator=' ', strip=True)
        return {
            "answer_text": plain_text,
            "links": links,
            "rich_segments": [{'text': plain_text, 'bold': False, 'italic': False}] if plain_text else []
        }

    # Clean up the answer text
    answer_text = ' '.join(answer_parts).strip()
    # Remove multiple spaces
    answer_text = re.sub(r'\s+', ' ', answer_text)
    # Clean up newlines
    answer_text = re.sub(r'\n\s*\n+', '\n', answer_text)

    # Final fallback: if we got nothing but soup has text, use get_text
    if not answer_text:
        fallback_text = soup.get_text(separator=' ', strip=True)
        if fallback_text:
            print(f"[QnA Export] ⚠️ Extraction returned empty, using fallback get_text (length: {len(fallback_text)})")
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
        empty_answer_count = 0
        base64_decoded_count = 0
        total_processed = 0

        for qna in all_qnas:
            questions = qna.get("questions", [])
            original_answer = qna.get("answer", "")
            qna_id = qna.get("id", "")
            metadata = qna.get("metadata", {})
            total_processed += 1

            # Ensure answer is a string
            if not isinstance(original_answer, str):
                original_answer = str(original_answer) if original_answer else ""
            
            # Ensure qna_id is a string for logging
            qna_id_str = str(qna_id) if qna_id else "N/A"
            
            # Check metadata for base64 flag
            meta_dict = _metadata_to_dict(metadata) if metadata else {}
            base64_flag = meta_dict.get('base64_encoded', '')
            
            # CONCISE LOGGING: Only log essential info, especially for "Tu parles" questions
            is_tu_parles = any("Tu parles" in str(q) for q in questions) if questions else False
            
            if is_tu_parles:
                print(f"\n[QnA Export] 🔍 'Tu parles' question detected - Detailed logging:")
                print(f"[QnA Export]   QnA ID: {qna_id_str}")
                print(f"[QnA Export]   Questions: {questions}")
                print(f"[QnA Export]   📥 FROM AZURE - Answer (len={len(original_answer) if original_answer else 0}): {repr(original_answer)}")
                print(f"[QnA Export]   📥 FROM AZURE - Metadata base64_encoded: {base64_flag}")
                # Check if it looks like base64
                if original_answer:
                    answer_stripped_check = original_answer.strip().replace('\n', '').replace('\r', '').replace(' ', '').replace('\t', '')
                    is_base64_like = bool(re.match(r'^[A-Za-z0-9+/]+=*$', answer_stripped_check)) and len(answer_stripped_check) >= 10
                    print(f"[QnA Export]   📥 FROM AZURE - Looks like base64: {is_base64_like}")
                    if is_base64_like:
                        print(f"[QnA Export]   📥 FROM AZURE - Stripped base64: {answer_stripped_check}")

            # CRITICAL: Decode base64 answer if needed (answers are stored base64-encoded)
            # This is why export was showing blanks - we need to decode first!
            
            # FIRST: Check if original_answer is actually base64 (even if Azure decoded it, we might get base64)
            # If metadata says base64_encoded=true, we MUST try to decode it
            answer = original_answer
            should_force_decode = False
            is_html_like_original = '<' in original_answer and '>' in original_answer if original_answer else False
            
            if base64_flag and (base64_flag == 'true' or base64_flag is True or str(base64_flag).lower() == 'true'):
                if is_tu_parles:
                    print(f"[QnA Export]   Metadata confirms: base64_encoded=true")
                
                # Determine if we should force decode
                if is_html_like_original:
                    if is_tu_parles:
                        print(f"[QnA Export]   ⚠️ Original answer looks like HTML (Azure may have already decoded it)")
                    should_force_decode = False
                else:
                    # If it doesn't look like HTML but metadata says base64, try to decode anyway
                    should_force_decode = True
            
            # Call the standard decode function
            answer = _decode_answer_from_base64(original_answer, metadata, source=project_name)
            
            # Ensure answer is a string after decoding
            if not isinstance(answer, str):
                answer = str(answer) if answer else ""
            
            if is_tu_parles:
                print(f"[QnA Export]   🔄 STEP 1 - After decode: {repr(answer)}")
                print(f"[QnA Export]   🔄 STEP 1 - Changed: {answer != original_answer}")
            
            # Check if decoding happened
            if answer != original_answer:
                base64_decoded_count += 1
                decoded_preview = (answer[:200] + "...") if len(answer) > 200 else answer
                print(f"[QnA Export]   ✓ Base64 decoded! Length: {len(original_answer)} -> {len(answer)}")
                print(f"[QnA Export]   Decoded answer preview: {decoded_preview}")
            else:
                if is_tu_parles:
                    print(f"[QnA Export]   No base64 decoding applied (answer unchanged)")
                
                # SPECIAL CASE: If metadata says base64_encoded=true but _decode_answer_from_base64 didn't decode it,
                # we need to try more aggressive decoding. The answer might be base64 but not match the pattern check.
                should_try_aggressive_decode = should_force_decode
                if should_try_aggressive_decode and is_tu_parles:
                    print(f"[QnA Export]   ⚠️ FORCING aggressive decode because metadata says base64_encoded=true")
                
                # AGGRESSIVE base64 detection: Try to decode if it looks like base64, regardless of metadata
                # OR if metadata says it's base64 (even if it doesn't look like it)
                # NOTE: Azure API might return base64 OR already decoded HTML - we need to handle both
                if original_answer and len(original_answer) > 10:
                    # Remove all whitespace for base64 check
                    answer_stripped = original_answer.strip().replace('\n', '').replace('\r', '').replace(' ', '').replace('\t', '')
                    
                    # More lenient base64 pattern - allow for potential encoding issues
                    base64_pattern = r'^[A-Za-z0-9+/]+=*$'
                    looks_like_base64 = bool(re.match(base64_pattern, answer_stripped)) and len(answer_stripped) >= 10
                    
                    # Also check if it's mostly base64 characters (at least 80%)
                    if not looks_like_base64 and len(answer_stripped) >= 10:
                        base64_chars = sum(1 for c in answer_stripped if c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=')
                        base64_ratio = base64_chars / len(answer_stripped) if answer_stripped else 0
                        if base64_ratio >= 0.8:  # 80% base64 characters
                            looks_like_base64 = True
                            # Only log for "Tu parles" questions to reduce noise
                            if is_tu_parles:
                                print(f"[QnA Export]   Base64 heuristic: {base64_ratio*100:.1f}% base64 characters detected")
                    
                    # If metadata says it's base64 OR it looks like base64, try decoding
                    # IMPORTANT: If metadata says base64 but answer looks like HTML, Azure already decoded it
                    # In that case, we should use the HTML as-is (it's already decoded)
                    is_html_like = '<' in original_answer and '>' in original_answer
                    
                    if should_try_aggressive_decode and is_html_like:
                        if is_tu_parles:
                            print(f"[QnA Export]   ⚠️ Metadata says base64 but answer looks like HTML - Azure already decoded it!")
                        # Answer is already decoded, proceed with it
                    elif looks_like_base64 or (should_try_aggressive_decode and not is_html_like):
                        if should_try_aggressive_decode and not looks_like_base64 and is_tu_parles:
                            print(f"[QnA Export]   ⚠️ FORCING base64 decode attempt (metadata says base64_encoded=true)")
                        
                        try:
                            # Try multiple decode attempts with different cleaning methods
                            decode_attempts = [
                                ("stripped", answer_stripped),
                                ("original_cleaned", original_answer.strip().replace('\n', '').replace('\r', '')),
                                ("original_as_is", original_answer.strip())
                            ]
                            
                            decoded_str = None
                            for attempt_name, attempt_value in decode_attempts:
                                if not attempt_value:
                                    continue
                                try:
                                    # Clean and fix padding
                                    clean_value = attempt_value.replace('\n', '').replace('\r', '').replace(' ', '').replace('\t', '')
                                    missing_padding = len(clean_value) % 4
                                    if missing_padding:
                                        clean_value = clean_value + '=' * (4 - missing_padding)
                                    
                                    # Decode
                                    decoded_bytes = base64.b64decode(clean_value, validate=True)
                                    decoded_str = decoded_bytes.decode('utf-8', errors='strict')
                                    
                                    if is_tu_parles:
                                        print(f"[QnA Export]   ✓ Base64 decode successful using {attempt_name} method!")
                                    break
                                except UnicodeDecodeError:
                                    try:
                                        decoded_str = decoded_bytes.decode('latin-1', errors='ignore')
                                        if is_tu_parles:
                                            print(f"[QnA Export]   ✓ Base64 decode successful using {attempt_name} method (latin-1)!")
                                        break
                                    except:
                                        if is_tu_parles:
                                            print(f"[QnA Export]   Base64 decode attempt ({attempt_name}) failed")
                                        continue
                                except Exception as e:
                                    if is_tu_parles:
                                        print(f"[QnA Export]   Base64 decode attempt ({attempt_name}) failed: {type(e).__name__}")
                                    continue
                            
                            if decoded_str:
                                # Validate decoded content
                                has_content = bool(decoded_str and decoded_str.strip())
                                is_html = '<' in decoded_str and '>' in decoded_str
                                is_shorter = len(decoded_str) < len(original_answer) * 0.9
                                has_readable_text = bool(re.search(r'[a-zA-ZÀ-ÿ]{2,}', decoded_str))
                                
                                if has_content and (is_html or is_shorter or has_readable_text):
                                    if is_tu_parles:
                                        print(f"[QnA Export]   ⚠️ AGGRESSIVE base64 decode SUCCESSFUL!")
                                        print(f"[QnA Export]   Decoded: {repr(decoded_str)}")
                                    answer = decoded_str
                                    base64_decoded_count += 1
                                elif is_tu_parles:
                                    print(f"[QnA Export]   Base64 decode attempted but result doesn't look valid: {repr(decoded_str[:100])}")
                            elif is_tu_parles:
                                print(f"[QnA Export]   All base64 decode attempts failed")
                        except Exception as e:
                            if is_tu_parles:
                                print(f"[QnA Export]   Manual base64 decode attempt failed: {type(e).__name__}: {str(e)[:100]}")
            
            # Final check: if answer is still empty or just whitespace after decoding, log it
            if (not answer or not answer.strip()) and is_tu_parles:
                print(f"[QnA Export]   ⚠️ WARNING: Answer is empty after decoding!")
                print(f"[QnA Export]   Original answer: {repr(original_answer)}")

            # Remove the "Q) {{input.text}}" prefix from answer before processing
            answer_before_prefix_removal = answer
            answer = _remove_answer_prefix(answer)
            if is_tu_parles:
                print(f"[QnA Export]   🔄 STEP 2 - After prefix removal: {repr(answer)}")
                print(f"[QnA Export]   🔄 STEP 2 - Changed: {answer != answer_before_prefix_removal}")

            # Extract links and formatted text
            # CRITICAL: Ensure answer has content before extraction
            if not answer or not answer.strip():
                if is_tu_parles:
                    print(f"[QnA Export]   ⚠️ WARNING: Answer is empty before extraction!")
                extracted = {"answer_text": "", "links": [], "rich_segments": []}
            else:
                extracted = _extract_links_and_text(answer)
                if is_tu_parles:
                    print(f"[QnA Export]   🔄 STEP 3 - After extraction answer_text: {repr(extracted.get('answer_text', ''))}")
                    print(f"[QnA Export]   🔄 STEP 3 - answer_text length: {len(extracted.get('answer_text', ''))}")
            
            # CRITICAL: Fallback strategies to ensure we never lose the answer
            extracted_answer_text = extracted.get("answer_text", "").strip() if extracted.get("answer_text") else ""
            
            # If extraction failed but we have raw answer, try fallbacks
            if not extracted_answer_text and answer and answer.strip():
                # Try BeautifulSoup first (best for HTML)
                try:
                    fallback_text = BeautifulSoup(answer, "html.parser").get_text(separator=" ", strip=True)
                    if fallback_text and fallback_text.strip():
                        extracted["answer_text"] = fallback_text
                        extracted_answer_text = fallback_text
                    else:
                        # Try regex to strip HTML tags
                        text_only = re.sub(r'<[^>]+>', ' ', answer)
                        text_only = re.sub(r'\s+', ' ', text_only).strip()
                        if text_only:
                            extracted["answer_text"] = text_only
                            extracted_answer_text = text_only
                        else:
                            # Last resort: use raw answer as-is
                            extracted["answer_text"] = answer.strip()
                            extracted_answer_text = answer.strip()
                except Exception:
                    # If BeautifulSoup fails, try regex then raw
                    text_only = re.sub(r'<[^>]+>', ' ', answer)
                    text_only = re.sub(r'\s+', ' ', text_only).strip()
                    extracted["answer_text"] = text_only if text_only else answer.strip()
                    extracted_answer_text = extracted["answer_text"]
            
            # Track empty answers
            if not extracted_answer_text:
                empty_answer_count += 1

            max_links = max(max_links, len(extracted["links"]))

            # Ensure questions is a list
            if not isinstance(questions, list):
                questions = [questions] if questions else []
            
            # Store each question as a separate row (without QnA_ID)
            for question in questions:
                # Ensure question is a string
                question_str = str(question) if question else ""
                final_answer_text = extracted_answer_text  # Use the already-processed answer_text
                
                # Final safety check: if still empty but raw answer exists, use it
                if not final_answer_text and answer and answer.strip():
                    try:
                        final_answer_text = BeautifulSoup(answer, "html.parser").get_text(separator=" ", strip=True) or answer.strip()
                    except:
                        final_answer_text = re.sub(r'<[^>]+>', ' ', answer)
                        final_answer_text = re.sub(r'\s+', ' ', final_answer_text).strip() or answer.strip()
                    extracted["answer_text"] = final_answer_text
                
                if is_tu_parles:
                    print(f"[QnA Export]   🔄 STEP 4 - Final answer_text for Excel: {repr(final_answer_text)}")
                    print(f"[QnA Export]   🔄 STEP 4 - Final answer_text length: {len(final_answer_text)}")
                    if not final_answer_text:
                        print(f"[QnA Export]   ❌ PROBLEM: Final answer_text is EMPTY!")
                        print(f"[QnA Export]   Original: {repr(original_answer)}")
                        print(f"[QnA Export]   After decode: {repr(answer)}")
                        print(f"[QnA Export]   Extracted: {repr(extracted.get('answer_text', ''))}")
                    else:
                        print(f"[QnA Export]   ✓ SUCCESS: Final answer_text has content")
                
                processed_qnas.append({
                    "question": question_str,
                    "answer_text": final_answer_text,
                    "links": extracted.get("links", []),
                    "rich_segments": extracted.get("rich_segments", [])
                })

        print(f"\n[QnA Export] Processing Summary:")
        print(f"[QnA Export]   Total QnAs processed: {total_processed}")
        print(f"[QnA Export]   Base64 decoded: {base64_decoded_count}")
        print(f"[QnA Export]   Empty answers detected: {empty_answer_count}")
        print(f"[QnA Export]   Total rows to export: {len(processed_qnas)}")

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
            
            # Log for "Tu parles" questions
            is_tu_parles_row = "Tu parles" in question_str if question_str else False
            if is_tu_parles_row:
                print(f"[QnA Export] 📝 Writing to Excel row {row}:")
                print(f"[QnA Export]   Question: {repr(question_str)}")
                print(f"[QnA Export]   Answer_text to write: {repr(answer_text_to_write)}")
                print(f"[QnA Export]   Answer_text length: {len(answer_text_to_write)}")
                print(f"[QnA Export]   Rich segments count: {len(qna_data.get('rich_segments', []))}")
            
            # Write answer_text to Excel
            rich_segments = qna_data.get("rich_segments", [])
            has_formatting = any(seg.get('bold') or seg.get('italic') for seg in rich_segments) if rich_segments else False
            
            if has_formatting:
                # Build rich string for Excel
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
                        if is_tu_parles_row:
                            print(f"[QnA Export]   ✓ Wrote rich string to Excel (items: {len(rich_string_parts)})")
                    except Exception as e:
                        if is_tu_parles_row:
                            print(f"[QnA Export]   ⚠️ Rich string write failed, using plain text: {str(e)[:100]}")
                        ws.write(row, 1, answer_text_to_write, cell_format)
                else:
                    ws.write(row, 1, answer_text_to_write, cell_format)
            else:
                # No formatting, write plain text
                ws.write(row, 1, answer_text_to_write, cell_format)
                if is_tu_parles_row:
                    print(f"[QnA Export]   ✓ Wrote plain text to Excel")
            
            if is_tu_parles_row and not answer_text_to_write:
                print(f"[QnA Export]   ❌ WARNING: answer_text_to_write is EMPTY when writing to Excel!")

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
