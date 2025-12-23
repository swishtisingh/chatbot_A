import os, requests, time, re, logging, base64
from typing import Any, Dict, List, Optional
from io import BytesIO
try:
    import pandas as pd
except ImportError:
    pd = None
try:
    from openpyxl import load_workbook
    from openpyxl.cell.cell import Cell
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.utils import get_column_letter
    # Try to import InlineFont for better font detection
    try:
        from openpyxl.cell.rich_text import InlineFont
    except ImportError:
        InlineFont = None
except ImportError:
    load_workbook = None
    Cell = None
    CellRichText = None
    TextBlock = None
    InlineFont = None
    get_column_letter = None


class QnAError(RuntimeError):
    pass


def _metadata_to_dict(metadata: Any) -> Dict[str, str]:
    """
    Convert Azure CQA metadata into a flat dict.

    Azure Custom Question Answering APIs commonly represent metadata as a list of
    {"key": "...", "value": "..."} items, while some parts of this codebase
    historically used a dict. This helper supports both shapes.
    """
    if not metadata:
        return {}

    if isinstance(metadata, dict):
        out: Dict[str, str] = {}
        for k, v in metadata.items():
            if k is None or v is None:
                continue
            out[str(k)] = str(v)
        return out

    if isinstance(metadata, list):
        out: Dict[str, str] = {}
        for item in metadata:
            if not isinstance(item, dict):
                continue
            key = item.get("key") or item.get("name")
            value = item.get("value")
            if key is None or value is None:
                continue
            out[str(key)] = str(value)
        return out

    return {}


def _normalize_metadata_for_authoring(metadata: Any) -> List[Dict[str, str]]:
    """
    Normalize metadata into Azure CQA authoring format.

    Authoring APIs expect metadata as a list of {"name": "...", "value": "..."}.
    Note: Some Azure API versions may use "key" instead of "name", but current
    authoring APIs use "name". Sending metadata as a JSON object/dict can cause
    400-level validation errors (often reported as a bad argument).
    """
    as_dict = _metadata_to_dict(metadata)
    items: List[Dict[str, str]] = []
    for key, raw_value in as_dict.items():
        # Skip None, empty string, or whitespace-only values (Azure may reject them)
        if raw_value is None or (isinstance(raw_value, str) and not raw_value.strip()):
            continue
        # Sanitize and truncate metadata values
        value = _sanitize_metadata_value(str(raw_value))
        value = _truncate_metadata_value(value, max_length=500)
        # Only add if value is not empty after processing
        if value and value.strip():
            # Azure CQA authoring API expects "name" instead of "key" for metadata
            items.append({"name": str(key), "value": value})
    return items


def _truncate_metadata_value(value: str, max_length: int = 500) -> str:
    """
    Truncate metadata value to comply with Azure QnA's 500 character limit.
    
    Azure QnA has a hard limit of 500 characters per metadata value.
    This function truncates values that exceed this limit and logs a warning.
    
    Args:
        value: Metadata value string
        max_length: Maximum allowed length (default: 500 for Azure QnA)
    
    Returns:
        Truncated metadata value (max 500 characters)
    """
    import logging
    logger = logging.getLogger(__name__)
    
    if not value:
        return value
    
    value_str = str(value)
    if len(value_str) > max_length:
        truncated = value_str[:max_length]
        logger.warning(
            f"[Azure QnA] Metadata value truncated from {len(value_str)} to {max_length} characters: '{value_str[:50]}...'"
        )
        return truncated
    
    return value_str


def _is_base64_encoded(text: str) -> bool:
    """
    Check if a string is base64 encoded.
    
    Args:
        text: The string to check
    
    Returns:
        True if the string appears to be base64 encoded
    """
    if not text:
        return False
    
    try:
        # Base64 strings typically contain only A-Z, a-z, 0-9, +, /, and = (padding)
        # They are usually longer and don't contain spaces (unless it's a multi-line base64)
        import re
        base64_pattern = re.compile(r'^[A-Za-z0-9+/]+=*$')
        # Check if it's a valid base64 string (no spaces, only base64 chars)
        if ' ' in text or '\n' in text:
            return False
        # Check if it matches base64 pattern and is reasonably long
        if len(text) > 20 and base64_pattern.match(text):
            # Try to decode it to verify
            try:
                base64.b64decode(text)
                return True
            except Exception:
                return False
        return False
    except Exception:
        return False


def _add_answer_prefix(answer: str, is_base64: bool = False) -> str:
    """
    Add hardcoded prefix to answer before storing to Azure QnA.
    
    Args:
        answer: The answer text (HTML)
        is_base64: Not used - kept for backward compatibility
    
    Returns:
        Answer with prefix added (if not already present)
        Format: <b>Q) {{input.text}}</b> <p></p> + answer (both as HTML, will be encoded together)
    """
    prefix = "<b>Q) {{input.text}}</b>"
    
    # Check if prefix already exists
    answer_stripped = answer.strip()
    prefix_stripped = prefix.strip()
    
    if answer_stripped.startswith(prefix_stripped):
        return answer
    
    # Add prefix with empty paragraph tag: <b>Q) {{input.text}}</b> <p></p>
    prefix_with_p = f"{prefix} <p></p>"
    
    # Add prefix before the answer
    return prefix_with_p + answer


def _sanitize_metadata_value(value: str) -> str:
    """
    Sanitize metadata value to remove characters disallowed by Azure QnA.
    
    Azure QnA disallows ':' and '|' characters in metadata values.
    These characters are replaced with safe alternatives.
    
    Args:
        value: Metadata value string
    
    Returns:
        Sanitized metadata value with disallowed characters replaced
    """
    if not value:
        return value
    
    # Replace disallowed characters
    # ':' -> '-' (common alternative)
    # '|' -> ',' (common alternative)
    sanitized = str(value).replace(':', '-').replace('|', ',')
    
    return sanitized


def _process_structured_links(answer_html: str, row: pd.Series, df_columns: list,
                             answer_text_cell=None, worksheet=None, excel_data=None) -> str:
    """
    Process structured link columns (Answer_Text, Link_Text_X, Link_URL_X) and replace
    link texts with HTML anchor tags.

    This function supports multiple partial hyperlinks in a single answer using structured columns.
    Excel does not support partial clickable hyperlinks, so business users use columns like:
    - Answer_Text: Plain text answer (optional, if not present uses converted HTML)
    - Link_Text_1, Link_URL_1: First link pair
    - Link_Text_2, Link_URL_2: Second link pair
    - Link_Text_3, Link_URL_3: Third link pair
    - Link_Text_N, Link_URL_N: Additional link pairs (dynamically detected, any number)

    Processing Rules:
    - If Answer_Text exists, use it as base (with cell-level formatting preserved)
    - Otherwise, use the HTML from Excel formatting conversion
    - Replace only the first occurrence of each Link_Text_X
    - Do NOT replace text inside already generated <a> tags
    - Process links in numeric order (1, 2, 3)

    Args:
        answer_html: The HTML answer (from Excel formatting conversion or plain text)
        row: pandas Series representing the current row
        df_columns: List of column names in the dataframe
        answer_text_cell: openpyxl Cell object for Answer_Text column (optional)
        worksheet: openpyxl Worksheet object (optional)

    Returns:
        HTML string with link texts replaced by <a> tags
    """
    import logging
    import re
    logger = logging.getLogger(__name__)
    
    # Check if Answer_Text column exists - if so, use it as the base text
    answer_text_col = None
    for col in df_columns:
        col_lower = str(col).strip().lower()
        if col_lower in ['answer_text', 'answer text']:
            answer_text_col = col
            break
    
    used_answer_text = False
    # Check if Answer_Text column exists and has value
    answer_text_value = None
    if answer_text_col and pd.notna(row.get(answer_text_col)):
        base_text = str(row[answer_text_col]).strip()
        if base_text and base_text.lower() != 'nan':
            answer_text_value = base_text
    
    # Determine which base to use:
    # - If Answer_Text exists AND original HTML has no formatting (plain text), use Answer_Text
    # - If Answer_Text exists AND original HTML has formatting, prefer formatted HTML (unless link pairs exist)
    # - If no Answer_Text, use original HTML
    has_html_formatting = re.search(r'<[^>]+>', answer_html) is not None
    
    if answer_text_value:
        # Check if we have link pairs - if yes, we need Answer_Text for link replacement
        # First, check if link pairs exist (we'll check this later, but for now assume we might need Answer_Text)
        # If original HTML has formatting, prefer it unless we have link pairs
        if has_html_formatting:
            # Original HTML has formatting - check if we need Answer_Text for links
            # We'll decide after checking for link pairs
            logger.debug(f"[Structured Links] Answer_Text provided but original HTML has formatting, will check for link pairs first")
            result_html = answer_html  # Use formatted HTML initially
            used_answer_text = False
        else:
            # Original HTML is plain text, use Answer_Text
            logger.info(f"[Structured Links] Using Answer_Text column as base: '{answer_text_value[:50]}...'")
            result_html = answer_text_value
            used_answer_text = True
    else:
        # Use the existing HTML answer (from Excel formatting conversion)
        result_html = answer_html
        logger.debug(f"[Structured Links] No Answer_Text column found, using converted HTML")
    
    # Dynamically find all Link_Text_X and Link_URL_X pairs (X can be any number)
    link_pairs = []
    
    # First, find all link column numbers dynamically by scanning all columns
    link_numbers = set()
    for col in df_columns:
        col_lower = str(col).strip().lower()
        # Match patterns like: link_text_1, link text 1, linktext1, link_text1, link_url_1, etc.
        # Pattern to extract number from column names
        match = re.search(r'link[_\s]*text[_\s]*(\d+)|link[_\s]*url[_\s]*(\d+)|link[_\s]*(\d+)', col_lower)
        if match:
            # Extract the number from any of the capture groups
            num = match.group(1) or match.group(2) or match.group(3)
            if num:
                link_numbers.add(int(num))
    
    # Sort numbers to process in order
    sorted_numbers = sorted(link_numbers)
    
    if not sorted_numbers:
        logger.debug(f"[Structured Links] No link columns found in columns: {df_columns}")
    else:
        logger.info(f"[Structured Links] Found link column numbers: {sorted_numbers}")
    
    # Process each link number found
    for i in sorted_numbers:
        link_text_col = None
        link_url_col = None
        
        # Find Link_Text_X column (case-insensitive, flexible naming)
        for col in df_columns:
            col_lower = str(col).strip().lower()
            if col_lower in [f'link_text_{i}', f'link text {i}', f'linktext{i}', f'link_text{i}']:
                link_text_col = col
                break
        
        # Find Link_URL_X column (case-insensitive, flexible naming)
        for col in df_columns:
            col_lower = str(col).strip().lower()
            if col_lower in [f'link_url_{i}', f'link url {i}', f'linkurl{i}', f'link_url{i}', f'link_{i}']:
                link_url_col = col
                break
        
        # If both columns exist and have values, add to link pairs
        if link_text_col and link_url_col:
            link_text = None
            link_url = None
            
            if pd.notna(row.get(link_text_col)):
                link_text_val = str(row[link_text_col]).strip()
                if link_text_val and link_text_val.lower() != 'nan':
                    link_text = link_text_val
            
            if pd.notna(row.get(link_url_col)):
                link_url_val = str(row[link_url_col]).strip()
                if link_url_val and link_url_val.lower() != 'nan':
                    link_url = link_url_val
            
            if link_text and link_url:
                link_pairs.append((i, link_text, link_url))
                logger.info(f"[Structured Links] Found link pair {i}: text='{link_text[:30]}...', url='{link_url[:50]}...'")
            elif link_text or link_url:
                logger.warning(f"[Structured Links] Link pair {i} incomplete: text={link_text is not None}, url={link_url is not None}")
    
    # Now decide which base to use based on link pairs:
    # - If link pairs exist AND Answer_Text exists, use Answer_Text (needed for link replacement)
    # - If no link pairs, prefer formatted HTML from Excel (preserves formatting like bold, italic, etc.)
    # - If no formatted HTML, use Answer_Text if available
    has_html_formatting = re.search(r'<[^>]+>', answer_html) is not None

    if link_pairs and answer_text_value:
        # Link pairs exist - need Answer_Text for link replacement
        # IMPORTANT: Convert Answer_Text cell to HTML to preserve cell-level formatting (bold, italic, etc.)
        if answer_text_cell:
            logger.info(f"[Structured Links] Link pairs found, converting Answer_Text cell to HTML with formatting...")
            result_html = _convert_excel_cell_to_html(answer_text_cell, answer_text_value, worksheet=worksheet,
                                                      cell_coord=answer_text_cell.coordinate if answer_text_cell else None,
                                                      excel_data=excel_data)
            # Remove the wrapping <p> tags if present, we'll add them back later if needed
            if result_html.startswith('<p>') and result_html.endswith('</p>'):
                result_html = result_html[3:-4]
            logger.info(f"[Structured Links] Answer_Text converted with formatting: '{result_html[:100]}...'")
        else:
            logger.info(f"[Structured Links] Link pairs found, using Answer_Text column as plain text (no cell object): '{answer_text_value[:50]}...'")
            result_html = answer_text_value
        used_answer_text = True
    elif answer_text_value and not has_html_formatting:
        # No link pairs, but original HTML is plain text - use Answer_Text with formatting
        if answer_text_cell:
            logger.info(f"[Structured Links] Converting Answer_Text cell to HTML with formatting (no link pairs)...")
            result_html = _convert_excel_cell_to_html(answer_text_cell, answer_text_value, worksheet=worksheet,
                                                      cell_coord=answer_text_cell.coordinate if answer_text_cell else None,
                                                      excel_data=excel_data)
            # Remove the wrapping <p> tags if present, we'll add them back later if needed
            if result_html.startswith('<p>') and result_html.endswith('</p>'):
                result_html = result_html[3:-4]
            logger.info(f"[Structured Links] Answer_Text converted with formatting: '{result_html[:100]}...'")
        else:
            logger.info(f"[Structured Links] Using Answer_Text column as base (no formatting in original): '{answer_text_value[:50]}...'")
            result_html = answer_text_value
        used_answer_text = True
    elif has_html_formatting:
        # Use the formatted HTML from Excel (preserves formatting like bold, italic, etc.)
        result_html = answer_html
        if answer_text_value:
            logger.info(f"[Structured Links] Answer_Text provided but preserving formatted HTML from Excel (no link pairs)")
        else:
            logger.debug(f"[Structured Links] Using formatted HTML from Excel conversion")
    else:
        # No formatting, no Answer_Text - use original HTML
        result_html = answer_html
        logger.debug(f"[Structured Links] Using converted HTML")
    
    # If no link pairs found, still need to convert lists if using Answer_Text
    if not link_pairs:
        logger.debug(f"[Structured Links] No link pairs found")
        # Convert list patterns to HTML lists (especially important when using Answer_Text)
        result_html = _convert_text_to_lists(result_html)
        # If we used Answer_Text and it has no HTML tags after list conversion, wrap in <p>
        has_lists = '<ul>' in result_html or '<ol>' in result_html
        if used_answer_text and not re.search(r'<[^>]+>', result_html) and not has_lists:
            result_html = f"<p>{result_html}</p>"
        logger.info(f"[Structured Links] No link pairs, result: '{result_html[:100]}...'")
        return result_html
    
    # Process link pairs in order (1, 2, 3)
    # Replace link texts with HTML anchors, avoiding text inside existing <a> tags
    processed_html = result_html
    
    # Process each link pair in order
    for link_num, link_text, link_url in link_pairs:
        # Verify link_text exists in the answer
        if link_text not in processed_html:
            logger.warning(f"[Structured Links] Link text '{link_text[:30]}...' not found in answer, skipping")
            continue
        
        # Find all positions where link_text appears
        positions = []
        search_start = 0
        while True:
            pos = processed_html.find(link_text, search_start)
            if pos == -1:
                break
            positions.append(pos)
            search_start = pos + 1
        
        if not positions:
            logger.warning(f"[Structured Links] Link text '{link_text[:30]}...' not found in processed HTML, skipping")
            continue
        
        # Check each position to see if it's inside an <a> tag
        replacement_made = False
        for pos in positions:
            # Check if this position is inside an <a> tag
            text_before = processed_html[:pos]
            
            # Count unclosed <a> tags before this position
            open_a_tags = len(re.findall(r'<a\s+[^>]*>', text_before, re.IGNORECASE))
            close_a_tags = len(re.findall(r'</a>', text_before, re.IGNORECASE))
            
            # If there are unclosed <a> tags, this text is inside a link - skip it
            if open_a_tags > close_a_tags:
                logger.debug(f"[Structured Links] Link text at position {pos} is inside existing <a> tag, skipping")
                continue
            
            # This occurrence is safe to replace
            # Replace only the first occurrence (as per requirements)
            # Escape URL for HTML (basic escaping)
            escaped_url = link_url.replace('"', '&quot;').replace("'", '&#39;')
            link_html = f'<a href="{escaped_url}">{link_text}</a>'
            processed_html = processed_html[:pos] + link_html + processed_html[pos + len(link_text):]
            logger.info(f"[Structured Links] Replaced link text '{link_text[:30]}...' with <a> tag at position {pos}")
            replacement_made = True
            break  # Only replace first occurrence
        
        if not replacement_made:
            logger.warning(f"[Structured Links] Could not replace link text '{link_text[:30]}...' (all occurrences inside existing <a> tags)")
    
    # Convert list patterns to HTML lists BEFORE wrapping in <p> tags
    # This ensures lists are properly detected even when using Answer_Text
    processed_html = _convert_text_to_lists(processed_html)
    
    # If the result doesn't have any HTML tags and we started with plain text, wrap in <p>
    # But only if no lists were detected (lists are block elements, don't need <p> wrapper)
    has_lists_after_conversion = '<ul>' in processed_html or '<ol>' in processed_html
    if used_answer_text and not re.search(r'<[^>]+>', processed_html) and not has_lists_after_conversion:
        processed_html = f"<p>{processed_html}</p>"
        logger.debug(f"[Structured Links] Wrapped plain text result in <p> tag")
    elif has_lists_after_conversion:
        logger.info(f"[Structured Links] Lists detected after conversion, not wrapping entire content in <p>")
    
    logger.info(f"[Structured Links] Processed {len(link_pairs)} link pairs, result: '{processed_html[:100]}...'")
    return processed_html


def _convert_text_to_lists(html_text: str) -> str:
    """
    Convert text with list patterns (bullets and numbered items) to HTML lists.
    
    Detects and converts:
    - Unordered lists: Lines starting with '- ', '• ', '* ' (with optional leading whitespace)
    - Ordered lists: Lines starting with '1. ', '2. ', '3. ', etc. (with optional leading whitespace)
    
    Handles mixed content (text paragraphs + lists) and preserves existing HTML formatting.
    
    Args:
        html_text: HTML string (may contain formatting tags like <b>, <i>, <a>, etc.)
    
    Returns:
        HTML string with list patterns converted to <ul>, <ol>, and <li> tags
    """
    import re
    import logging
    logger = logging.getLogger(__name__)
    
    if not html_text or not html_text.strip():
        return html_text
    
    # Patterns for detecting list items
    # Unordered: - , • , *  (with optional leading whitespace, may have HTML tags before marker)
    unordered_pattern = re.compile(r'^(\s*)([-•*])\s+(.+)$', re.MULTILINE)
    # Ordered: 1. , 2. , 3. , etc. (with optional leading whitespace)
    ordered_pattern = re.compile(r'^(\s*)(\d+)\.\s+(.+)$', re.MULTILINE)
    
    # First, check if text already contains properly formatted list tags - if so, don't process
    # BUT: if the text is wrapped in <p> tags and contains list patterns, we should still process it
    # Only skip if there are actual <ul>/<ol>/<li> tags that are NOT inside <p> tags
    if '<ul>' in html_text or '<ol>' in html_text or '<li>' in html_text:
        # Check if lists are inside <p> tags (which means they're plain text that needs conversion)
        # Pattern: <p>...- ...</p> or <p>...1. ...</p>
        if re.search(r'<p[^>]*>.*?[-•*]\s+', html_text, re.DOTALL) or re.search(r'<p[^>]*>.*?\d+\.\s+', html_text, re.DOTALL):
            logger.info(f"[List Converter] Found list patterns inside <p> tags, will extract and convert")
            # Continue processing - don't return early
        elif re.search(r'<p[^>]*>.*?<[uo]l>', html_text, re.DOTALL):
            # Lists are inside <p> tags - need to extract them
            logger.info(f"[List Converter] Found list tags inside <p> tags, will extract and convert")
            # Continue processing
        else:
            # Lists are properly formatted (outside <p> tags)
            logger.debug(f"[List Converter] HTML already contains properly formatted list tags, skipping conversion")
            return html_text
    
    # Normalize line breaks - convert <br> tags to newlines for processing
    # Also handle <p> tags by converting them to newlines temporarily
    # BUT: Preserve HTML tags - don't strip them!
    text_for_processing = html_text
    text_for_processing = text_for_processing.replace('<br>', '\n').replace('<br/>', '\n').replace('<br />', '\n')
    # Remove closing </p> tags and convert opening <p> tags to newlines
    # This allows us to process multi-line content that was wrapped in <p> tags
    text_for_processing = re.sub(r'</p>\s*', '\n', text_for_processing)
    text_for_processing = re.sub(r'<p[^>]*>\s*', '\n', text_for_processing)
    
    # Split into lines
    lines = text_for_processing.split('\n')
    
    if len(lines) <= 1:
        # Single line or no content, no lists possible
        return html_text
    
    result_parts = []
    current_list_type = None  # 'ul' or 'ol'
    
    for line in lines:
        # Don't strip the line yet - we need to preserve HTML tags
        # Only strip for checking if empty
        line_stripped = line.strip()
        
        if not line_stripped:
            # Empty line - close current list if open
            if current_list_type is not None:
                result_parts.append(f'</{current_list_type}>')
                current_list_type = None
            continue
        
        # Check for unordered list item
        # Pattern should match: optional whitespace, optional HTML tags, bullet marker, content
        # Updated pattern to allow HTML tags before bullet marker
        unordered_match = re.match(r'^(\s*)(?:<[^>]+>)*\s*([-•*])\s+(.+)$', line)
        # Check for ordered list item  
        ordered_match = re.match(r'^(\s*)(?:<[^>]+>)*\s*(\d+)\.\s+(.+)$', line)
        
        if unordered_match:
            # Found unordered list item
            # Group 3 contains the content (after bullet marker)
            # Don't strip - preserve HTML tags and formatting
            content = unordered_match.group(3)
            
            # Close previous list if type changed
            if current_list_type == 'ol':
                result_parts.append('</ol>')
                current_list_type = None
            
            # Start unordered list if not already started
            if current_list_type != 'ul':
                if current_list_type is not None:
                    result_parts.append(f'</{current_list_type}>')
                result_parts.append('<ul>')
                current_list_type = 'ul'
            
            # Add list item (preserve any HTML formatting in content - don't strip!)
            result_parts.append(f'<li>{content}</li>')
            
        elif ordered_match:
            # Found ordered list item
            # Group 3 contains the content (after number)
            # Don't strip - preserve HTML tags and formatting
            content = ordered_match.group(3)
            
            # Close previous list if type changed
            if current_list_type == 'ul':
                result_parts.append('</ul>')
                current_list_type = None
            
            # Start ordered list if not already started
            if current_list_type != 'ol':
                if current_list_type is not None:
                    result_parts.append(f'</{current_list_type}>')
                result_parts.append('<ol>')
                current_list_type = 'ol'
            
            # Add list item (preserve any HTML formatting in content)
            result_parts.append(f'<li>{content}</li>')
            
        else:
            # Not a list item - regular text
            # Close any open list first
            if current_list_type is not None:
                result_parts.append(f'</{current_list_type}>')
                current_list_type = None
            
            # Add non-empty lines as paragraphs
            # Check if line already has HTML block tags (don't wrap again)
            # Use original line (not stripped) to preserve formatting
            if re.match(r'^\s*<(ul|ol|li|p|div|h[1-6])', line, re.IGNORECASE):
                result_parts.append(line)
            elif re.search(r'<[^>]+>', line):
                # Line contains HTML tags (like <b>, <i>, <a>, etc.) - preserve as-is, wrap in <p>
                result_parts.append(f'<p>{line}</p>')
            else:
                # Plain text - wrap in <p> tag
                result_parts.append(f'<p>{line_stripped}</p>')
    
    # Close any remaining open list
    if current_list_type is not None:
        result_parts.append(f'</{current_list_type}>')
    
    result = ''.join(result_parts)
    
    # If no lists were detected, return original HTML
    if '<ul>' not in result and '<ol>' not in result:
        logger.debug(f"[List Converter] No lists detected, returning original HTML")
        return html_text
    
    logger.info(f"[List Converter] Converted text to HTML lists: '{result[:150]}...'")
    return result


def _rgb_to_hex(color_value) -> Optional[str]:
    """
    Convert openpyxl color to hex string.
    
    Args:
        color_value: openpyxl color object (RGB, Theme, or Indexed)
    
    Returns:
        Hex color string (e.g., "#FF0000") or None
    """
    if color_value is None:
        return None
    
    try:
        # Handle RGB color
        if hasattr(color_value, 'rgb') and color_value.rgb:
            rgb = color_value.rgb
            # Remove alpha if present (first 2 chars)
            if len(rgb) == 8:
                rgb = rgb[2:]
            return f"#{rgb}"
        
        # Handle theme colors (convert to approximate RGB)
        if hasattr(color_value, 'theme') and color_value.theme is not None:
            # Theme colors are tricky - return None for now
            return None
        
        # Handle indexed colors
        if hasattr(color_value, 'indexed') and color_value.indexed is not None:
            # Common indexed colors mapping
            indexed_colors = {
                1: "#000000",  # Black
                2: "#FFFFFF",  # White
                3: "#FF0000",  # Red
                4: "#00FF00",  # Green
                5: "#0000FF",  # Blue
            }
            return indexed_colors.get(color_value.indexed)
    except Exception:
        pass
    
    return None


def _convert_excel_cell_to_html(cell: Cell, default_text: str = "", worksheet=None, cell_coord: str = None, excel_data: bytes = None) -> str:
    """
    Convert Excel cell formatting to HTML.
    
    Handles:
    - Bold, italic, underline
    - Font colors
    - Hyperlinks
    - Rich text runs (inline formatting)
    - Plain text (wraps in <p> tag)
    
    Args:
        cell: openpyxl Cell object
        default_text: Fallback text if cell is None or empty
        worksheet: openpyxl Worksheet object (for XML access)
        cell_coord: Cell coordinate string (e.g., "B2")
        excel_data: Original Excel file bytes (for fallback ZIP access)
    
    Returns:
        HTML string with formatting preserved
    """
    import logging
    logger = logging.getLogger(__name__)
    
    # Get cell coordinates for logging
    cell_coord = f"{cell.coordinate}" if cell else "None"
    
    if cell is None:
        logger.debug(f"[Excel HTML Converter] Cell is None, using default text: '{default_text[:50]}...'")
        return f"<p>{default_text}</p>" if default_text else ""
    
    # Helper function to process rich text runs
    def process_rich_text_runs(runs, source_name: str = "unknown"):
        """Process rich text runs and convert to HTML."""
        html_parts = []
        logger.debug(f"[Excel HTML Converter] Processing {len(runs)} rich text runs from {source_name}")
        
        for idx, run in enumerate(runs):
            run_info = {"index": idx, "type": type(run).__name__}
            
            if isinstance(run, str):
                logger.debug(f"[Excel HTML Converter] Run {idx}: Plain string '{run[:30]}...'")
                html_parts.append(run)
            elif isinstance(run, TextBlock):
                # TextBlock with formatting
                text = run.text if hasattr(run, 'text') else str(run)
                run_info["text"] = text[:30] if text else ""
                tags = []
                
                # Check formatting - TextBlock has font attribute
                if hasattr(run, 'font') and run.font:
                    font = run.font
                    run_info["has_font"] = True
                    run_info["font_type"] = type(font).__name__
                    
                    # Check if font is InlineFont or regular Font
                    if hasattr(font, 'bold') and font.bold:
                        tags.append('b')
                        run_info["bold"] = True
                    if hasattr(font, 'italic') and font.italic:
                        tags.append('i')
                        run_info["italic"] = True
                    if hasattr(font, 'underline') and font.underline:
                        tags.append('u')
                        run_info["underline"] = True
                    
                    # Handle color
                    if hasattr(font, 'color'):
                        color_hex = _rgb_to_hex(font.color)
                        if color_hex:
                            text = f'<span style="color: {color_hex}">{text}</span>'
                            run_info["color"] = color_hex
                else:
                    run_info["has_font"] = False
                    logger.debug(f"[Excel HTML Converter] Run {idx}: No font attribute on TextBlock")
                
                # Apply tags (bold, italic, underline) - innermost to outermost
                for tag in tags:
                    text = f"<{tag}>{text}</{tag}>"
                
                logger.debug(f"[Excel HTML Converter] Run {idx} (TextBlock) processed: {run_info}")
                html_parts.append(text)
            elif hasattr(run, 'text'):
                # RichText run with formatting (other types)
                text = run.text
                run_info["text"] = text[:30] if text else ""
                tags = []
                
                # Check formatting
                if hasattr(run, 'font') and run.font:
                    font = run.font
                    run_info["has_font"] = True
                    run_info["font_type"] = type(font).__name__
                    
                    if hasattr(font, 'bold') and font.bold:
                        tags.append('b')
                        run_info["bold"] = True
                    if hasattr(font, 'italic') and font.italic:
                        tags.append('i')
                        run_info["italic"] = True
                    if hasattr(font, 'underline') and font.underline:
                        tags.append('u')
                        run_info["underline"] = True
                    
                    # Handle color
                    if hasattr(font, 'color'):
                        color_hex = _rgb_to_hex(font.color)
                        if color_hex:
                            text = f'<span style="color: {color_hex}">{text}</span>'
                            run_info["color"] = color_hex
                else:
                    run_info["has_font"] = False
                    logger.debug(f"[Excel HTML Converter] Run {idx}: No font attribute")
                
                # Apply tags (bold, italic, underline) - innermost to outermost
                for tag in tags:
                    text = f"<{tag}>{text}</{tag}>"
                
                logger.debug(f"[Excel HTML Converter] Run {idx} processed: {run_info}")
                html_parts.append(text)
            else:
                logger.warning(f"[Excel HTML Converter] Run {idx}: Unknown type {type(run)}, attributes: {dir(run)}, converting to string")
                html_parts.append(str(run))
        
        result = "".join(html_parts)
        logger.debug(f"[Excel HTML Converter] Rich text processing result: '{result[:100]}...'")
        return result
    
    # CRITICAL: Check rich_text FIRST before accessing cell.value
    # Accessing cell.value might convert rich text to plain string
    # PRIORITY 1: Try to access cell's XML element directly for rich text
    # Excel stores inline formatting in <is> (inline string) with <r> (run) elements
    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Checking cell XML element for rich text FIRST...")
    
    # Try to access worksheet XML directly to find the cell's XML element
    cell_element = None
    ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    
    # Method 1: Try cell._element (might not exist)
    if hasattr(cell, '_element'):
        cell_element = cell._element
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found cell._element")
    
    # Method 2: Access worksheet's XML tree directly (_tree attribute)
    if cell_element is None and worksheet is not None:
        try:
            # Access worksheet's internal XML tree
            if hasattr(worksheet, '_tree'):
                tree = worksheet._tree
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found worksheet._tree, searching for cell...")
                # Find the cell element by coordinate in the XML tree
                # Search for <c r="B2"> elements
                cell_elements = tree.findall(f'.//{ns}c[@r="{cell_coord}"]')
                if cell_elements:
                    cell_element = cell_elements[0]
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found cell element in worksheet._tree!")
                else:
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Cell not found in worksheet._tree by coordinate")
            else:
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: worksheet._tree does not exist")
        except Exception as ws_err:
            logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error accessing worksheet._tree: {ws_err}")
    
    # Method 3: Access workbook archive directly to read worksheet XML
    if cell_element is None and worksheet is not None:
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Entering Method 3: Archive access")
        try:
            workbook = worksheet.parent
            if workbook is None:
                logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: worksheet.parent is None")
            else:
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: worksheet.parent type: {type(workbook).__name__}")
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: workbook attributes: {[attr for attr in dir(workbook) if not attr.startswith('__')][:10]}")
                
                # Try different ways to access the archive
                archive = None
                archive_source = None
                
                # Method 3a: Try workbook.archive
                if hasattr(workbook, 'archive'):
                    archive = workbook.archive
                    archive_source = "workbook.archive"
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found archive via workbook.archive, type: {type(archive).__name__}")
                
                # Method 3b: Try workbook._archive (private attribute)
                elif hasattr(workbook, '_archive'):
                    archive = workbook._archive
                    archive_source = "workbook._archive"
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found archive via workbook._archive, type: {type(archive).__name__}")
                
                # Method 3c: Try to get archive from workbook's file source
                elif hasattr(workbook, '_archive') or hasattr(workbook, 'read_only'):
                    # If workbook was loaded from file, try to reopen as ZIP
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: workbook.archive not found, checking workbook file source...")
                    # We'll handle this in the fallback below
                
                if archive is None:
                    logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: workbook.archive does not exist. Available attributes: {[a for a in dir(workbook) if 'arch' in a.lower() or 'zip' in a.lower()]}")
                    # Fallback: Try to access the original file bytes if available
                    if excel_data is not None:
                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Attempting direct ZIP access from excel_data ({len(excel_data)} bytes)...")
                        try:
                            import zipfile
                            from xml.etree import ElementTree as ET
                            
                            # Open Excel file as ZIP archive
                            with zipfile.ZipFile(BytesIO(excel_data), 'r') as zip_archive:
                                # Find worksheet files
                                worksheet_files = [f for f in zip_archive.namelist() if 'worksheets/sheet' in f and f.endswith('.xml')]
                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found {len(worksheet_files)} worksheet files in ZIP: {worksheet_files}")
                                
                                # Determine which worksheet file to use
                                # Try to match by worksheet title or use first active sheet
                                target_ws_file = None
                                if worksheet and hasattr(worksheet, 'title'):
                                    # Try to find by matching sheet name in workbook.xml
                                    try:
                                        workbook_xml = zip_archive.read('xl/workbook.xml')
                                        workbook_tree = ET.fromstring(workbook_xml)
                                        # Find sheet with matching name
                                        ns_wb = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
                                        sheets = workbook_tree.findall(f'.//{ns_wb}sheet')
                                        for idx, sheet_elem in enumerate(sheets):
                                            if sheet_elem.get('name') == worksheet.title:
                                                target_ws_file = worksheet_files[idx] if idx < len(worksheet_files) else None
                                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Matched worksheet '{worksheet.title}' to file: {target_ws_file}")
                                                break
                                    except Exception as wb_xml_err:
                                        logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error reading workbook.xml: {wb_xml_err}")
                                
                                # Fallback to first worksheet if no match
                                if not target_ws_file and worksheet_files:
                                    target_ws_file = worksheet_files[0]
                                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Using first worksheet file: {target_ws_file}")
                                
                                if target_ws_file:
                                    xml_content = zip_archive.read(target_ws_file)
                                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Read {len(xml_content)} bytes from {target_ws_file}")
                                    
                                    tree = ET.fromstring(xml_content)
                                    
                                    # Find the cell element by coordinate
                                    cell_elements = tree.findall(f'.//{ns}c[@r="{cell_coord}"]')
                                    if cell_elements:
                                        cell_element = cell_elements[0]
                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found cell element via direct ZIP access!")
                                    else:
                                        # Try searching all cells
                                        all_cells = tree.findall(f'.//{ns}c')
                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found {len(all_cells)} total cells in XML")
                                        for c_elem in all_cells:
                                            if c_elem.get('r') == cell_coord:
                                                cell_element = c_elem
                                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found cell by iterating through all cells (ZIP)!")
                                                break
                        except Exception as zip_err:
                            logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error in direct ZIP access: {type(zip_err).__name__}: {zip_err}", exc_info=True)
                    else:
                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: excel_data not provided, cannot use direct ZIP fallback")
                else:
                    # Get worksheet filename - openpyxl stores worksheets as xl/worksheets/sheet{N}.xml
                    # We need to find which sheet file corresponds to this worksheet
                    worksheet_index = None
                    try:
                        # Try to get worksheet index from workbook
                        worksheet_index = workbook.worksheets.index(worksheet) + 1
                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Worksheet index determined: {worksheet_index}")
                    except (ValueError, AttributeError) as idx_err:
                        logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error getting worksheet index via index(): {idx_err}")
                        # Fallback: try to match by title
                        try:
                            for idx, ws in enumerate(workbook.worksheets):
                                if ws == worksheet:
                                    worksheet_index = idx + 1
                                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Worksheet index determined via enumeration: {worksheet_index}")
                                    break
                        except Exception as enum_err:
                            logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error enumerating worksheets: {enum_err}")
                    
                    if worksheet_index:
                        ws_filename = f"xl/worksheets/sheet{worksheet_index}.xml"
                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Looking for worksheet XML: {ws_filename}")
                        
                        # List available files in archive for debugging
                        try:
                            archive_files = archive.namelist()
                            worksheet_files = [f for f in archive_files if 'worksheets' in f]
                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Archive contains {len(archive_files)} files, {len(worksheet_files)} worksheet files: {worksheet_files[:5]}")
                        except Exception as list_err:
                            logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error listing archive files: {list_err}")
                        
                        if ws_filename in archive.namelist():
                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found worksheet XML in archive: {ws_filename}")
                            # Read and parse the XML
                            from xml.etree import ElementTree as ET
                            xml_content = archive.read(ws_filename)
                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Read {len(xml_content)} bytes from worksheet XML")
                            
                            # Parse XML
                            tree = ET.fromstring(xml_content)
                            
                            # Find the cell element by coordinate
                            cell_elements = tree.findall(f'.//{ns}c[@r="{cell_coord}"]')
                            if cell_elements:
                                cell_element = cell_elements[0]
                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found cell element in archive XML!")
                            else:
                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Cell not found in archive XML by coordinate {cell_coord}")
                                # Try alternative: search all cells and match by coordinate
                                all_cells = tree.findall(f'.//{ns}c')
                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found {len(all_cells)} total cells in XML")
                                for c_elem in all_cells:
                                    if c_elem.get('r') == cell_coord:
                                        cell_element = c_elem
                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found cell by iterating through all cells!")
                                        break
                        else:
                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Worksheet XML file '{ws_filename}' not found in archive. Available worksheet files: {[f for f in archive.namelist() if 'worksheets' in f][:5]}")
                    else:
                        logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Could not determine worksheet index")
        except Exception as archive_err:
            logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error accessing workbook archive: {type(archive_err).__name__}: {archive_err}", exc_info=True)
    
    # Process XML if we found it
    if cell_element is not None:
        try:
            # Check for <is> (inline string) element which contains rich text
            is_elements = cell_element.findall(f'.//{ns}is')
            if is_elements:
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found {len(is_elements)} <is> (inline string) elements in XML")
                
                # Check if cell has hyperlink (for partial hyperlinks like "Visit our website")
                hyperlink_url = None
                if cell and hasattr(cell, 'hyperlink'):
                    try:
                        if cell.hyperlink:
                            hyperlink_url = cell.hyperlink.target if hasattr(cell.hyperlink, 'target') else str(cell.hyperlink)
                            if hyperlink_url:
                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found hyperlink in cell with inline string: {hyperlink_url}")
                    except Exception as hl_err:
                        logger.debug(f"[Excel HTML Converter] Cell {cell_coord}: Error checking hyperlink: {hl_err}")
                
                # Process <r> (run) elements within <is>
                html_parts = []
                for is_elem in is_elements:
                    runs = is_elem.findall(f'.//{ns}r')
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found {len(runs)} <r> (run) elements")
                    for run_idx, run_elem in enumerate(runs):
                        # Get text from <t> element
                        t_elem = run_elem.find(f'.//{ns}t')
                        if t_elem is not None:
                            run_text = t_elem.text or ""
                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: XML Run {run_idx}: text='{run_text[:30]}...'")
                            
                            # Check for <rPr> (run properties) which contains formatting
                            rpr_elem = run_elem.find(f'.//{ns}rPr')
                            tags = []
                            is_hyperlink_run = False
                            
                            if rpr_elem is not None:
                                # Check for bold
                                bold_elem = rpr_elem.find(f'.//{ns}b')
                                if bold_elem is not None:
                                    tags.append('b')
                                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: XML Run {run_idx}: Found bold formatting")
                                
                                # Check for italic
                                italic_elem = rpr_elem.find(f'.//{ns}i')
                                if italic_elem is not None:
                                    tags.append('i')
                                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: XML Run {run_idx}: Found italic formatting")
                                
                                # Check for underline
                                underline_elem = rpr_elem.find(f'.//{ns}u')
                                if underline_elem is not None:
                                    # If cell has hyperlink and this run is underlined, treat as hyperlink instead of underline
                                    if hyperlink_url:
                                        is_hyperlink_run = True
                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: XML Run {run_idx}: Underlined run is part of hyperlink (not plain underline)")
                                    else:
                                        tags.append('u')
                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: XML Run {run_idx}: Found underline formatting")
                                
                                # Check for color
                                color_elem = rpr_elem.find(f'.//{ns}color')
                                if color_elem is not None:
                                    rgb_attr = color_elem.get('rgb')
                                    if rgb_attr:
                                        color_hex = f"#{rgb_attr}" if not rgb_attr.startswith('#') else rgb_attr
                                        run_text = f'<span style="color: {color_hex}">{run_text}</span>'
                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: XML Run {run_idx}: Found color {color_hex}")
                            
                            # Apply formatting tags (bold, italic, but NOT underline if it's a hyperlink)
                            for tag in tags:
                                run_text = f"<{tag}>{run_text}</{tag}>"
                            
                            # Apply hyperlink if this run is part of a hyperlink
                            if is_hyperlink_run and hyperlink_url:
                                run_text = f'<a href="{hyperlink_url}">{run_text}</a>'
                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: XML Run {run_idx}: Applied hyperlink to run: {hyperlink_url}")
                            
                            html_parts.append(run_text)
                
                if html_parts:
                    html_result = "".join(html_parts)
                    final_html = f"<p>{html_result}</p>"
                    # Convert list patterns before returning
                    final_html = _convert_text_to_lists(final_html)
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: XML rich text converted to HTML: '{final_html[:100]}...'")
                    return final_html
                else:
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: XML <is> elements found but no runs processed")
            else:
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: No <is> (inline string) elements found in XML")
            
            # Check for shared string reference (<v t="s">)
            # Excel uses shared strings for cells with inline formatting
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Checking for shared string reference (<v t='s'>)...")
            v_elements = cell_element.findall(f'.//{ns}v')
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found {len(v_elements)} <v> elements in cell")
            
            # Also check direct children for <v> element
            direct_v_elements = [child for child in cell_element if child.tag.endswith('}v')]
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found {len(direct_v_elements)} direct <v> child elements")
            
            # Combine both searches
            all_v_elements = list(v_elements) + [v for v in direct_v_elements if v not in v_elements]
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Total <v> elements to check: {len(all_v_elements)}")
            
            # Log cell element structure for debugging
            cell_tag = cell_element.tag
            cell_children = [child.tag for child in cell_element]
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Cell element tag: {cell_tag}, children: {cell_children[:5]}")
            
            for v_idx, v_elem in enumerate(all_v_elements):
                v_type = v_elem.get('t')
                v_text = v_elem.text if v_elem.text else ""
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: <v> element {v_idx}: t='{v_type}', text='{v_text[:50]}...'")
                
                # Check if this is a shared string reference
                # Excel uses t="s" to indicate shared string, but sometimes the attribute is missing
                # If the value is numeric and sharedStrings.xml exists, treat it as shared string index
                is_shared_string = False
                if v_type == 's':  # Explicit shared string type
                    is_shared_string = True
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: <v> element {v_idx} is a shared string (t='s')!")
                elif v_text and v_text.strip().isdigit() and excel_data is not None:
                    # Check if sharedStrings.xml exists - if so, numeric value might be shared string index
                    try:
                        import zipfile
                        with zipfile.ZipFile(BytesIO(excel_data), 'r') as check_zip:
                            if 'xl/sharedStrings.xml' in check_zip.namelist():
                                is_shared_string = True
                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: <v> element {v_idx} appears to be shared string (numeric value '{v_text}', sharedStrings.xml exists)")
                    except:
                        pass
                
                if is_shared_string:
                    try:
                        shared_string_index = int(v_text.strip()) if v_text.strip() else None
                        if shared_string_index is not None:
                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found shared string reference: index={shared_string_index}")
                            
                            # Read shared strings XML from ZIP archive
                            if excel_data is not None:
                                try:
                                    import zipfile
                                    from xml.etree import ElementTree as ET
                                    
                                    with zipfile.ZipFile(BytesIO(excel_data), 'r') as zip_archive:
                                        # Check if sharedStrings.xml exists
                                        if 'xl/sharedStrings.xml' in zip_archive.namelist():
                                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Reading shared strings XML...")
                                            shared_strings_xml = zip_archive.read('xl/sharedStrings.xml')
                                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Read {len(shared_strings_xml)} bytes from sharedStrings.xml")
                                            
                                            # Parse shared strings XML
                                            sst_tree = ET.fromstring(shared_strings_xml)
                                            
                                            # Find all <si> (shared string item) elements
                                            si_elements = sst_tree.findall(f'.//{ns}si')
                                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found {len(si_elements)} shared string items")
                                            
                                            # Get the specific shared string by index
                                            if shared_string_index < len(si_elements):
                                                si_elem = si_elements[shared_string_index]
                                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found shared string item at index {shared_string_index}")
                                                
                                                # Process <r> (run) elements within the shared string
                                                runs = si_elem.findall(f'.//{ns}r')
                                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found {len(runs)} <r> (run) elements in shared string")
                                                
                                                if runs:
                                                    html_parts = []
                                                    for run_idx, run_elem in enumerate(runs):
                                                        # Get text from <t> element
                                                        t_elem = run_elem.find(f'.//{ns}t')
                                                        if t_elem is not None:
                                                            run_text = t_elem.text or ""
                                                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Shared String Run {run_idx}: text='{run_text[:30]}...'")
                                                            
                                                            # Check for <rPr> (run properties) which contains formatting
                                                            rpr_elem = run_elem.find(f'.//{ns}rPr')
                                                            tags = []
                                                            if rpr_elem is not None:
                                                                # Check for bold
                                                                bold_elem = rpr_elem.find(f'.//{ns}b')
                                                                if bold_elem is not None:
                                                                    tags.append('b')
                                                                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Shared String Run {run_idx}: Found bold formatting")
                                                                
                                                                # Check for italic
                                                                italic_elem = rpr_elem.find(f'.//{ns}i')
                                                                if italic_elem is not None:
                                                                    tags.append('i')
                                                                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Shared String Run {run_idx}: Found italic formatting")
                                                                
                                                                # Check for underline
                                                                underline_elem = rpr_elem.find(f'.//{ns}u')
                                                                if underline_elem is not None:
                                                                    tags.append('u')
                                                                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Shared String Run {run_idx}: Found underline formatting")
                                                                
                                                                # Check for color
                                                                color_elem = rpr_elem.find(f'.//{ns}color')
                                                                if color_elem is not None:
                                                                    rgb_attr = color_elem.get('rgb')
                                                                    if rgb_attr:
                                                                        color_hex = f"#{rgb_attr}" if not rgb_attr.startswith('#') else rgb_attr
                                                                        run_text = f'<span style="color: {color_hex}">{run_text}</span>'
                                                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Shared String Run {run_idx}: Found color {color_hex}")
                                                            
                                                            # Apply formatting tags
                                                            for tag in tags:
                                                                run_text = f"<{tag}>{run_text}</{tag}>"
                                                            
                                                            html_parts.append(run_text)
                                                    
                                                    if html_parts:
                                                        html_result = "".join(html_parts)
                                                        final_html = f"<p>{html_result}</p>"
                                                        # Convert list patterns before returning
                                                        final_html = _convert_text_to_lists(final_html)
                                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Shared string rich text converted to HTML: '{final_html[:100]}...'")
                                                        return final_html
                                                    else:
                                                        logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Shared string found but no runs processed")
                                                else:
                                                    # Shared string might have plain text without runs
                                                    # Check for direct <t> element
                                                    t_elem = si_elem.find(f'.//{ns}t')
                                                    if t_elem is not None:
                                                        plain_text = t_elem.text or ""
                                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Shared string has plain text (no runs): '{plain_text[:50]}...'")
                                                        
                                                        # Check for hyperlink FIRST (before applying other formatting)
                                                        # Hyperlinks should be converted to <a> tags, not <u> tags
                                                        hyperlink_url = None
                                                        if cell and hasattr(cell, 'hyperlink'):
                                                            try:
                                                                if cell.hyperlink:
                                                                    hyperlink_url = cell.hyperlink.target if hasattr(cell.hyperlink, 'target') else str(cell.hyperlink)
                                                                    if hyperlink_url:
                                                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found hyperlink in shared string cell: {hyperlink_url}")
                                                            except Exception as hl_err:
                                                                logger.debug(f"[Excel HTML Converter] Cell {cell_coord}: Error checking hyperlink: {hl_err}")
                                                        
                                                        # Apply cell-level formatting if available (for fully formatted cells)
                                                        # Check cell font properties for bold, italic, underline, color
                                                        html_result = plain_text
                                                        has_formatting = False
                                                        
                                                        if cell and hasattr(cell, 'font') and cell.font:
                                                            font = cell.font
                                                            font_info = {}
                                                            
                                                            if font.bold:
                                                                html_result = f"<b>{html_result}</b>"
                                                                has_formatting = True
                                                                font_info["bold"] = True
                                                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Applied cell-level bold formatting to shared string")
                                                            
                                                            if font.italic:
                                                                html_result = f"<i>{html_result}</i>"
                                                                has_formatting = True
                                                                font_info["italic"] = True
                                                            
                                                            # Only apply underline if there's NO hyperlink (hyperlinks are often underlined, but we use <a> tag instead)
                                                            if font.underline and not hyperlink_url:
                                                                html_result = f"<u>{html_result}</u>"
                                                                has_formatting = True
                                                                font_info["underline"] = True
                                                            
                                                            color_hex = _rgb_to_hex(font.color)
                                                            if color_hex:
                                                                html_result = f'<span style="color: {color_hex}">{html_result}</span>'
                                                                has_formatting = True
                                                                font_info["color"] = color_hex
                                                            
                                                            if font_info:
                                                                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Applied cell-level formatting to shared string: {font_info}")
                                                        
                                                        # Apply hyperlink if found (wraps all formatting)
                                                        if hyperlink_url:
                                                            html_result = f'<a href="{hyperlink_url}">{html_result}</a>'
                                                            has_formatting = True
                                                            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Applied hyperlink to shared string: {hyperlink_url}")
                                                        
                                                        # Wrap in <p> tag if no formatting, otherwise return as-is
                                                        if not has_formatting:
                                                            html_result = f"<p>{html_result}</p>"
                                                        
                                                        # Convert list patterns before returning
                                                        html_result = _convert_text_to_lists(html_result)
                                                        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Shared string with cell-level formatting: '{html_result[:100]}...'")
                                                        return html_result
                                            else:
                                                logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Shared string index {shared_string_index} out of range (max: {len(si_elements) - 1})")
                                        else:
                                            logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: sharedStrings.xml not found in ZIP archive")
                                except Exception as shared_str_err:
                                    logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error processing shared string: {type(shared_str_err).__name__}: {shared_str_err}", exc_info=True)
                            else:
                                logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: excel_data not available for shared string processing")
                    except (ValueError, TypeError) as idx_err:
                        logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error parsing shared string index: {idx_err}")
        except Exception as xml_err:
            logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error processing cell XML: {xml_err}", exc_info=True)
    else:
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Could not access cell XML element (tried cell._element, worksheet._tree, and workbook archive)")
    
    # PRIORITY 2: Check for rich text runs using cell.rich_text property
    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Checking cell.rich_text property...")
    try:
        rich_text_attr = cell.rich_text
        rich_text_len = len(rich_text_attr) if rich_text_attr else 0
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: cell.rich_text exists, length={rich_text_len}, type={type(rich_text_attr).__name__}")
        
        if rich_text_attr and len(rich_text_attr) > 0:
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found rich_text with {rich_text_len} runs - processing...")
            # Log details of each run
            for i, run in enumerate(rich_text_attr):
                run_type = type(run).__name__
                run_text = getattr(run, 'text', str(run))[:30] if hasattr(run, 'text') else str(run)[:30]
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Run {i}: type={run_type}, text='{run_text}...', has_font={hasattr(run, 'font')}")
                if hasattr(run, 'font') and run.font:
                    font = run.font
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Run {i} font: bold={getattr(font, 'bold', None)}, italic={getattr(font, 'italic', None)}, underline={getattr(font, 'underline', None)}")
            
            html_result = process_rich_text_runs(rich_text_attr, "cell.rich_text")
            if html_result:
                final_html = f"<p>{html_result}</p>"
                # Convert list patterns before returning
                final_html = _convert_text_to_lists(final_html)
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Rich text converted to HTML: '{final_html[:100]}...'")
                return final_html
            else:
                logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Rich text processing returned empty result")
        else:
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: cell.rich_text is empty or None (len={rich_text_len})")
    except AttributeError:
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: cell.rich_text property does not exist")
    except Exception as e:
        logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error accessing cell.rich_text: {e}")
    
    # PRIORITY 2: Check for rich text runs using cell.rich_text property
    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Checking cell.rich_text property...")
    try:
        rich_text_attr = cell.rich_text
        rich_text_len = len(rich_text_attr) if rich_text_attr else 0
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: cell.rich_text exists, length={rich_text_len}, type={type(rich_text_attr).__name__}")
        
        if rich_text_attr and len(rich_text_attr) > 0:
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found rich_text with {rich_text_len} runs - processing...")
            # Log details of each run
            for i, run in enumerate(rich_text_attr):
                run_type = type(run).__name__
                run_text = getattr(run, 'text', str(run))[:30] if hasattr(run, 'text') else str(run)[:30]
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Run {i}: type={run_type}, text='{run_text}...', has_font={hasattr(run, 'font')}")
                if hasattr(run, 'font') and run.font:
                    font = run.font
                    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Run {i} font: bold={getattr(font, 'bold', None)}, italic={getattr(font, 'italic', None)}, underline={getattr(font, 'underline', None)}")
            
            html_result = process_rich_text_runs(rich_text_attr, "cell.rich_text")
            if html_result:
                final_html = f"<p>{html_result}</p>"
                # Convert list patterns before returning
                final_html = _convert_text_to_lists(final_html)
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Rich text converted to HTML: '{final_html[:100]}...'")
                return final_html
            else:
                logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Rich text processing returned empty result")
        else:
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: cell.rich_text is empty or None (len={rich_text_len})")
    except AttributeError:
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: cell.rich_text property does not exist")
    except Exception as e:
        logger.warning(f"[Excel HTML Converter] Cell {cell_coord}: Error accessing cell.rich_text: {e}")
    
    # PRIORITY 3: Check cell._value (internal attribute) - might contain rich text
    # Check this BEFORE accessing cell.value to avoid conversion
    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Checking cell._value (internal) BEFORE accessing cell.value...")
    if hasattr(cell, '_value'):
        internal_value = cell._value
        internal_type = type(internal_value).__name__ if internal_value else "None"
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: cell._value type={internal_type}")
        
        if CellRichText and isinstance(internal_value, CellRichText):
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: cell._value is CellRichText - processing...")
            html_result = process_rich_text_runs(internal_value, "cell._value (CellRichText)")
            if html_result:
                final_html = f"<p>{html_result}</p>"
                # Convert list patterns before returning
                final_html = _convert_text_to_lists(final_html)
                logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Internal CellRichText converted to HTML: '{final_html[:100]}...'")
                return final_html
    
    # NOW get cell value (after checking rich_text to avoid conversion)
    cell_value = cell.value
    cell_value_type = type(cell_value).__name__
    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: value_type={cell_value_type}, value='{str(cell_value)[:50] if cell_value else 'None'}...'")
    
    if cell_value is None:
        logger.debug(f"[Excel HTML Converter] Cell {cell_coord}: value is None, returning empty")
        return ""
    
    # PRIORITY 3: Check if cell value is a CellRichText object (inline formatting)
    logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Checking if value is CellRichText...")
    if CellRichText and isinstance(cell_value, CellRichText):
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: value is CellRichText object - processing...")
        html_result = process_rich_text_runs(cell_value, "cell.value (CellRichText)")
        if html_result:
            final_html = f"<p>{html_result}</p>"
            # Convert list patterns before returning
            final_html = _convert_text_to_lists(final_html)
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: CellRichText converted to HTML: '{final_html[:100]}...'")
            return final_html
    else:
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: value is not CellRichText (type: {cell_value_type})")
    
    # Convert cell value to string for remaining checks
    cell_text = str(cell_value)
    logger.debug(f"[Excel HTML Converter] Cell {cell_coord}: Using plain text fallback: '{cell_text[:50]}...'")
    
    # PRIORITY 4: Check for hyperlink
    if cell.hyperlink and cell.hyperlink.target:
        url = cell.hyperlink.target
        display_text = cell.hyperlink.display or cell_text
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Found hyperlink: {url}")
        return f'<a href="{url}">{display_text}</a>'
    
    # PRIORITY 5: Check cell-level formatting (applies to entire cell)
    has_formatting = False
    html_result = cell_text
    
    if cell.font:
        font = cell.font
        font_info = {}
        
        # Check for bold, italic, underline
        if font.bold:
            html_result = f"<b>{html_result}</b>"
            has_formatting = True
            font_info["bold"] = True
        
        if font.italic:
            html_result = f"<i>{html_result}</i>"
            has_formatting = True
            font_info["italic"] = True
        
        if font.underline:
            html_result = f"<u>{html_result}</u>"
            has_formatting = True
            font_info["underline"] = True
        
        # Handle color
        color_hex = _rgb_to_hex(font.color)
        if color_hex:
            html_result = f'<span style="color: {color_hex}">{html_result}</span>'
            has_formatting = True
            font_info["color"] = color_hex
        
        if font_info:
            logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Applied cell-level formatting: {font_info}")
    else:
        logger.debug(f"[Excel HTML Converter] Cell {cell_coord}: No cell.font attribute")
    
    # Convert list patterns to HTML lists (before final <p> wrapping)
    html_result = _convert_text_to_lists(html_result)
    
    # Check if list conversion added list tags
    has_lists = '<ul>' in html_result or '<ol>' in html_result
    
    # If no formatting detected and no lists, wrap in <p> tag
    if not has_formatting and not has_lists:
        html_result = f"<p>{html_result}</p>"
        logger.debug(f"[Excel HTML Converter] Cell {cell_coord}: No formatting detected, wrapped in <p> tag")
    elif has_lists:
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Lists detected and converted: '{html_result[:100]}...'")
    else:
        logger.info(f"[Excel HTML Converter] Cell {cell_coord}: Final HTML with formatting: '{html_result[:100]}...'")
    
    return html_result


def _encode_answer_to_base64(answer: str) -> tuple[str, bool]:
    """
    Always encode answer to base64.
    Uses chunking strategy to handle very large content without truncation.

    Args:
        answer: The answer text to encode

    Returns:
        Tuple of (encoded_answer, was_encoded)
        - Always returns (base64_string, True)
    """
    # Always encode to base64
    answer_bytes = answer.encode('utf-8')
    base64_encoded = base64.b64encode(answer_bytes).decode('ascii')
    return base64_encoded, True


def _safe_base64_decode_to_bytes(s: str) -> bytes:
    """
    Safely decode a base64-like string to bytes.

    This helper sanitizes the input by removing whitespace and non-ASCII
    characters (which can cause UnicodeEncodeError when encoding to ASCII),
    fixes padding, and uses base64 decoding with validate=False so that
    stray non-base64 characters are ignored rather than raising.

    Args:
        s: Input string that may contain base64 text

    Returns:
        Decoded bytes
    """
    import re

    if not s:
        return b""

    # Remove whitespace (newlines, spaces) which may appear in exported base64
    stripped = re.sub(r"\s+", "", s)

    # Keep only ASCII characters (base64 is ASCII). This avoids UnicodeEncodeError
    ascii_only = ''.join(ch for ch in stripped if ord(ch) < 128)

    # Remove any characters that are clearly not part of base64 alphabet
    ascii_only = re.sub(r"[^A-Za-z0-9+/=]", '', ascii_only)

    # Fix padding to be multiple of 4
    missing_padding = len(ascii_only) % 4
    if missing_padding:
        ascii_only += '=' * (4 - missing_padding)

    # Use validate=False to be tolerant of stray characters (we already sanitized)
    return base64.b64decode(ascii_only, validate=False)


def _decode_answer_from_base64(answer: str, metadata: Any, source: str = "") -> str:
    """
    Decode answer from base64 if it was encoded.

    Args:
        answer: The answer text (may be base64 encoded)
        metadata: Metadata dict containing 'encoded' flag
        source: Source filename (e.g., 'Main_intents_en_base64.xlsx')

    Returns:
        Decoded answer string
    """
    meta_dict = _metadata_to_dict(metadata)

    # Check base64_encoded flag - handle both string "true" and boolean True
    base64_flag = meta_dict.get('base64_encoded', '')
    is_base64_flagged = (
        base64_flag == 'true' or
        base64_flag is True or
        str(base64_flag).lower() == 'true'
    )

    should_decode = (is_base64_flagged or 'base64' in source.lower())

    if should_decode:
        # Some datasets incorrectly mark answers as base64 even when they are plain text/HTML.
        # Decode only if the payload actually looks like base64; otherwise, leave as-is.
        import re
        stripped = re.sub(r"\s+", "", answer or "")
        looks_base64 = bool(stripped) and re.fullmatch(r"[A-Za-z0-9+/=]+", stripped) and len(stripped) >= 8

        if not looks_base64:
            return answer

        try:
            # Fix padding if needed (base64 strings should be multiple of 4)
            answer_fixed = stripped
            missing_padding = len(answer_fixed) % 4
            if missing_padding:
                answer_fixed = answer_fixed + '=' * (4 - missing_padding)

            answer_bytes = _safe_base64_decode_to_bytes(answer_fixed)

            # Try UTF-8 decode first, fallback to latin-1 if fails
            try:
                decoded = answer_bytes.decode('utf-8')
            except UnicodeDecodeError:
                # Try latin-1 (ISO-8859-1) which accepts all byte values
                decoded = answer_bytes.decode('latin-1', errors='ignore')
                logging.warning(f"Base64 answer decoded using latin-1 fallback")

            logging.debug(f"[Base64 Decode] Successfully decoded answer (len: {len(answer)} -> {len(decoded)})")
            return decoded
        except Exception as e:
            # Log the error for debugging
            logging.warning(f"[Base64 Decode] Failed to decode base64 answer: {type(e).__name__}: {str(e)[:100]}, metadata: {meta_dict}")
            # Return original answer if decode fails (not base64 or corrupt)
            return answer

    # Fallback: Try to detect if it's base64 by attempting to decode
    # Valid base64 should only contain A-Z, a-z, 0-9, +, /, and =
    if answer and len(answer) > 20:
        # Check if string looks like base64
        import re
        answer_stripped = answer.strip()

        # Check if it matches base64 pattern (allow whitespace within for multiline base64)
        answer_no_whitespace = answer_stripped.replace('\n', '').replace('\r', '').replace(' ', '')
        if re.match(r'^[A-Za-z0-9+/]+=*$', answer_no_whitespace) and len(answer_no_whitespace) > 20:
            try:
                # Fix padding if needed
                answer_fixed = answer_no_whitespace
                missing_padding = len(answer_fixed) % 4
                if missing_padding:
                    answer_fixed = answer_fixed + '=' * (4 - missing_padding)

                decoded_bytes = _safe_base64_decode_to_bytes(answer_fixed)

                # Try UTF-8 first, fallback to latin-1
                try:
                    decoded_str = decoded_bytes.decode('utf-8')
                except UnicodeDecodeError:
                    decoded_str = decoded_bytes.decode('latin-1', errors='ignore')

                # Check if decoded string looks like HTML (contains tags) or is significantly different
                if ('<' in decoded_str and '>' in decoded_str) or len(decoded_str) < len(answer) * 0.7:
                    logging.info(f"[Base64 Decode] Heuristic detection successful - decoded base64 answer without metadata flag")
                    return decoded_str
            except Exception as e:
                logging.debug(f"[Base64 Decode] Heuristic decode failed: {type(e).__name__}")
                pass

    logging.debug(f"[Base64 Decode] No decoding needed - returning original answer")
    return answer


def _chunk_base64_answer(base64_str: str, chunk_size: int = 20000) -> List[str]:
    """
    Split large base64 encoded answer into chunks if needed.
    Azure has a 25,000 char limit per answer field.

    Args:
        base64_str: Base64 encoded string
        chunk_size: Maximum size per chunk (default 20,000 to leave room for metadata)

    Returns:
        List of chunks
    """
    if len(base64_str) <= chunk_size:
        return [base64_str]

    # Split into chunks
    chunks = []
    for i in range(0, len(base64_str), chunk_size):
        chunks.append(base64_str[i:i + chunk_size])

    return chunks


def _reconstruct_chunked_answer(qnas: List[Dict], base_question: str) -> str:
    """
    Reconstruct chunked base64 answer from multiple QnA entries.

    Args:
        qnas: List of all QnA pairs
        base_question: The base question to find related chunks

    Returns:
        Reconstructed and decoded answer
    """
    # Find all chunks for this question (identified by metadata chunk_id)
    chunks = []

    for qna in qnas:
        metadata = _metadata_to_dict(qna.get('metadata', {}))
        if metadata.get('chunk_base') == base_question:
            chunk_index = int(metadata.get('chunk_index', 0))
            chunks.append((chunk_index, qna.get('answer', '')))

    if not chunks:
        return ""

    # Sort by chunk index and concatenate
    chunks.sort(key=lambda x: x[0])
    base64_str = ''.join(chunk[1] for chunk in chunks)

    # Decode from base64
    try:
        answer_bytes = _safe_base64_decode_to_bytes(base64_str)
        return answer_bytes.decode('utf-8')
    except Exception as e:
        logging.warning(f"Failed to reconstruct chunked answer: {e}")
        return base64_str


def query_kb(
    question: str,
    project_name: str,
    top: int = 3,
    timeout: float = 10.0,
    topic: Optional[str] = None,
    metadata: Optional[List[dict]] = None,
) -> Dict[str, Any]:
    """
    Query Azure Custom QnA; return response JSON or error payload.
    """
    try:
        print(f"\n[query_kb] Starting CQA query")
        print(f"[query_kb]   Project: {project_name}")
        print(f"[query_kb]   Question: '{question[:80]}...'")
        print(f"[query_kb]   Top: {top}, Timeout: {timeout}s")

        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key = os.getenv("AZURE_QNA_KEY", "")
        deployment = os.getenv("AZURE_QNA_DEPLOYMENT", "production")

        if not endpoint or not key:
            print(f"[query_kb] ❌ Missing credentials")
            return {"error": "Missing Azure QnA credentials"}
        if not project_name:
            print(f"[query_kb] ❌ Missing project_name")
            return {"error": "Missing project_name"}

        url = (
            f"{endpoint}/language/:query-knowledgebases"
            f"?projectName={project_name}&deploymentName={deployment}&api-version=2021-10-01"
        )
        print(f"[query_kb]   URL: {url[:100]}...")

        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
            "Accept-Encoding": "gzip",
        }

        payload: Dict[str, Any] = {"question": question, "top": int(top)}
        meta_items: List[dict] = list(metadata or [])
        if topic:
            meta_items.append({"key": "topic", "value": topic})
            print(f"[query_kb]   Topic filter: {topic}")
        if meta_items:
            payload["filters"] = {
                "metadataFilter": {
                    "logicalOperation": "AND",
                    "metadata": meta_items,
                }
            }

        print(f"[query_kb] Sending request...")
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        print(f"[query_kb] Response status: {resp.status_code}")

        # Log raw response for debugging
        print(f"[query_kb] Raw response body:")
        print(f"{resp.text}")
        print(f"[query_kb] ---End of raw response---")

        if resp.status_code == 200:
            result = resp.json()
            print(f"[query_kb] ✓ Got response with {len(result.get('answers', []))} answers")
            print(f"[query_kb] Full parsed JSON response:")
            import json
            print(json.dumps(result, indent=2, ensure_ascii=False))
            print(f"[query_kb] ---End of parsed response---")

            # Decode base64 answers if they were encoded
            if "answers" in result:
                for idx, answer_obj in enumerate(result["answers"], 1):
                    answer_text = answer_obj.get("answer", "")
                    answer_metadata = answer_obj.get("metadata", {})
                    answer_source = answer_obj.get("source", "")
                    confidence = answer_obj.get("confidenceScore", 0.0)

                    print(f"[query_kb]   Answer {idx}: id={answer_obj.get('id')}, confidence={confidence}, source={answer_source}")
                    print(f"[query_kb]   Answer text length: {len(answer_text)}")
                    print(f"[query_kb]   Metadata: {answer_metadata}")

                    # Decode if base64 encoded
                    decoded_answer = _decode_answer_from_base64(answer_text, answer_metadata, answer_source)
                    answer_obj["answer"] = decoded_answer

                    if decoded_answer != answer_text:
                        print(f"[query_kb]   ✓ Answer was decoded from base64")

            print(f"[query_kb] ✅ Returning result\n")
            return result

        if resp.status_code == 408:
            print(f"[query_kb] ❌ Request timeout")
            return {"error": f"Request timed out after {timeout} seconds"}

        print(f"[query_kb] ❌ Error status {resp.status_code}: {resp.text[:200]}")
        return {"error": f"Azure QnA returned status {resp.status_code}", "details": resp.text}

    except requests.Timeout:
        print(f"[query_kb] ❌ Request timeout exception")
        return {"error": f"Request timed out after {timeout} seconds"}
    except Exception as exc:
        print(f"[query_kb] ❌ Exception: {type(exc).__name__}: {exc}")
        import traceback
        print(f"[query_kb] Traceback: {traceback.format_exc()}")
        return {"error": f"Azure QnA query failed: {exc}"}


def _get_authoring_headers() -> Dict[str, str]:
    """Get headers for Azure QnA authoring API."""
    # Try AZURE_LANGUAGE_KEY first (used by upload script), then fallback to AZURE_QNA_KEY
    key = os.getenv("AZURE_LANGUAGE_KEY") or os.getenv("AZURE_QNA_KEY", "")
    return {
        "Ocp-Apim-Subscription-Key": key,
        "Content-Type": "application/json",
    }


def _get_authoring_url(project_name: str, path: str = "") -> str:
    """Build Azure QnA authoring API URL for CRUD operations."""
    endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
    if not endpoint:
        raise QnAError("Missing AZURE_QNA_ENDPOINT")

    # Authoring operations use: /language/query-knowledgebases/projects/{project}
    # This is the correct path for create, update, delete operations
    base_path = f"/language/query-knowledgebases/projects/{project_name}"
    return f"{endpoint}{base_path}{path}"


def list_qnas(project_name: str, source: Optional[str] = None, top: int = 100, skip: int = 0) -> Dict[str, Any]:
    """
    List all QnA pairs from Azure Custom QnA project.

    Args:
        project_name: Azure QnA project name
        source: Optional source filter
        top: Maximum number of results
        skip: Number of results to skip

    Returns:
        Dict with QnA pairs list (format: {"value": [...], "nextLink": ...})
    """
    import logging
    logger = logging.getLogger(__name__)

    try:
        # GET {endpoint}/language/query-knowledgebases/projects/{projectName}/qnas
        url = _get_authoring_url(project_name, "/qnas")
        headers = _get_authoring_headers()

        params = {"api-version": "2021-10-01"}
        if source:
            params["source"] = source
        if top:
            params["top"] = top
        if skip:
            params["skip"] = skip

        logger.info(f"[Azure QnA] Listing QnAs: GET {url}")
        logger.info(f"[Azure QnA] Params: {params}")

        # Retry logic for rate limiting (429 errors)
        max_retries = 3
        retry_delay = 1.0  # Start with 1 second as Azure suggests
        resp = None
        
        for attempt in range(max_retries + 1):
            if attempt > 0:
                logger.warning(f"[Azure QnA] Retry attempt {attempt}/{max_retries} after {retry_delay}s delay...")
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff: 1s, 2s, 4s
            
            resp = requests.get(url, headers=headers, params=params, timeout=10.0)
            logger.info(f"[Azure QnA] Response status: {resp.status_code}")
            
            # If successful or non-429 error, break retry loop
            if resp.status_code != 429:
                break
        
        if resp.status_code == 200:
            try:
                data = resp.json()
                # API returns {"value": [...QnA pairs...], "nextLink": "..."}
                if isinstance(data, dict) and "value" in data:
                    # Decode base64 answers in the QnA list
                    for qna_obj in data.get("value", []):
                        answer_text = qna_obj.get("answer", "")
                        answer_metadata = _metadata_to_dict(qna_obj.get("metadata", {}))
                        answer_source = qna_obj.get("source", "")

                        # Decode if base64 encoded
                        decoded_answer = _decode_answer_from_base64(answer_text, answer_metadata, answer_source)
                        qna_obj["answer"] = decoded_answer
                        qna_obj["metadata"] = answer_metadata

                    logger.info(f"[Azure QnA] Successfully retrieved {len(data['value'])} QnA pairs")
                    return data
                elif isinstance(data, list):
                    # Handle edge case where API returns array directly
                    # Decode base64 answers
                    for qna_obj in data:
                        answer_text = qna_obj.get("answer", "")
                        answer_metadata = _metadata_to_dict(qna_obj.get("metadata", {}))
                        answer_source = qna_obj.get("source", "")

                        decoded_answer = _decode_answer_from_base64(answer_text, answer_metadata, answer_source)
                        qna_obj["answer"] = decoded_answer
                        qna_obj["metadata"] = answer_metadata

                    return {"value": data, "nextLink": None}
                else:
                    logger.warning(f"[Azure QnA] Unexpected response format: {type(data)}")
                    return {"value": [], "nextLink": None}
            except ValueError as json_err:
                logger.error(f"[Azure QnA] JSON decode error: {json_err}")
                return {"error": f"Invalid JSON response: {json_err}", "details": resp.text[:500]}

        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] API error: status={resp.status_code}, response={error_text}")
        return {"error": f"Failed to list QnAs: {resp.status_code}", "details": error_text}
    except QnAError as qna_err:
        logger.error(f"[Azure QnA] QnAError: {qna_err}")
        return {"error": str(qna_err)}
    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"List QnAs failed: {type(exc).__name__}: {exc}"}


def update_qna(project_name: str, qna_id: str, questions: Optional[List[str]] = None, answer: Optional[str] = None, metadata: Optional[Dict] = None) -> Dict[str, Any]:
    """
    Update an existing QnA pair using Azure Custom QnA REST API.

    Args:
        project_name: Azure QnA project name
        qna_id: QnA pair ID (int or str)
        questions: List of question variations (optional)
        answer: Answer text (optional)
        metadata: Metadata dict (optional)

    Returns:
        Dict with operation status
    """
    import logging
    logger = logging.getLogger(__name__)

    start_time = time.time()
    logger.info(f"[Azure QnA] UPDATE API started: qna_id={qna_id}, project={project_name}")

    try:
        # Convert qna_id to int for comparison (Azure API uses integer IDs)
        try:
            qna_id_int = int(qna_id)
        except (ValueError, TypeError):
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: Invalid QnA ID")
            return {"error": f"Invalid QnA ID: {qna_id}. ID must be a number."}

        # Fetch existing QnA from Azure
        logger.info(f"[Azure QnA] Fetching QnA {qna_id_int} for update")
        list_result = list_qnas(project_name, top=10000, skip=0)

        if "error" in list_result:
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: Failed to fetch QnA")
            return {"error": f"Failed to fetch QnA for update: {list_result['error']}"}

        all_qnas = list_result.get("value", [])

        # Find the QnA by ID
        existing_qna = None
        for qna in all_qnas:
            if qna.get("id") == qna_id_int:
                existing_qna = qna
                logger.info(f"[Azure QnA] Found QnA: id={qna_id_int}")
                break

        if not existing_qna:
            elapsed_time = time.time() - start_time
            logger.error(f"[Azure QnA] QnA with id {qna_id_int} not found in project {project_name}")
            logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: QnA not found")
            return {"error": f"QnA with id {qna_id_int} not found in project {project_name}"}

        # Build update payload using JSON Patch format
        # PATCH {endpoint}/language/query-knowledgebases/projects/{project}/qnas?api-version=2021-10-01
        # Request body: [{"op": "replace", "value": {...}}]

        # Get the answer to use (new or existing)
        final_answer = answer if answer is not None else existing_qna.get("answer")
        
        # Add hardcoded prefix to answer if updating
        if answer is not None:
            final_answer = _add_answer_prefix(final_answer)
        
        existing_metadata = _metadata_to_dict(existing_qna.get("metadata", {}))
        # Normalize incoming metadata to dict format (handles both dict and list formats)
        incoming_metadata = _metadata_to_dict(metadata) if metadata is not None else {}
        # Merge: incoming metadata overrides existing metadata
        final_metadata = existing_metadata.copy()
        final_metadata.update(incoming_metadata)
        
        # Filter out system metadata keys that Azure rejects:
        # - system_metadata_* (Azure rejects these)
        # - lastModified/lastmodified (internal timestamp, not for filtering) - case-insensitive
        # - base64_encoded (internal flag, not for filtering)
        # Azure QnA metadata is ONLY for search/filtering, not for internal logic
        filtered_metadata = {
            k: v for k, v in final_metadata.items() 
            if not k.startswith('system_metadata_') 
            and k.lower() not in ['lastmodified', 'base64_encoded']
        }
        
        # Log if any system metadata was filtered out
        filtered_keys = set(final_metadata.keys()) - set(filtered_metadata.keys())
        if filtered_keys:
            logger.debug(f"[Azure QnA] Filtered out system metadata keys: {filtered_keys}")
        
        final_metadata = filtered_metadata
        
        # Truncate all metadata values to 500 characters (Azure QnA limit)
        truncated_metadata = {}
        for key, value in final_metadata.items():
            truncated_metadata[key] = _truncate_metadata_value(_sanitize_metadata_value(str(value)), max_length=500)
        final_metadata = truncated_metadata

        # Encode answer to base64 if it contains HTML/tables
        # Note: We don't store base64_encoded flag in metadata (Azure rejects it)
        if answer is not None:
            encoded_answer, was_encoded = _encode_answer_to_base64(final_answer)
            if was_encoded:
                final_answer = encoded_answer
                logger.info(f"[Azure QnA] Answer contains HTML/tables, encoded to base64")

        # Normalize metadata to list format
        normalized_metadata = _normalize_metadata_for_authoring(final_metadata)

        updated_qna = {
            "id": qna_id_int,
            "answer": final_answer,
            "source": existing_qna.get("source", ""),
            "questions": questions if questions is not None else existing_qna.get("questions", []),
        }
        # Only include metadata if there are user-provided metadata entries
        if normalized_metadata:
            updated_qna["metadata"] = normalized_metadata

        # Note: Do not include dialog field in updates - Azure API may reject it
        # Dialog is managed separately by Azure and should not be included in PATCH updates

        payload = [
            {
                "op": "replace",
                "value": updated_qna
            }
        ]

        url = _get_authoring_url(project_name, "/qnas")
        headers = _get_authoring_headers()
        params = {"api-version": "2021-10-01"}

        logger.info(f"[Azure QnA] Updating QnA: PATCH {url}")
        logger.info(f"[Azure QnA] Payload: {payload}")

        resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=10.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code in (200, 202):
            elapsed_time = time.time() - start_time
            # Check for operation-location header
            operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

            if operation_location:
                logger.info(f"[Azure QnA] Async update operation started: {operation_location}")
                # Wait for operation to complete
                result = _wait_for_operation(project_name, operation_location)
                elapsed_time = time.time() - start_time
                logger.info(f"[Azure QnA] UPDATE API completed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
                return result
            else:
                # Sync operation
                logger.info(f"[Azure QnA] UPDATE API completed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
                return {"ok": True, "status": "updated"}

        elapsed_time = time.time() - start_time
        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Update failed: status={resp.status_code}, response={error_text}")
        logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
        return {"error": f"Failed to update QnA: {resp.status_code}", "details": error_text}
    except requests.exceptions.RequestException as req_err:
        elapsed_time = time.time() - start_time
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: qna_id={qna_id}, project={project_name}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        elapsed_time = time.time() - start_time
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: qna_id={qna_id}, project={project_name}")
        return {"error": f"Update QnA failed: {type(exc).__name__}: {exc}"}


def delete_qna(project_name: str, qna_id: str) -> Dict[str, Any]:
    """
    Delete a QnA pair using Azure Custom QnA REST API.

    Args:
        project_name: Azure QnA project name
        qna_id: QnA pair ID (int or str)

    Returns:
        Dict with operation status
    """
    import logging
    logger = logging.getLogger(__name__)

    start_time = time.time()
    logger.info(f"[Azure QnA] DELETE API started: qna_id={qna_id}, project={project_name}")

    try:
        # Convert qna_id to int (Azure API uses integer IDs)
        try:
            qna_id_int = int(qna_id)
        except (ValueError, TypeError):
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: Invalid QnA ID")
            return {"error": f"Invalid QnA ID: {qna_id}. ID must be a number."}

        # Fetch existing QnA from Azure
        logger.info(f"[Azure QnA] Fetching QnA {qna_id_int} for deletion")
        list_result = list_qnas(project_name, top=10000, skip=0)

        if "error" in list_result:
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: Failed to fetch QnA")
            return {"error": f"Failed to fetch QnA for deletion: {list_result['error']}"}

        all_qnas = list_result.get("value", [])

        # Find the QnA by ID
        existing_qna = None
        for qna in all_qnas:
            if qna.get("id") == qna_id_int:
                existing_qna = qna
                break

        if not existing_qna:
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: QnA not found")
            return {"error": f"QnA with id {qna_id_int} not found in project {project_name}"}

        payload = [
            {
                "op": "delete",
                "value": {
                    "id": qna_id_int,
                    "source": existing_qna.get("source", "")
                }
            }
        ]

        url = _get_authoring_url(project_name, "/qnas")
        headers = _get_authoring_headers()
        params = {"api-version": "2021-10-01"}

        logger.info(f"[Azure QnA] Deleting QnA: PATCH {url}")
        logger.info(f"[Azure QnA] Payload: {payload}")

        resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=10.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code in (200, 202, 204):
            elapsed_time = time.time() - start_time
            # Check for operation-location header
            operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

            if operation_location:
                logger.info(f"[Azure QnA] Async delete operation started: {operation_location}")
                # Wait for operation to complete
                result = _wait_for_operation(project_name, operation_location)
                elapsed_time = time.time() - start_time
                logger.info(f"[Azure QnA] DELETE API completed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
                return result
            else:
                logger.info(f"[Azure QnA] DELETE API completed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
                return {"ok": True, "status": "deleted"}

        elapsed_time = time.time() - start_time
        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Delete failed: status={resp.status_code}, response={error_text}")
        logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
        return {"error": f"Failed to delete QnA: {resp.status_code}", "details": error_text}
    except requests.exceptions.RequestException as req_err:
        elapsed_time = time.time() - start_time
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: qna_id={qna_id}, project={project_name}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        elapsed_time = time.time() - start_time
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: qna_id={qna_id}, project={project_name}")
        return {"error": f"Delete QnA failed: {type(exc).__name__}: {exc}"}


def add_qna(
    project_name: str,
    questions: List[str],
    answer: str,
    source: str = "Editorial",
    metadata: Optional[Dict] = None
) -> Dict[str, Any]:
    """
    Add a new QnA pair to Azure Custom QnA project.
    Automatically encodes HTML/table content to base64 and chunks if needed.

    Args:
        project_name: Azure QnA project name
        questions: List of question variations (at least 1 required)
        answer: Answer text (no length limit - will be base64 encoded and chunked)
        source: Source name for the QnA (default: "Editorial")
        metadata: Optional metadata dict

    Returns:
        Dict with operation status

    Example:
        >>> result = add_qna(
        ...     project_name="HRtest",
        ...     questions=["What is the leave policy?"],
        ...     answer="<table><tr><td>Policy</td></tr></table>",
        ...     source="HR_Policy"
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)

    start_time = time.time()
    logger.info(f"[Azure QnA] ADD API started: project={project_name}, questions_count={len(questions) if questions else 0}")

    try:
        # Validate inputs
        if not questions or not isinstance(questions, list) or len(questions) == 0:
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: Missing questions")
            return {"error": "At least one question is required"}

        if not answer or not isinstance(answer, str):
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: Missing or invalid answer")
            return {"error": "Answer is required and must be a string"}

        # Check for duplicate questions before adding
        logger.info(f"[Azure QnA] Checking for duplicate questions...")
        question_map = _build_question_to_qna_map(project_name)
        
        duplicate_questions = []
        for question in questions:
            if question:
                normalized = question.lower().strip()
                if normalized in question_map:
                    existing_qna = question_map[normalized]
                    existing_id = existing_qna.get("id", "Unknown")
                    duplicate_questions.append({
                        "question": question,
                        "existing_qna_id": existing_id
                    })
        
        if duplicate_questions:
            error_msg = "Duplicate question already exists in qna"
            elapsed_time = time.time() - start_time
            logger.warning(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: {error_msg}")
            return {
                "error": error_msg,
                "duplicate_questions": duplicate_questions
            }

        # Add hardcoded prefix to answer
        answer = _add_answer_prefix(answer)

        # Truncate questions to 1,000 chars
        truncated_questions = []
        for q in questions:
            if len(q) > 1000:
                logger.warning(f"[Azure QnA] Question too long ({len(q)} chars), truncating to 1,000")
                truncated_questions.append(q[:1000])
            else:
                truncated_questions.append(q)

        # Encode answer to base64 if it contains HTML/tables
        encoded_answer, was_encoded = _encode_answer_to_base64(answer)

        # Normalize incoming metadata to dict format (handles both dict and list formats)
        incoming_metadata = _metadata_to_dict(metadata) if metadata is not None else {}
        
        # Filter out system metadata keys that Azure rejects:
        # - system_metadata_* (Azure rejects these)
        # - lastModified/lastmodified (internal timestamp, not for filtering) - case-insensitive
        # - base64_encoded (internal flag, not for filtering)
        # Azure QnA metadata is ONLY for search/filtering, not for internal logic
        filtered_metadata = {
            k: v for k, v in incoming_metadata.items() 
            if not k.startswith('system_metadata_') 
            and k.lower() not in ['lastmodified', 'base64_encoded']
        }
        
        # Log if any system metadata was filtered out
        filtered_keys = set(incoming_metadata.keys()) - set(filtered_metadata.keys())
        if filtered_keys:
            logger.debug(f"[Azure QnA] Filtered out system metadata keys: {filtered_keys}")
        
        # Truncate and sanitize all metadata values to 500 characters (Azure QnA limit)
        # Filter out empty values (Azure may reject them)
        truncated_metadata = {}
        for key, value in filtered_metadata.items():
            if value is None:
                continue
            processed_value = _truncate_metadata_value(_sanitize_metadata_value(str(value)), max_length=500)
            # Only include non-empty values
            if processed_value and processed_value.strip():
                truncated_metadata[key] = processed_value
        metadata = truncated_metadata

        if was_encoded:
            logger.info(f"[Azure QnA] Answer contains HTML/tables, encoded to base64 ({len(encoded_answer)} chars)")

        # Normalize metadata to list format
        normalized_metadata = _normalize_metadata_for_authoring(metadata)

        # Check if we need to chunk the answer
        chunks = _chunk_base64_answer(encoded_answer, chunk_size=20000)

        if len(chunks) == 1:
            # Single QnA - no chunking needed
            qna_payload = {
                "questions": truncated_questions,
                "answer": encoded_answer,
                "source": source,
            }
            # Only include metadata if there are user-provided metadata entries
            if normalized_metadata:
                qna_payload["metadata"] = normalized_metadata

            payload = [{"op": "add", "value": qna_payload}]

            url = _get_authoring_url(project_name, "/qnas")
            headers = _get_authoring_headers()
            params = {"api-version": "2021-10-01"}

            logger.info(f"[Azure QnA] Adding QnA: {len(truncated_questions)} questions, answer: {len(encoded_answer)} chars")
            logger.info(f"[Azure QnA] Payload: {payload}")
            logger.info(f"[Azure QnA] Metadata in payload: {normalized_metadata}")

            resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=10.0)
            logger.info(f"[Azure QnA] Response status: {resp.status_code}")

            if resp.status_code in (200, 202):
                elapsed_time = time.time() - start_time
                operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

                if operation_location:
                    # Wait briefly for async operation (8 seconds max) to reduce race conditions
                    # If it takes longer, operation will complete in background
                    logger.info(f"[Azure QnA] QnA add operation started (async), waiting up to 8s...")
                    wait_result = _wait_for_operation(project_name, operation_location, max_wait=8)
                    
                    if "error" in wait_result:
                        # If timeout, still return success - operation will complete in background
                        # This prevents race conditions for most cases while keeping API responsive
                        elapsed_time = time.time() - start_time
                        if "timeout" in wait_result.get("error", "").lower():
                            logger.warning(f"[Azure QnA] Add operation still processing (timeout after 8s), will complete in background")
                        else:
                            logger.warning(f"[Azure QnA] Add operation check failed, but operation may still succeed: {wait_result.get('error')}")
                        
                        logger.info(f"[Azure QnA] ADD API completed in {elapsed_time:.3f}s: project={project_name}, async=True")
                        return {
                            "ok": True,
                            "status": "added",
                            "async": True,
                            "operation_location": operation_location,
                            "warning": "Operation is processing in background"
                        }
                    
                    elapsed_time = time.time() - start_time
                    logger.info(f"[Azure QnA] QnA add operation completed successfully")
                    logger.info(f"[Azure QnA] ADD API completed in {elapsed_time:.3f}s: project={project_name}, async=True")
                    return {
                        "ok": True,
                        "status": "added",
                        "async": True,
                        "operation_location": operation_location
                    }
                else:
                    logger.info(f"[Azure QnA] QnA added successfully (sync)")
                    logger.info(f"[Azure QnA] ADD API completed in {elapsed_time:.3f}s: project={project_name}, async=False")
                    return {"ok": True, "status": "added"}

            elapsed_time = time.time() - start_time
            error_text = resp.text[:1000] if resp.text else "No error details"
            logger.error(f"[Azure QnA] Add failed: {resp.status_code}, response={error_text}")
            logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: project={project_name}, status={resp.status_code}")
            return {"error": f"Failed to add QnA: {resp.status_code}", "details": error_text}

        else:
            # Multiple chunks needed
            logger.info(f"[Azure QnA] Answer too large ({len(encoded_answer)} chars), splitting into {len(chunks)} chunks")

            base_question = truncated_questions[0]
            url = _get_authoring_url(project_name, "/qnas")
            headers = _get_authoring_headers()
            params = {"api-version": "2021-10-01"}

            # Add each chunk as a separate QnA
            for chunk_index, chunk in enumerate(chunks):
                chunk_metadata = metadata.copy()
                chunk_metadata['chunk_index'] = str(chunk_index)
                chunk_metadata['chunk_total'] = str(len(chunks))
                chunk_metadata['chunk_base'] = base_question
                
                # Truncate all metadata values to 500 characters (Azure QnA limit)
                # This ensures chunk_metadata values don't exceed the limit
                truncated_chunk_metadata = {}
                for key, value in chunk_metadata.items():
                    truncated_chunk_metadata[key] = _truncate_metadata_value(value, max_length=500)
                chunk_metadata = truncated_chunk_metadata

                # For chunks after the first, append chunk number to question
                if chunk_index == 0:
                    chunk_questions = truncated_questions
                else:
                    chunk_questions = [f"{base_question} [part {chunk_index + 1}]"]

                qna_payload = {
                    "questions": chunk_questions,
                    "answer": chunk,
                    "source": source,
                    "metadata": _normalize_metadata_for_authoring(chunk_metadata),
                }

                payload = [{"op": "add", "value": qna_payload}]

                logger.info(f"[Azure QnA] Adding chunk {chunk_index + 1}/{len(chunks)}")

                resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=10.0)

                if resp.status_code not in (200, 202):
                    elapsed_time = time.time() - start_time
                    error_text = resp.text[:1000] if resp.text else "No error details"
                    logger.error(f"[Azure QnA] Chunk {chunk_index + 1} failed: {resp.status_code}")
                    logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: project={project_name}, chunk={chunk_index + 1}")
                    return {"error": f"Failed to add chunk {chunk_index + 1}: {resp.status_code}", "details": error_text}

                operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

                # Don't wait - continue to next chunk immediately
                if operation_location:
                    logger.info(f"[Azure QnA] Chunk {chunk_index + 1} operation started (async)")

            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] All {len(chunks)} chunks submitted successfully")
            logger.info(f"[Azure QnA] ADD API completed in {elapsed_time:.3f}s: project={project_name}, chunks={len(chunks)}, async=True")
            return {"ok": True, "status": "added", "chunks": len(chunks), "async": True}

    except requests.exceptions.RequestException as req_err:
        elapsed_time = time.time() - start_time
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: project={project_name}, exception=RequestException")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        elapsed_time = time.time() - start_time
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: project={project_name}, exception={type(exc).__name__}")
        return {"error": f"Add QnA failed: {type(exc).__name__}: {exc}"}


def _wait_for_operation(project_name: str, operation_url: str, max_wait: int = 60) -> Dict[str, Any]:
    """
    Wait for async operation to complete.

    Args:
        project_name: Azure QnA project name
        operation_url: Full operation-location URL from async response
        max_wait: Maximum seconds to wait

    Returns:
        Dict with operation result
    """
    import logging
    logger = logging.getLogger(__name__)

    headers = _get_authoring_headers()

    start_time = time.time()
    # Use shorter polling interval initially, then increase
    poll_interval = 1  # Start with 1 second
    last_status = None
    
    while time.time() - start_time < max_wait:
        resp = requests.get(operation_url, headers=headers, timeout=6.0)

        if resp.status_code == 200:
            result = resp.json()
            status = result.get("status", "").lower()

            # Only log status changes to reduce log noise
            if status != last_status:
                logger.info(f"[Azure QnA] Operation status: {status}")
                last_status = status

            if status == "succeeded":
                return {"ok": True, "status": "succeeded", "result": result}
            elif status in ("failed", "cancelled"):
                return {"error": f"Operation {status}", "details": result.get("errors", [])}
            elif status in ("notstarted", "running"):
                # Still processing, wait and retry with adaptive interval
                time.sleep(poll_interval)
                # Increase interval slightly over time (max 3 seconds)
                poll_interval = min(poll_interval + 0.5, 3)
            else:
                # Unknown status
                logger.warning(f"[Azure QnA] Unknown operation status: {status}")
                time.sleep(poll_interval)
        else:
            logger.error(f"[Azure QnA] Failed to check operation status: {resp.status_code}")
            return {"error": f"Failed to check operation status: {resp.status_code}"}

    return {"error": "Operation timeout", "details": f"Operation did not complete within {max_wait} seconds"}


def create_project(
    project_name: str,
    language: str = "en",
    description: Optional[str] = None,
    multilingualResource: bool = False,
    settings: Optional[Dict] = None
) -> Dict[str, Any]:
    """
    Create a new Azure Custom Question Answering project.

    Args:
        project_name: Unique project name
        language: Language code (e.g., "en", "es", "fr")
        description: Optional project description
        multilingualResource: Enable multilingual support
        settings: Optional project settings dict with:
            - defaultAnswer: Default answer when no match found

    Returns:
        Dict with creation status

    Example:
        >>> result = create_project(
        ...     project_name="HRTest",
        ...     language="en",
        ...     description="HR Knowledge Base",
        ...     settings={"defaultAnswer": "I don't have an answer for that."}
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)

    try:
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key = os.getenv("AZURE_LANGUAGE_KEY") or os.getenv("AZURE_QNA_KEY", "")

        if not endpoint or not key:
            return {"error": "Missing AZURE_QNA_ENDPOINT or AZURE_LANGUAGE_KEY/AZURE_QNA_KEY"}

        # PUT {endpoint}/language/query-knowledgebases/projects/{projectName}?api-version=2021-10-01
        url = f"{endpoint}/language/query-knowledgebases/projects/{project_name}"
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
        }
        params = {"api-version": "2021-10-01"}

        # Build project configuration
        project_config: Dict[str, Any] = {
            "language": language,
            "multilingualResource": multilingualResource,
        }

        if description:
            project_config["description"] = description

        if settings:
            project_config["settings"] = settings
        else:
            project_config["settings"] = {
                "defaultAnswer": "No answer found for your question."
            }

        logger.info(f"[Azure QnA] Creating project: {project_name}")
        logger.info(f"[Azure QnA] Config: {project_config}")

        resp = requests.put(url, headers=headers, json=project_config, params=params, timeout=10.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code in (200, 201):
            logger.info(f"[Azure QnA] Project created successfully: {project_name}")
            return {"ok": True, "status": "created", "project_name": project_name}

        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Create project failed: {resp.status_code}, response={error_text}")
        return {"error": f"Failed to create project: {resp.status_code}", "details": error_text}

    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"Create project failed: {type(exc).__name__}: {exc}"}


def deploy_project(
    project_name: str,
    deployment_name: str = "production"
) -> Dict[str, Any]:
    """
    Deploy a Custom Question Answering project to production or a named deployment.

    This moves the project from the test index to the specified deployment index
    in Azure Search, making it available for querying via the runtime API.

    Args:
        project_name: Azure QnA project name
        deployment_name: Deployment slot name (default: "production")

    Returns:
        Dict with deployment status

    Example:
        >>> result = deploy_project(
        ...     project_name="HRTest",
        ...     deployment_name="production"
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)

    try:
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key = os.getenv("AZURE_LANGUAGE_KEY") or os.getenv("AZURE_QNA_KEY", "")

        if not endpoint or not key:
            return {"error": "Missing AZURE_QNA_ENDPOINT or AZURE_LANGUAGE_KEY/AZURE_QNA_KEY"}

        # PUT {endpoint}/language/query-knowledgebases/projects/{projectName}/deployments/{deploymentName}?api-version=2021-10-01
        url = f"{endpoint}/language/query-knowledgebases/projects/{project_name}/deployments/{deployment_name}"
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
        }
        params = {"api-version": "2021-10-01"}

        logger.info(f"[Azure QnA] Deploying project '{project_name}' to '{deployment_name}'")

        resp = requests.put(url, headers=headers, params=params, timeout=10.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code in (200, 201, 202):
            # Check for operation-location header for async deployment
            operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

            if operation_location:
                # Wait for deployment to complete
                logger.info(f"[Azure QnA] Async deployment started, waiting for completion...")
                wait_result = _wait_for_operation(project_name, operation_location, max_wait=600)  # 10 minutes max
                if "error" in wait_result:
                    error_msg = wait_result.get("error", "Unknown error")
                    logger.error(f"[Azure QnA] Deployment operation failed: {error_msg}")
                    return {
                        "error": f"Deployment operation failed: {error_msg}",
                        "details": wait_result.get("details", "")
                    }
                else:
                    logger.info(f"[Azure QnA] Project deployed successfully to '{deployment_name}' (async completed)")
                    return {
                        "ok": True,
                        "status": "deployed",
                        "async": True,
                        "deployment_name": deployment_name,
                        "operation_location": operation_location
                    }
            else:
                # Sync deployment completed
                logger.info(f"[Azure QnA] Project deployed successfully to '{deployment_name}' (sync)")
                return {"ok": True, "status": "deployed", "deployment_name": deployment_name}

        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Deploy failed: {resp.status_code}, response={error_text}")
        return {"error": f"Failed to deploy project: {resp.status_code}", "details": error_text}

    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"Deploy project failed: {type(exc).__name__}: {exc}"}


def get_project_details(project_name: str) -> Dict[str, Any]:
    """
    Get details of an Azure Custom Question Answering project.

    Args:
        project_name: Azure QnA project name

    Returns:
        Dict with project details or error

    Example:
        >>> result = get_project_details("HRTest")
        >>> print(result)
    """
    import logging
    logger = logging.getLogger(__name__)

    try:
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key = os.getenv("AZURE_LANGUAGE_KEY") or os.getenv("AZURE_QNA_KEY", "")

        if not endpoint or not key:
            return {"error": "Missing AZURE_QNA_ENDPOINT or AZURE_LANGUAGE_KEY/AZURE_QNA_KEY"}

        # GET {endpoint}/language/query-knowledgebases/projects/{projectName}?api-version=2021-10-01
        url = f"{endpoint}/language/query-knowledgebases/projects/{project_name}"
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
        }
        params = {"api-version": "2021-10-01"}

        logger.info(f"[Azure QnA] Getting project details: {project_name}")

        resp = requests.get(url, headers=headers, params=params, timeout=10.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code == 200:
            project_info = resp.json()
            logger.info(f"[Azure QnA] Project details retrieved successfully")
            return {"ok": True, "project": project_info}

        if resp.status_code == 404:
            return {"error": f"Project '{project_name}' not found"}

        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Get project failed: {resp.status_code}, response={error_text}")
        return {"error": f"Failed to get project details: {resp.status_code}", "details": error_text}

    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"Get project details failed: {type(exc).__name__}: {exc}"}


def deploy_qna_workflow(
    project_name: str,
    create_if_not_exists: bool = True,
    language: str = "en",
    description: Optional[str] = None,
    qna_pairs: Optional[List[Dict]] = None,
    deployment_name: str = "production"
) -> Dict[str, Any]:
    """
    Complete workflow to deploy an Azure Custom Question Answering project.

    This function:
    1. Checks if project exists (creates if needed)
    2. Adds QnA pairs if provided
    3. Deploys to specified deployment slot

    Args:
        project_name: Azure QnA project name
        create_if_not_exists: Create project if it doesn't exist
        language: Language code (e.g., "en", "es", "fr")
        description: Optional project description
        qna_pairs: Optional list of QnA pairs to add, each with:
            - questions: List[str] - Question variations
            - answer: str - Answer text
            - source: str (optional) - Source name
            - metadata: Dict (optional) - Metadata
        deployment_name: Deployment slot name (default: "production")

    Returns:
        Dict with deployment status and details

    Example:
        >>> result = deploy_qna_workflow(
        ...     project_name="HRTest",
        ...     description="HR Knowledge Base",
        ...     qna_pairs=[
        ...         {
        ...             "questions": ["What is the leave policy?"],
        ...             "answer": "Employees get 20 days of annual leave.",
        ...             "source": "HR_Policy"
        ...         }
        ...     ],
        ...     deployment_name="production"
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)

    workflow_steps = []

    try:
        # Step 1: Check if project exists
        logger.info(f"[Deploy Workflow] Step 1: Checking if project '{project_name}' exists")
        project_details = get_project_details(project_name)

        if "error" in project_details:
            if "not found" in project_details.get("error", "").lower():
                if create_if_not_exists:
                    # Create project
                    logger.info(f"[Deploy Workflow] Project not found, creating new project")
                    create_result = create_project(
                        project_name=project_name,
                        language=language,
                        description=description
                    )

                    if "error" in create_result:
                        return {"error": "Failed to create project", "details": create_result}

                    workflow_steps.append({"step": "create_project", "status": "success"})
                else:
                    return {"error": f"Project '{project_name}' does not exist and create_if_not_exists=False"}
            else:
                return {"error": "Failed to check project", "details": project_details}
        else:
            workflow_steps.append({"step": "check_project", "status": "exists"})
            logger.info(f"[Deploy Workflow] Project '{project_name}' already exists")

        # Step 2: Add QnA pairs if provided
        if qna_pairs:
            logger.info(f"[Deploy Workflow] Step 2: Adding {len(qna_pairs)} QnA pairs")
            added_count = 0
            failed_count = 0

            for idx, qna in enumerate(qna_pairs):
                questions = qna.get("questions", [])
                answer = qna.get("answer", "")
                source = qna.get("source", "Editorial")
                metadata = qna.get("metadata")

                if not questions or not answer:
                    logger.warning(f"[Deploy Workflow] Skipping QnA {idx + 1}: missing questions or answer")
                    failed_count += 1
                    continue

                add_result = add_qna(
                    project_name=project_name,
                    questions=questions,
                    answer=answer,
                    source=source,
                    metadata=metadata
                )

                if "error" in add_result:
                    logger.error(f"[Deploy Workflow] Failed to add QnA {idx + 1}: {add_result['error']}")
                    failed_count += 1
                else:
                    added_count += 1

            workflow_steps.append({
                "step": "add_qnas",
                "status": "completed",
                "added": added_count,
                "failed": failed_count
            })
            logger.info(f"[Deploy Workflow] Added {added_count} QnA pairs, {failed_count} failed")

        # Step 3: Deploy to production
        logger.info(f"[Deploy Workflow] Step 3: Deploying to '{deployment_name}'")
        deploy_result = deploy_project(
            project_name=project_name,
            deployment_name=deployment_name
        )

        if "error" in deploy_result:
            workflow_steps.append({"step": "deploy", "status": "failed"})
            return {
                "error": "Deployment failed",
                "details": deploy_result,
                "workflow_steps": workflow_steps
            }

        workflow_steps.append({"step": "deploy", "status": "success"})

        logger.info(f"[Deploy Workflow] Workflow completed successfully")

        return {
            "ok": True,
            "status": "deployed",
            "project_name": project_name,
            "deployment_name": deployment_name,
            "workflow_steps": workflow_steps
        }

    except Exception as exc:
        logger.exception(f"[Deploy Workflow] Unexpected error: {exc}")
        return {
            "error": f"Workflow failed: {type(exc).__name__}: {exc}",
            "workflow_steps": workflow_steps
        }


def update_and_deploy(
    project_name: str,
    add_qnas: Optional[List[Dict]] = None,
    update_qnas: Optional[List[Dict]] = None,
    deployment_name: str = "production",
    auto_deploy: bool = True
) -> Dict[str, Any]:
    """
    Simple function to add/update QnA pairs and automatically deploy.
    Project must already exist - does not create new projects.

    Args:
        project_name: Azure QnA project name (must exist)
        add_qnas: List of new QnA pairs to add, each with:
            - questions: List[str] - Question variations
            - answer: str - Answer text
            - source: str (optional) - Source name
            - metadata: Dict (optional) - Metadata
        update_qnas: List of QnA pairs to update, each with:
            - id: str/int - QnA ID to update
            - questions: List[str] (optional) - New questions
            - answer: str (optional) - New answer
            - metadata: Dict (optional) - New metadata
        deployment_name: Deployment slot name (default: "production")
        auto_deploy: Automatically deploy after changes (default: True)

    Returns:
        Dict with operation status

    Example:
        >>> result = update_and_deploy(
        ...     project_name="HRtest",
        ...     add_qnas=[
        ...         {
        ...             "questions": ["What is the sick leave policy?"],
        ...             "answer": "10 days per year.",
        ...             "source": "HR_Policy"
        ...         }
        ...     ],
        ...     update_qnas=[
        ...         {
        ...             "id": 1003,
        ...             "answer": "Updated answer text"
        ...         }
        ...     ]
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)

    results = {
        "project_name": project_name,
        "added": 0,
        "updated": 0,
        "failed": 0,
        "deployed": False,
        "errors": []
    }

    try:
        # Step 1: Add new QnA pairs
        if add_qnas:
            logger.info(f"[Update & Deploy] Adding {len(add_qnas)} new QnA pairs")
            for idx, qna in enumerate(add_qnas):
                questions = qna.get("questions", [])
                answer = qna.get("answer", "")
                source = qna.get("source", "Editorial")
                metadata = qna.get("metadata")

                if not questions or not answer:
                    logger.warning(f"[Update & Deploy] Skipping add {idx + 1}: missing questions or answer")
                    results["failed"] += 1
                    results["errors"].append(f"Add {idx + 1}: Missing questions or answer")
                    continue

                add_result = add_qna(
                    project_name=project_name,
                    questions=questions,
                    answer=answer,
                    source=source,
                    metadata=metadata
                )

                if "error" in add_result:
                    logger.error(f"[Update & Deploy] Failed to add QnA {idx + 1}: {add_result['error']}")
                    results["failed"] += 1
                    results["errors"].append(f"Add {idx + 1}: {add_result['error']}")
                else:
                    results["added"] += 1
                    logger.info(f"[Update & Deploy] Added QnA {idx + 1}")

        # Step 2: Update existing QnA pairs
        if update_qnas:
            logger.info(f"[Update & Deploy] Updating {len(update_qnas)} QnA pairs")
            for idx, qna in enumerate(update_qnas):
                qna_id = qna.get("id")
                questions = qna.get("questions")
                answer = qna.get("answer")
                metadata = qna.get("metadata")

                if not qna_id:
                    logger.warning(f"[Update & Deploy] Skipping update {idx + 1}: missing ID")
                    results["failed"] += 1
                    results["errors"].append(f"Update {idx + 1}: Missing QnA ID")
                    continue

                update_result = update_qna(
                    project_name=project_name,
                    qna_id=str(qna_id),
                    questions=questions,
                    answer=answer,
                    metadata=metadata
                )

                if "error" in update_result:
                    logger.error(f"[Update & Deploy] Failed to update QnA {qna_id}: {update_result['error']}")
                    results["failed"] += 1
                    results["errors"].append(f"Update {qna_id}: {update_result['error']}")
                else:
                    results["updated"] += 1
                    logger.info(f"[Update & Deploy] Updated QnA {qna_id}")

        # Step 3: Deploy if auto_deploy is enabled and changes were made
        if auto_deploy and (results["added"] > 0 or results["updated"] > 0):
            logger.info(f"[Update & Deploy] Deploying to '{deployment_name}'")
            deploy_result = deploy_project(
                project_name=project_name,
                deployment_name=deployment_name
            )

            if "error" in deploy_result:
                logger.error(f"[Update & Deploy] Deployment failed: {deploy_result['error']}")
                results["errors"].append(f"Deployment failed: {deploy_result['error']}")
                results["deployed"] = False
            else:
                results["deployed"] = True
                logger.info(f"[Update & Deploy] Deployed successfully to '{deployment_name}'")
        elif not auto_deploy:
            logger.info("[Update & Deploy] Auto-deploy disabled, skipping deployment")
        else:
            logger.info("[Update & Deploy] No changes made, skipping deployment")

        # Determine overall status
        if results["failed"] > 0 and (results["added"] == 0 and results["updated"] == 0):
            return {"error": "All operations failed", "details": results}
        else:
            return {"ok": True, "status": "completed", "details": results}

    except Exception as exc:
        logger.exception(f"[Update & Deploy] Unexpected error: {exc}")
        results["errors"].append(f"Exception: {type(exc).__name__}: {exc}")
        return {"error": "Operation failed", "details": results}


def import_qnas_from_file(
    project_name: str,
    file_uri: str,
    format: str = "excel",
    api_version: str = "2023-04-01"
) -> Dict[str, Any]:
    """
    Import QnA pairs from a file using Azure Custom Question Answering Import API.
    
    This is the official bulk import method used by Azure Portal.
    
    Args:
        project_name: Azure QnA project name
        file_uri: Azure Blob Storage URL with SAS token (must be accessible by Azure)
        format: File format - "excel", "tsv", or "json" (default: "excel")
        api_version: API version (default: "2023-04-01")
    
    Returns:
        Dict with import operation status and operation-location if async
    
    Example:
        >>> result = import_qnas_from_file(
        ...     project_name="HRtest",
        ...     file_uri="https://storage.blob.core.windows.net/container/file.xlsx?sas_token"
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)
    
    start_time = time.time()
    logger.info(f"[Azure QnA] IMPORT API started: project={project_name}, file_uri={file_uri[:100]}...")
    
    try:
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key = os.getenv("AZURE_LANGUAGE_KEY") or os.getenv("AZURE_QNA_KEY", "")
        
        if not endpoint or not key:
            elapsed_time = time.time() - start_time
            logger.error(f"[Azure QnA] IMPORT API failed in {elapsed_time:.3f}s: Missing credentials")
            return {"error": "Missing AZURE_QNA_ENDPOINT or AZURE_LANGUAGE_KEY/AZURE_QNA_KEY"}
        
        # Try Import API endpoints with different API versions and paths
        # Based on Azure Language Studio API patterns
        import_urls_to_try = [
            # Pattern 1: questionAnswering with 2023-04-01 (newer API)
            (f"{endpoint}/language/questionAnswering/projects/{project_name}/import", "2023-04-01"),
            # Pattern 2: questionAnswering with 2021-10-01 (same as other operations)
            (f"{endpoint}/language/questionAnswering/projects/{project_name}/import", "2021-10-01"),
            # Pattern 3: query-knowledgebases with 2021-10-01 (matches existing pattern)
            (f"{endpoint}/language/query-knowledgebases/projects/{project_name}/import", "2021-10-01"),
        ]
        
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
        }
        
        payload = {
            "fileUri": file_uri,
            "format": format
        }
        
        last_error = None
        for url, api_ver in import_urls_to_try:
            params = {"api-version": api_ver}
            logger.info(f"[Azure QnA] Trying Import API: {url}?api-version={api_ver}")
            
            try:
                resp = requests.post(url, headers=headers, json=payload, params=params, timeout=30.0)
                logger.info(f"[Azure QnA] Import API response status: {resp.status_code}")
                
                if resp.status_code in (200, 202, 204):
                    operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")
                    
                    elapsed_time = time.time() - start_time
                    logger.info(f"[Azure QnA] IMPORT API completed in {elapsed_time:.3f}s: project={project_name}, async={bool(operation_location)}, api-version={api_ver}")
                    
                    result = {
                        "ok": True,
                        "status": "imported" if resp.status_code == 200 else "importing",
                        "operation_location": operation_location,
                        "async": bool(operation_location),
                        "api_version_used": api_ver
                    }
                    
                    # If response has body, include it
                    if resp.text:
                        try:
                            result["response"] = resp.json()
                        except:
                            result["response_text"] = resp.text[:500]
                    
                    return result
                else:
                    error_text = resp.text[:1000] if resp.text else "No error details"
                    last_error = f"Status {resp.status_code}: {error_text}"
                    logger.warning(f"[Azure QnA] Import API failed for {url} (api-version={api_ver}): {last_error}")
                    continue
                    
            except requests.exceptions.RequestException as req_err:
                last_error = f"Request error: {req_err}"
                logger.warning(f"[Azure QnA] Import API request failed for {url} (api-version={api_ver}): {req_err}")
                continue
        
        # All attempts failed - Import API may not exist for this service
        elapsed_time = time.time() - start_time
        logger.error(f"[Azure QnA] IMPORT API failed in {elapsed_time:.3f}s: All endpoint patterns failed")
        return {
            "error": "Import API endpoint not found",
            "details": f"Tried {len(import_urls_to_try)} endpoint patterns, all returned errors. Last error: {last_error}. The Import API may not be available for your Azure QnA service. Consider using batch PATCH /qnas instead."
        }
        
    except Exception as exc:
        elapsed_time = time.time() - start_time
        logger.exception(f"[Azure QnA] IMPORT API failed in {elapsed_time:.3f}s: {exc}")
        return {"error": f"Import failed: {type(exc).__name__}: {exc}"}


def wait_for_import_operation(
    operation_location: str,
    max_wait: int = 300
) -> Dict[str, Any]:
    """
    Wait for import operation to complete by polling operation status.
    
    Args:
        operation_location: URL from operation-location header
        max_wait: Maximum seconds to wait (default: 300 = 5 minutes)
    
    Returns:
        Dict with operation status
    """
    import logging
    logger = logging.getLogger(__name__)
    
    start_time = time.time()
    logger.info(f"[Azure QnA] Waiting for import operation: {operation_location[:100]}...")
    
    try:
        key = os.getenv("AZURE_LANGUAGE_KEY") or os.getenv("AZURE_QNA_KEY", "")
        headers = {
            "Ocp-Apim-Subscription-Key": key,
        }
        
        while time.time() - start_time < max_wait:
            resp = requests.get(operation_location, headers=headers, timeout=30)
            
            if resp.status_code != 200:
                return {
                    "error": f"Failed to check operation status: {resp.status_code}",
                    "details": resp.text[:500] if resp.text else "No details"
                }
            
            result = resp.json()
            status = result.get("status", "").lower()
            
            logger.info(f"[Azure QnA] Import operation status: {status}")
            
            if status == "succeeded":
                elapsed_time = time.time() - start_time
                logger.info(f"[Azure QnA] Import operation completed successfully in {elapsed_time:.3f}s")
                return {
                    "ok": True,
                    "status": "succeeded",
                    "result": result
                }
            elif status in ("failed", "cancelled"):
                elapsed_time = time.time() - start_time
                logger.error(f"[Azure QnA] Import operation {status} after {elapsed_time:.3f}s")
                return {
                    "error": f"Operation {status}",
                    "details": result.get("errors", result)
                }
            elif status in ("notstarted", "running"):
                # Still processing, wait and retry
                time.sleep(5)
            else:
                # Unknown status
                time.sleep(5)
        
        elapsed_time = time.time() - start_time
        logger.warning(f"[Azure QnA] Import operation timeout after {elapsed_time:.3f}s")
        return {
            "error": "Operation timeout",
            "details": f"Operation did not complete within {max_wait} seconds"
        }
        
    except Exception as exc:
        elapsed_time = time.time() - start_time
        logger.exception(f"[Azure QnA] Error waiting for import operation: {exc}")
        return {
            "error": f"Error waiting for operation: {type(exc).__name__}: {exc}"
        }


def parse_excel_to_qnas(
    excel_data: bytes,
    source_name: str = "bulk_upload",
    filename: str = "upload.xlsx"
) -> Dict[str, Any]:
    """
    Parse Excel file and convert to QnA format.
    
    Expected Excel columns:
    - "Question(s)" or "Question" (required): The question text
    - "Answer" (required): The answer text (or "Answer_Text" for structured links)
    - Optional structured link columns (for multiple partial hyperlinks):
      - "Answer_Text": Plain text answer (if present, used instead of "Answer" column)
      - "Link_Text_1", "Link_URL_1": First link pair (optional)
      - "Link_Text_2", "Link_URL_2": Second link pair (optional)
      - "Link_Text_3", "Link_URL_3": Third link pair (optional)
      - "Link_Text_N", "Link_URL_N": Additional link pairs (dynamically detected, supports any number)
    - Optional: Other columns will be added to metadata
    
    Args:
        excel_data: Excel file content as bytes
        source_name: Source name for QnA pairs
        filename: Original filename (for error messages)
    
    Returns:
        Dict with:
        - "qnas": List of QnA dicts ready for batch upload
        - "errors": List of error messages for invalid rows
        - "total_rows": Total rows processed
        - "valid_rows": Number of valid QnA pairs
    """
    import logging
    logger = logging.getLogger(__name__)
    
    if pd is None:
        return {
            "error": "pandas is not installed. Please install it: pip install pandas openpyxl"
        }
    
    if load_workbook is None:
        return {
            "error": "openpyxl is not installed. Please install it: pip install openpyxl"
        }
    
    errors = []
    qnas = []
    
    try:
        # Load workbook with openpyxl for cell formatting access
        # data_only=False is critical to preserve formatting information
        # keep_links=True preserves hyperlinks
        logger.info(f"[Excel Parser] Loading workbook with openpyxl (data_only=False, keep_links=True)...")
        workbook = load_workbook(BytesIO(excel_data), data_only=False, keep_links=True)
        worksheet = workbook.active
        logger.info(f"[Excel Parser] Workbook loaded: worksheet='{worksheet.title}', max_row={worksheet.max_row}, max_column={worksheet.max_column}")
        
        # Read Excel file with pandas for structure - first try with header=None to see raw data
        df_raw = pd.read_excel(BytesIO(excel_data), engine='openpyxl', header=None)
        
        # Check if first row looks like headers (non-numeric, text values)
        has_text_headers = False
        if len(df_raw) > 0:
            first_row = df_raw.iloc[0]
            # Check if first row contains text that looks like column headers
            has_text_headers = any(
                pd.notna(val) and isinstance(val, str) and len(str(val).strip()) > 0 
                for val in first_row.values
            )
            
            if has_text_headers:
                # Use first row as column names
                df_raw.columns = [str(val).strip() if pd.notna(val) else f"Column_{i}" for i, val in enumerate(first_row)]
                df = df_raw[1:].reset_index(drop=True)
            else:
                # No headers found, use default column names and try to infer
                df = df_raw.copy()
                if len(df.columns) >= 2:
                    df.columns = ['question', 'answer'] + [f"Column_{i}" for i in range(2, len(df.columns))]
                else:
                    df.columns = [f"Column_{i}" for i in range(len(df.columns))]
        else:
            df = df_raw
        
        # Clean up column names - convert to strings and handle NaN
        df.columns = [str(col).strip() if pd.notna(col) and str(col).strip() != 'nan' else f"Column_{i}" 
                      for i, col in enumerate(df.columns)]
        
        # Remove columns where all values are NaN
        df = df.dropna(axis=1, how='all')
        
        logger.info(f"[Excel Parser] Read Excel file: {len(df)} rows, columns: {list(df.columns)}")
        
        # Find question and answer columns (case-insensitive, flexible naming)
        question_col = None
        answer_col = None
        
        for col in df.columns:
            col_lower = str(col).strip().lower()
            # Handle various question column names (including lowercase)
            if col_lower in ['question(s)', 'question', 'questions', 'q', 'qno']:
                question_col = col
            # Handle various answer column names (including lowercase)
            elif col_lower in ['answer', 'answers', 'a', 'ans']:
                answer_col = col
        
        # If still not found, try to infer from column position (first = question, second = answer)
        if not question_col and len(df.columns) >= 1:
            # Check if first column might be question (skip if it's clearly an index)
            first_col = str(df.columns[0]).strip().lower()
            if first_col not in ['unnamed: 0', 'index', 'id', 'no', 'number', 'unnamed', 'nan', 'column_0']:
                question_col = df.columns[0]
            elif first_col == 'column_0' and len(df.columns) >= 1:
                # If it's Column_0, use it anyway as question
                question_col = df.columns[0]
        
        if not answer_col and len(df.columns) >= 2:
            # Second column is likely answer
            second_col = str(df.columns[1]).strip().lower()
            if second_col not in ['unnamed: 0', 'index', 'id', 'no', 'number', 'unnamed', 'nan', 'column_1']:
                answer_col = df.columns[1]
            elif second_col == 'column_1' and len(df.columns) >= 2:
                # If it's Column_1, use it anyway as answer
                answer_col = df.columns[1]
        
        if not question_col:
            return {
                "error": f"Excel file must have a 'Question(s)' or 'Question' column. Found columns: {list(df.columns)}"
            }
        
        if not answer_col:
            return {
                "error": f"Excel file must have an 'Answer' column. Found columns: {list(df.columns)}"
            }
        
        # Find column indices for question and answer columns
        question_col_idx = None
        answer_col_idx = None
        
        for i, col in enumerate(df.columns):
            if col == question_col:
                question_col_idx = i
            if col == answer_col:
                answer_col_idx = i
        
        # Track questions to detect duplicates within the Excel file
        seen_questions = set()
        duplicate_questions = []
        
        # Determine header row offset (0 if no headers, 1 if headers in first row)
        header_offset = 1 if has_text_headers else 0
        
        # Process each row
        for idx, row in df.iterrows():
            try:
                question = str(row[question_col]).strip() if pd.notna(row[question_col]) else ""
                
                # Skip empty rows
                if not question or question.lower() == 'nan':
                    continue
                
                # Get answer cell from openpyxl worksheet for formatting
                # Excel row numbers are 1-indexed, and we need to account for header row
                excel_row_num = idx + header_offset + 1  # +1 for 1-indexed Excel rows
                
                # Get answer cell object from openpyxl
                answer_cell = None
                cell_coord = None
                if answer_col_idx is not None and excel_row_num <= worksheet.max_row and get_column_letter:
                    # Convert column index to Excel column letter (A, B, C, etc.)
                    answer_col_letter = get_column_letter(answer_col_idx + 1)  # +1 because openpyxl is 1-indexed
                    cell_coord = f"{answer_col_letter}{excel_row_num}"
                    try:
                        answer_cell = worksheet[cell_coord]
                        logger.debug(f"[Excel Parser] Row {idx + 2}: Retrieved answer cell {cell_coord}")
                    except Exception as cell_err:
                        logger.warning(f"[Excel Parser] Row {idx + 2}: Failed to retrieve cell {cell_coord}: {cell_err}")
                else:
                    logger.debug(f"[Excel Parser] Row {idx + 2}: Cannot retrieve cell (answer_col_idx={answer_col_idx}, excel_row_num={excel_row_num}, max_row={worksheet.max_row if hasattr(worksheet, 'max_row') else 'N/A'})")
                
                # Get default answer text from pandas (fallback)
                default_answer = str(row[answer_col]).strip() if pd.notna(row[answer_col]) else ""
                logger.debug(f"[Excel Parser] Row {idx + 2}: Default answer text: '{default_answer[:50]}...'")
                
                # Convert Excel cell formatting to HTML
                if answer_cell:
                    logger.info(f"[Excel Parser] Row {idx + 2}: Converting cell {cell_coord} to HTML...")
                    answer_html = _convert_excel_cell_to_html(answer_cell, default_answer, worksheet=worksheet, cell_coord=cell_coord, excel_data=excel_data)
                    logger.info(f"[Excel Parser] Row {idx + 2}: Cell {cell_coord} converted to HTML: '{answer_html[:100]}...'")
                else:
                    # Fallback: wrap plain text in <p> tag
                    logger.warning(f"[Excel Parser] Row {idx + 2}: No answer cell found, using fallback text")
                    answer_html = f"<p>{default_answer}</p>" if default_answer else ""
                
                # Skip if answer is empty
                if not answer_html or answer_html == "<p></p>":
                    continue
                
                # Process structured link columns (Answer_Text, Link_Text_X, Link_URL_X)
                # This happens AFTER Excel formatting conversion but BEFORE prefix addition
                answer_html = _process_structured_links(answer_html, row, list(df.columns))
                
                # Normalize question for duplicate checking (lowercase, strip whitespace)
                question_normalized = question.lower().strip()
                
                # Check for duplicates within Excel file
                if question_normalized in seen_questions:
                    duplicate_questions.append(f"Row {idx + 2}: Duplicate question '{question[:50]}...'")
                    errors.append(f"Row {idx + 2}: Duplicate question (already seen in this file)")
                    continue  # Skip duplicate
                
                seen_questions.add(question_normalized)
                
                # Truncate question to 1,000 characters (Azure limit)
                if len(question) > 1000:
                    question = question[:1000]
                    errors.append(f"Row {idx + 2}: Question truncated to 1000 characters")
                
                # Add hardcoded prefix to answer HTML first
                answer_html = _add_answer_prefix(answer_html)
                
                # Then encode everything (prefix + answer) to base64
                encoded_answer, was_encoded = _encode_answer_to_base64(answer_html)
                chunks = _chunk_base64_answer(encoded_answer, chunk_size=20000)
                
                # Build metadata from other columns
                # Exclude structured link columns from metadata (they're processed separately)
                excluded_cols = [question_col, answer_col, 'Answer_Text', 'Answer Text']
                
                # Dynamically exclude all Link_Text_X and Link_URL_X columns (any number)
                for col in df.columns:
                    col_lower = str(col).strip().lower()
                    # Match patterns like: link_text_1, link text 1, linktext1, link_url_1, etc.
                    if re.match(r'link[_\s]*(text|url)[_\s]*\d+|link[_\s]*\d+', col_lower):
                        excluded_cols.append(col)
                
                metadata = {}
                for col in df.columns:
                    # Skip excluded columns
                    col_lower = str(col).strip().lower()
                    if col in excluded_cols or col_lower in [c.lower() for c in excluded_cols]:
                        continue
                    
                    if pd.notna(row[col]):
                        # Sanitize metadata value to remove disallowed characters (:, |)
                        raw_value = str(row[col])
                        sanitized_value = _sanitize_metadata_value(raw_value)
                        # Truncate metadata value to 500 characters (Azure QnA limit)
                        truncated_value = _truncate_metadata_value(sanitized_value, max_length=500)
                        metadata[str(col).lower().replace(' ', '_')] = truncated_value
                        
                        # Log if sanitization or truncation occurred
                        if raw_value != sanitized_value:
                            logger.debug(f"[Excel Parser] Row {idx + 2}: Sanitized metadata value for '{col}': '{raw_value[:50]}...' -> '{sanitized_value[:50]}...'")
                        if len(sanitized_value) > 500:
                            logger.warning(f"[Excel Parser] Row {idx + 2}: Truncated metadata value for '{col}' from {len(sanitized_value)} to 500 characters")
                
                # Always set base64_encoded since we always encode now
                metadata['base64_encoded'] = 'true'
                
                # Truncate all metadata values one more time to ensure compliance (in case base64_encoded was added)
                final_metadata = {}
                for key, value in metadata.items():
                    final_metadata[key] = _truncate_metadata_value(value, max_length=500)
                metadata = final_metadata
                
                # Handle chunking if answer is too large
                if len(chunks) == 1:
                    # Single QnA - no chunking needed
                    qna = {
                        "questions": [question],
                        "answer": encoded_answer,
                        "source": source_name,
                        "metadata": metadata
                    }
                    qnas.append(qna)
                else:
                    # Multiple chunks - create separate QnAs
                    base_question = question
                    for chunk_index, chunk in enumerate(chunks):
                        chunk_metadata = metadata.copy()
                        chunk_metadata['chunk_index'] = str(chunk_index)
                        chunk_metadata['chunk_total'] = str(len(chunks))
                        
                        if chunk_index == 0:
                            chunk_questions = [question]
                        else:
                            chunk_questions = [f"{base_question} [part {chunk_index + 1}]"]
                        
                        qna = {
                            "questions": chunk_questions,
                            "answer": chunk,
                            "source": source_name,
                            "metadata": chunk_metadata
                        }
                        qnas.append(qna)
                
            except Exception as row_err:
                errors.append(f"Row {idx + 2}: {str(row_err)}")
                logger.warning(f"[Excel Parser] Error processing row {idx + 2}: {row_err}")
                continue
        
        logger.info(f"[Excel Parser] Parsed {len(qnas)} QnA pairs from {len(df)} rows")
        if duplicate_questions:
            logger.warning(f"[Excel Parser] Found {len(duplicate_questions)} duplicate questions in Excel file")
        
        return {
            "qnas": qnas,
            "errors": errors,
            "duplicate_questions": duplicate_questions,
            "total_rows": len(df),
            "valid_rows": len(qnas),
            "duplicates_skipped": len(duplicate_questions)
        }
        
    except Exception as exc:
        logger.exception(f"[Excel Parser] Failed to parse Excel file: {exc}")
        return {
            "error": f"Failed to parse Excel file: {type(exc).__name__}: {exc}"
        }


def _build_question_to_qna_map(project_name: str) -> Dict[str, Dict]:
    """
    Build a map of normalized questions to existing QnA pairs.
    
    Args:
        project_name: Azure QnA project name
    
    Returns:
        Dict mapping normalized question (lowercase, stripped) to QnA dict with id
    """
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        logger.info(f"[Azure QnA] Fetching existing QnAs to check for duplicates...")
        list_result = list_qnas(project_name, top=10000, skip=0)
        
        if "error" in list_result:
            logger.warning(f"[Azure QnA] Failed to fetch existing QnAs: {list_result['error']}")
            return {}
        
        existing_qnas = list_result.get("value", [])
        question_map = {}
        
        for qna in existing_qnas:
            qna_id = qna.get("id")
            questions = qna.get("questions", [])
            
            # Map each question variation to the QnA
            for question in questions:
                if question:
                    normalized = question.lower().strip()
                    # Store the first occurrence (or you could store all IDs)
                    if normalized not in question_map:
                        question_map[normalized] = {
                            "id": qna_id,
                            "qna": qna
                        }
        
        logger.info(f"[Azure QnA] Built question map with {len(question_map)} unique questions from {len(existing_qnas)} QnAs")
        return question_map
        
    except Exception as exc:
        logger.exception(f"[Azure QnA] Error building question map: {exc}")
        return {}


def batch_upload_qnas(
    project_name: str,
    qnas: List[Dict],
    batch_size: int = 100,
    max_retries: int = 3,
    replace_existing: bool = True
) -> Dict[str, Any]:
    """
    Upload QnA pairs to Azure Custom QnA using batch PATCH /qnas.
    
    This is the proven method that works with Azure Custom Question Answering.
    
    Args:
        project_name: Azure QnA project name
        qnas: List of QnA dicts to upload
        batch_size: Number of QnAs per batch (default: 100, Azure limit)
        max_retries: Maximum retry attempts per batch (default: 3)
    
    Returns:
        Dict with:
        - "ok": True if all batches succeeded
        - "total_uploaded": Number of QnAs uploaded
        - "total_batches": Number of batches processed
        - "errors": List of error messages
        - "operation_locations": List of operation-location URLs for async operations
    """
    import logging
    logger = logging.getLogger(__name__)
    
    start_time = time.time()
    logger.info(f"[Azure QnA] Batch upload started: project={project_name}, total_qnas={len(qnas)}, batch_size={batch_size}, replace_existing={replace_existing}")
    
    if not qnas:
        return {
            "ok": True,
            "total_uploaded": 0,
            "total_updated": 0,
            "total_added": 0,
            "total_batches": 0,
            "errors": [],
            "operation_locations": []
        }
    
    # Build question map if replacing existing
    question_map = {}
    if replace_existing:
        question_map = _build_question_to_qna_map(project_name)
    
    # Split QnAs into updates and adds
    qnas_to_update = []
    qnas_to_add = []
    
    for qna in qnas:
        questions = qna.get("questions", [])
        if not questions:
            continue
        
        # Check if any question variation exists
        found_match = None
        for question in questions:
            normalized = question.lower().strip()
            if normalized in question_map:
                found_match = question_map[normalized]
                break
        
        if found_match:
            # Update existing QnA
            qna_with_id = qna.copy()
            qna_with_id["id"] = found_match["id"]
            qnas_to_update.append(qna_with_id)
        else:
            # Add new QnA
            qnas_to_add.append(qna)
    
    logger.info(f"[Azure QnA] Split into {len(qnas_to_update)} updates and {len(qnas_to_add)} adds")
    
    url = _get_authoring_url(project_name, "/qnas")
    headers = _get_authoring_headers()
    params = {"api-version": "2021-10-01"}
    
    errors = []
    failed_qnas = []  # Track failed QnAs with their questions
    operation_locations = []
    total_uploaded = 0
    total_updated = 0
    total_added = 0
    
    # Process updates
    if qnas_to_update:
        logger.info(f"[Azure QnA] Processing {len(qnas_to_update)} updates...")
        update_batches = (len(qnas_to_update) + batch_size - 1) // batch_size
        
        for batch_num in range(update_batches):
            start_idx = batch_num * batch_size
            end_idx = min(start_idx + batch_size, len(qnas_to_update))
            batch_qnas = qnas_to_update[start_idx:end_idx]
            
            # Build update payload
            payload = []
            for qna in batch_qnas:
                qna_id = qna.get("id")
                if not qna_id:
                    continue
                
                # Add hardcoded prefix to answer if not already present
                # Note: For bulk uploads, answers are already base64 encoded with prefix
                # But for updates from other sources, we need to handle it
                answer = qna.get("answer", "")
                # If answer is base64, decode it first, add prefix, then re-encode
                metadata = _metadata_to_dict(qna.get("metadata", {}))
                is_base64 = metadata.get("base64_encoded") == "true"
                if is_base64 and _is_base64_encoded(answer):
                    try:
                        decoded = base64.b64decode(answer).decode('utf-8')
                        decoded = _add_answer_prefix(decoded)  # This function checks for existing prefix
                        answer = base64.b64encode(decoded.encode('utf-8')).decode('ascii')
                    except Exception:
                        # If decoding fails, assume prefix is already there
                        pass
                else:
                    answer = _add_answer_prefix(answer)
                
                # Build update payload (keep existing fields, update with new values)
                update_metadata = _metadata_to_dict(qna.get("metadata", {}))
                truncated_update_metadata: Dict[str, str] = {}
                for key, value in update_metadata.items():
                    truncated_update_metadata[key] = _truncate_metadata_value(_sanitize_metadata_value(value), max_length=500)
                truncated_update_metadata["lastModified"] = str(int(time.time() * 1000))
                
                update_value = {
                    "id": qna_id,
                    "answer": answer,
                    "questions": qna.get("questions"),
                    "source": qna.get("source", "Editorial"),
                    "metadata": _normalize_metadata_for_authoring(truncated_update_metadata),
                }
                
                payload.append({"op": "replace", "value": update_value})
            
            if not payload:
                continue
            
            logger.info(f"[Azure QnA] Updating batch {batch_num + 1}/{update_batches}: {len(payload)} QnAs")
            
            # Retry logic for updates
            update_success = False
            for retry in range(max_retries):
                try:
                    resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=180)
                    
                    if resp.status_code in (200, 202):
                        operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")
                        if operation_location:
                            operation_locations.append(operation_location)
                            wait_result = _wait_for_operation(project_name, operation_location, max_wait=300)
                            if "error" in wait_result:
                                logger.warning(f"[Azure QnA] Update batch {batch_num + 1} operation check failed: {wait_result.get('error')}")
                        
                        total_updated += len(payload)
                        total_uploaded += len(payload)
                        update_success = True
                        logger.info(f"[Azure QnA] Update batch {batch_num + 1} completed successfully")
                        break
                    else:
                        error_text = resp.text[:1000] if resp.text else "No error details"
                        retryable = resp.status_code in (408, 429) or 500 <= resp.status_code < 600
                        if retryable and retry < max_retries - 1:
                            time.sleep(10)
                            continue
                        else:
                            error_msg = f"Update batch {batch_num + 1}: Status {resp.status_code}: {error_text}"
                            errors.append(error_msg)
                            # Track failed QnAs with their questions
                            for qna in batch_qnas:
                                questions = qna.get("questions", [])
                                question_text = questions[0] if questions else "Unknown question"
                                failed_qnas.append({
                                    "question": question_text,
                                    "error": error_msg,
                                    "type": "update"
                                })
                            break
                            
                except requests.exceptions.RequestException as req_err:
                    if retry < max_retries - 1:
                        time.sleep(15)
                        continue
                    else:
                        error_msg = f"Update batch {batch_num + 1}: {str(req_err)[:200]}"
                        errors.append(error_msg)
                        # Track failed QnAs with their questions
                        for qna in batch_qnas:
                            questions = qna.get("questions", [])
                            question_text = questions[0] if questions else "Unknown question"
                            failed_qnas.append({
                                "question": question_text,
                                "error": error_msg,
                                "type": "update"
                            })
                        break
            
            if batch_num < update_batches - 1:
                time.sleep(2)
    
    # Process adds
    if qnas_to_add:
        logger.info(f"[Azure QnA] Processing {len(qnas_to_add)} adds...")
        add_batches = (len(qnas_to_add) + batch_size - 1) // batch_size
        
        for batch_num in range(add_batches):
            start_idx = batch_num * batch_size
            end_idx = min(start_idx + batch_size, len(qnas_to_add))
            batch_qnas = qnas_to_add[start_idx:end_idx]
            
            # Add prefix to answers before creating payload
            # Note: For bulk uploads, answers are already base64 encoded with prefix
            payload = []
            for qna in batch_qnas:
                qna_copy = qna.copy()
                answer = qna_copy.get("answer", "")
                # Check metadata to see if answer is already base64 encoded
                metadata = _metadata_to_dict(qna_copy.get("metadata", {}))
                
                # Truncate all metadata values to 500 characters (Azure QnA limit)
                truncated_metadata: Dict[str, str] = {}
                for key, value in metadata.items():
                    truncated_metadata[key] = _truncate_metadata_value(_sanitize_metadata_value(value), max_length=500)
                metadata = truncated_metadata
                
                is_base64 = metadata.get("base64_encoded") == "true"
                if is_base64 and _is_base64_encoded(answer):
                    # If base64, decode, add prefix if needed, then re-encode
                    try:
                        decoded = base64.b64decode(answer).decode('utf-8')
                        decoded = _add_answer_prefix(decoded)  # This function checks for existing prefix
                        qna_copy["answer"] = base64.b64encode(decoded.encode('utf-8')).decode('ascii')
                    except Exception:
                        # If decoding fails, assume prefix is already there
                        qna_copy["answer"] = answer
                else:
                    # If not base64, add prefix to HTML
                    qna_copy["answer"] = _add_answer_prefix(answer)

                qna_copy["metadata"] = _normalize_metadata_for_authoring(metadata)
                payload.append({"op": "add", "value": qna_copy})
            
            logger.info(f"[Azure QnA] Adding batch {batch_num + 1}/{add_batches}: {len(batch_qnas)} QnAs")
            
            # Retry logic
            for retry in range(max_retries):
                try:
                    resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=180)
                    
                    if resp.status_code in (200, 202):
                        operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")
                        if operation_location:
                            operation_locations.append(operation_location)
                            wait_result = _wait_for_operation(project_name, operation_location, max_wait=300)
                            if "error" in wait_result:
                                logger.warning(f"[Azure QnA] Add batch {batch_num + 1} operation check failed: {wait_result.get('error')}")
                        
                        total_added += len(batch_qnas)
                        total_uploaded += len(batch_qnas)
                        logger.info(f"[Azure QnA] Add batch {batch_num + 1} completed successfully")
                        break
                    else:
                        error_text = resp.text[:1000] if resp.text else "No error details"
                        retryable = resp.status_code in (408, 429) or 500 <= resp.status_code < 600
                        if retryable and retry < max_retries - 1:
                            time.sleep(10)
                            continue
                        else:
                            error_msg = f"Add batch {batch_num + 1}: Status {resp.status_code}: {error_text}"
                            errors.append(error_msg)
                            # Track failed QnAs with their questions
                            for qna in batch_qnas:
                                questions = qna.get("questions", [])
                                question_text = questions[0] if questions else "Unknown question"
                                failed_qnas.append({
                                    "question": question_text,
                                    "error": error_msg,
                                    "type": "add"
                                })
                            break
                            
                except requests.exceptions.RequestException as req_err:
                    if retry < max_retries - 1:
                        time.sleep(15)
                        continue
                    else:
                        error_msg = f"Add batch {batch_num + 1}: {str(req_err)[:200]}"
                        errors.append(error_msg)
                        # Track failed QnAs with their questions
                        for qna in batch_qnas:
                            questions = qna.get("questions", [])
                            question_text = questions[0] if questions else "Unknown question"
                            failed_qnas.append({
                                "question": question_text,
                                "error": error_msg,
                                "type": "add"
                            })
                        break
            
            if batch_num < add_batches - 1:
                time.sleep(2)
    
    total_batches = (len(qnas_to_update) + batch_size - 1) // batch_size + (len(qnas_to_add) + batch_size - 1) // batch_size
    elapsed_time = time.time() - start_time
    success = len(errors) == 0
    
    logger.info(f"[Azure QnA] Batch upload completed in {elapsed_time:.3f}s: uploaded={total_uploaded}/{len(qnas)} (updated={total_updated}, added={total_added}), batches={total_batches}, errors={len(errors)}")
    
    return {
        "ok": success,
        "total_uploaded": total_uploaded,
        "total_updated": total_updated,
        "total_added": total_added,
        "total_batches": total_batches,
        "errors": errors,
        "failed_qnas": failed_qnas,  # Include failed QnAs with their questions
        "operation_locations": operation_locations,
        "elapsed_time": elapsed_time
    }
