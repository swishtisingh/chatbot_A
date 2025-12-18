"""
QnA Cache Service with Excel Storage and Fuzzy Search

This service caches all QnAs from Azure CQA in an Excel file for fast fallback search.
- Fetches all QnAs on startup
- Syncs every 1 hour in background
- Uses fuzzy matching (rapidfuzz) for intelligent question matching
"""
import asyncio
import logging
import os
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import pandas as pd
from rapidfuzz import fuzz, process

from app.services.azure_qna import list_qnas, _decode_answer_from_base64
from app.core.settings import AZURE_QNA_PROJECT_EN, AZURE_QNA_PROJECT_JP

logger = logging.getLogger(__name__)

# File paths
BASE_DIR = Path(__file__).resolve().parents[2]
CACHE_DIR = BASE_DIR / "data" / "cache"
EXCEL_FILE_EN = CACHE_DIR / "qna_cache_en.xlsx"
EXCEL_FILE_JP = CACHE_DIR / "qna_cache_jp.xlsx"

# In-memory cache for fast lookup
_cache_en: Optional[pd.DataFrame] = None
_cache_jp: Optional[pd.DataFrame] = None
_cache_lock = asyncio.Lock()

# Background task control
_sync_task: Optional[asyncio.Task] = None
_stop_sync = False


async def _fetch_all_qnas_async(project_name: str) -> List[Dict[str, Any]]:
    """
    Fetch all QnA pairs from Azure CQA asynchronously.

    Args:
        project_name: Azure QnA project name

    Returns:
        List of QnA dictionaries
    """
    print(f"\n{'='*80}")
    print(f"[QnA Cache] Starting fetch from project: {project_name}")
    print(f"{'='*80}\n")
    logger.info(f"[QnA Cache] Fetching all QnAs from project: {project_name}")

    all_qnas = []
    skip = 0
    batch_size = 1000  # Increased from 100 to 1000 for faster fetching

    # Run in executor to avoid blocking
    loop = asyncio.get_event_loop()

    batch_num = 1
    max_iterations = 20  # Safety limit to prevent infinite loops (20 * 1000 = 20,000 max QnAs)

    while batch_num <= max_iterations:
        print(f"[QnA Cache] Fetching batch {batch_num} (skip={skip}, batch_size={batch_size})...")

        # Retry logic for rate limiting (429 errors)
        max_retries = 5
        retry_count = 0
        result = None

        while retry_count < max_retries:
            # Run blocking list_qnas in thread pool
            result = await loop.run_in_executor(
                None,
                list_qnas,
                project_name,
                None,  # source
                batch_size,
                skip
            )

            # Check for rate limiting error (429)
            if "error" in result:
                error_msg = str(result['error'])
                if "429" in error_msg or "rate limit" in error_msg.lower():
                    retry_count += 1
                    if retry_count < max_retries:
                        # Exponential backoff: 2, 4, 8, 16 seconds
                        wait_time = 2 ** retry_count
                        print(f"[QnA Cache] ⚠️  Rate limited (429), retrying in {wait_time}s (attempt {retry_count}/{max_retries})...")
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        print(f"[QnA Cache] ❌ ERROR: Max retries reached after rate limiting")
                        logger.error(f"[QnA Cache] Failed after {max_retries} retries: {error_msg}")
                        break
                else:
                    # Non-rate-limit error, exit immediately
                    print(f"[QnA Cache] ❌ ERROR: Failed to fetch QnAs: {error_msg}")
                    logger.error(f"[QnA Cache] Failed to fetch QnAs: {error_msg}")
                    break
            else:
                # Success, exit retry loop
                break

        # If we failed after all retries, exit main loop
        if result and "error" in result:
            break

        qnas = result.get("value", []) if result else []
        if not qnas or len(qnas) == 0:
            print(f"[QnA Cache] No more QnAs to fetch (empty batch)")
            break

        all_qnas.extend(qnas)
        current_batch_size = len(qnas)

        # Only log every 5 batches to reduce noise
        if batch_num % 5 == 0 or current_batch_size < batch_size:
            print(f"[QnA Cache] ✓ Fetched {batch_num} batches (Total: {len(all_qnas)} QnAs)")

        # If we got fewer results than requested, we've reached the end
        if current_batch_size < batch_size:
            print(f"[QnA Cache] Received {current_batch_size} QnAs (less than batch_size={batch_size}), all data fetched")
            break

        skip += batch_size
        batch_num += 1

        # Add delay between batches to avoid rate limiting (2 seconds)
        await asyncio.sleep(2)

    print(f"[QnA Cache] ✅ Successfully fetched {len(all_qnas)} QnAs from {project_name}")
    logger.info(f"[QnA Cache] Fetched {len(all_qnas)} QnAs from {project_name}")
    return all_qnas


async def _save_to_excel_async(qnas: List[Dict[str, Any]], excel_file: Path) -> None:
    """
    Save QnA pairs to Excel file asynchronously.

    Format:
    - id: QnA ID
    - question: Primary question
    - all_questions: All alternative questions (pipe-separated)
    - answer: Answer text
    - source: Source file/name
    - metadata: JSON metadata

    Args:
        qnas: List of QnA dictionaries
        excel_file: Path to Excel file
    """
    print(f"\n[QnA Cache] 📝 Saving {len(qnas)} QnAs to {excel_file}")
    logger.info(f"[QnA Cache] Saving {len(qnas)} QnAs to {excel_file}")

    def clean_for_excel(text: str) -> str:
        """Remove illegal characters that can't be used in Excel worksheets."""
        if not text:
            return ""
        # Remove control characters (0x00-0x1F except tab, newline, carriage return)
        # and other illegal XML characters
        import re
        # Keep only valid characters: printable + tab + newline + carriage return
        cleaned = re.sub(r'[\x00-\x08\x0B-\x0C\x0E-\x1F\x7F-\x9F]', '', str(text))
        return cleaned

    # Build DataFrame
    rows = []
    for qna in qnas:
        questions = qna.get("questions", [])
        answer = qna.get("answer", "")
        qna_id = qna.get("id", "")
        source = qna.get("source", "")
        metadata = qna.get("metadata", {})

        # CRITICAL FIX: Decode base64 answer before saving to cache
        # This prevents gibberish in the Excel cache file and fuzzy search results
        answer = _decode_answer_from_base64(answer, metadata, source=source)

        # Clean all text fields for Excel compatibility
        questions_cleaned = [clean_for_excel(q) for q in questions]
        answer_cleaned = clean_for_excel(answer)

        # Join all questions with pipe separator
        all_questions = " | ".join(questions_cleaned) if questions_cleaned else ""
        primary_question = questions_cleaned[0] if questions_cleaned else ""

        rows.append({
            "id": str(qna_id),
            "question": primary_question,
            "all_questions": all_questions,
            "answer": answer_cleaned,
            "source": clean_for_excel(source),
            "metadata": clean_for_excel(str(metadata))
        })

    df = pd.DataFrame(rows)
    print(f"[QnA Cache] DataFrame created: {len(df)} rows, {len(df.columns)} columns")

    # Ensure directory exists
    excel_file.parent.mkdir(parents=True, exist_ok=True)
    print(f"[QnA Cache] Directory ensured: {excel_file.parent}")

    # Save to Excel in executor (blocking operation)
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(
        None,
        lambda: df.to_excel(excel_file, index=False, engine='openpyxl')
    )

    file_size = excel_file.stat().st_size / 1024  # KB
    print(f"[QnA Cache] ✅ Successfully saved to {excel_file} ({file_size:.1f} KB)\n")
    logger.info(f"[QnA Cache] Successfully saved to {excel_file}")

    return df


async def _load_from_excel_async(excel_file: Path) -> Optional[pd.DataFrame]:
    """
    Load QnA cache from Excel file asynchronously.

    Args:
        excel_file: Path to Excel file

    Returns:
        DataFrame or None if file doesn't exist
    """
    if not excel_file.exists():
        print(f"[QnA Cache] ⚠️  Cache file not found: {excel_file}")
        return None

    print(f"[QnA Cache] 📂 Loading cache from {excel_file}")
    logger.info(f"[QnA Cache] Loading cache from {excel_file}")

    # Load in executor (blocking operation)
    loop = asyncio.get_event_loop()
    df = await loop.run_in_executor(
        None,
        lambda: pd.read_excel(excel_file, engine='openpyxl')
    )

    print(f"[QnA Cache] ✅ Loaded {len(df)} QnAs from cache")
    logger.info(f"[QnA Cache] Loaded {len(df)} QnAs from cache")
    return df


async def sync_cache_async(lang: str = "both") -> Dict[str, Any]:
    """
    Sync QnA cache from Azure CQA to Excel files.

    Args:
        lang: Language to sync ("en", "ja", or "both")

    Returns:
        Dict with sync status
    """
    global _cache_en, _cache_jp

    print(f"\n{'#'*80}")
    print(f"# QnA CACHE SYNC STARTED - Language: {lang}")
    print(f"{'#'*80}\n")
    logger.info(f"[QnA Cache] Starting cache sync for language: {lang}")

    results = {}

    async with _cache_lock:
        try:
            if lang in ["en", "both"]:
                if AZURE_QNA_PROJECT_EN:
                    print(f"[QnA Cache] 🇬🇧 Syncing English QnAs from project: {AZURE_QNA_PROJECT_EN}")
                    logger.info(f"[QnA Cache] Syncing English QnAs from {AZURE_QNA_PROJECT_EN}")
                    qnas_en = await _fetch_all_qnas_async(AZURE_QNA_PROJECT_EN)
                    _cache_en = await _save_to_excel_async(qnas_en, EXCEL_FILE_EN)
                    results["en"] = {
                        "status": "success",
                        "qna_count": len(qnas_en),
                        "file": str(EXCEL_FILE_EN)
                    }
                    print(f"[QnA Cache] ✅ English cache synced: {len(qnas_en)} QnAs")
                else:
                    print(f"[QnA Cache] ⚠️  English sync skipped: No project configured")
                    results["en"] = {"status": "skipped", "reason": "No project configured"}

            if lang in ["ja", "both"]:
                if AZURE_QNA_PROJECT_JP:
                    print(f"\n[QnA Cache] 🇯🇵 Syncing Japanese QnAs from project: {AZURE_QNA_PROJECT_JP}")
                    logger.info(f"[QnA Cache] Syncing Japanese QnAs from {AZURE_QNA_PROJECT_JP}")
                    qnas_jp = await _fetch_all_qnas_async(AZURE_QNA_PROJECT_JP)
                    _cache_jp = await _save_to_excel_async(qnas_jp, EXCEL_FILE_JP)
                    results["ja"] = {
                        "status": "success",
                        "qna_count": len(qnas_jp),
                        "file": str(EXCEL_FILE_JP)
                    }
                    print(f"[QnA Cache] ✅ Japanese cache synced: {len(qnas_jp)} QnAs")
                else:
                    print(f"[QnA Cache] ⚠️  Japanese sync skipped: No project configured")
                    results["ja"] = {"status": "skipped", "reason": "No project configured"}

            print(f"\n{'#'*80}")
            print(f"# QnA CACHE SYNC COMPLETED SUCCESSFULLY")
            print(f"# Results: {results}")
            print(f"{'#'*80}\n")
            logger.info(f"[QnA Cache] Cache sync completed: {results}")
            return {"success": True, "results": results}

        except Exception as e:
            print(f"\n{'#'*80}")
            print(f"# ❌ QnA CACHE SYNC FAILED")
            print(f"# Error: {str(e)}")
            print(f"{'#'*80}\n")
            logger.exception(f"[QnA Cache] Cache sync failed: {e}")
            return {"success": False, "error": str(e)}


def fuzzy_search_qna(query: str, language: str = "en", threshold: int = 90) -> Optional[Dict[str, Any]]:
    """
    Search QnA cache using fuzzy matching algorithms.

    Uses multiple matching algorithms:
    1. Token Sort Ratio - Ignores word order
    2. Token Set Ratio - Ignores duplicates and word order
    3. Partial Ratio - Substring matching
    4. WRatio - Weighted combination of all methods

    Args:
        query: User question
        language: Language ("en" or "ja")
        threshold: Minimum match score (0-100)

    Returns:
        Dict with answer or None if no match
    """
    global _cache_en, _cache_jp

    print(f"\n[QnA Cache Search] Query: '{query[:80]}...'")
    print(f"[QnA Cache Search] Language: {language}, Threshold: {threshold}")

    # Select cache based on language
    cache_df = _cache_en if language == "en" else _cache_jp

    if cache_df is None or len(cache_df) == 0:
        print(f"[QnA Cache Search] ❌ Cache is empty or not loaded")
        return None

    print(f"[QnA Cache Search] Searching {len(cache_df)} cached QnAs...")

    # Prepare all questions for matching
    questions = []
    question_to_row = {}

    for idx, row in cache_df.iterrows():
        all_qs = str(row.get('all_questions', ''))
        if all_qs and all_qs != 'nan':
            # Split by pipe separator
            for q in all_qs.split('|'):
                q = q.strip()
                if q:
                    questions.append(q)
                    question_to_row[q] = idx

    print(f"[QnA Cache Search] Total questions to match: {len(questions)}")

    if not questions:
        print(f"[QnA Cache Search] ❌ No questions available for matching")
        return None

    # Use rapidfuzz process.extractOne for best match
    # Try multiple scoring methods and take the best
    best_match = None
    best_score = 0
    best_method = None

    # Method 1: Token Sort Ratio (ignores word order)
    match = process.extractOne(
        query,
        questions,
        scorer=fuzz.token_sort_ratio,
        score_cutoff=threshold
    )
    if match:
        score = match[1]
        if score > best_score:
            best_match = match
            best_score = score
            best_method = "token_sort_ratio"
        print(f"[QnA Cache Search] Token Sort: score={score}, question='{match[0][:60]}...'")

    # Method 2: Token Set Ratio (ignores duplicates and order)
    match = process.extractOne(
        query,
        questions,
        scorer=fuzz.token_set_ratio,
        score_cutoff=threshold
    )
    if match:
        score = match[1]
        if score > best_score:
            best_match = match
            best_score = score
            best_method = "token_set_ratio"
        print(f"[QnA Cache Search] Token Set: score={score}, question='{match[0][:60]}...'")

    # Method 3: WRatio (weighted combination)
    match = process.extractOne(
        query,
        questions,
        scorer=fuzz.WRatio,
        score_cutoff=threshold
    )
    if match:
        score = match[1]
        if score > best_score:
            best_match = match
            best_score = score
            best_method = "WRatio"
        print(f"[QnA Cache Search] WRatio: score={score}, question='{match[0][:60]}...'")

    # Method 4: Partial Ratio (substring matching)
    match = process.extractOne(
        query,
        questions,
        scorer=fuzz.partial_ratio,
        score_cutoff=threshold
    )
    if match:
        score = match[1]
        if score > best_score:
            best_match = match
            best_score = score
            best_method = "partial_ratio"
        print(f"[QnA Cache Search] Partial: score={score}, question='{match[0][:60]}...'")

    if not best_match:
        print(f"[QnA Cache Search] ❌ No match found above threshold {threshold}")
        return None

    # Get the matched question and its row
    matched_question = best_match[0]
    row_idx = question_to_row[matched_question]
    row = cache_df.iloc[row_idx]

    print(f"\n[QnA Cache Search] ✅ MATCH FOUND")
    print(f"[QnA Cache Search] Method: {best_method}")
    print(f"[QnA Cache Search] Score: {best_score}")
    print(f"[QnA Cache Search] Matched Question: '{matched_question[:100]}...'")
    print(f"[QnA Cache Search] Answer: '{str(row['answer'])[:100]}...'\n")

    return {
        "answer": str(row['answer']),
        "confidenceScore": best_score / 100.0,  # Convert to 0-1 range
        "source": "excel_cache_fallback",
        "qnaId": str(row['id']),
        "metadata": {
            "_pipeline": {
                "workflow": "excel_cache_fallback",
                "cqa_status": "failed",
                "cache_status": "success",
                "is_fallback": True,
            },
            "matched_question": matched_question,
            "match_score": best_score,
            "match_method": best_method,
        }
    }


async def _background_sync_task():
    """
    Background task that syncs QnA cache every 1 hour.
    """
    global _stop_sync

    print(f"\n[QnA Cache] 🔄 Background sync task started (1-hour interval)")
    logger.info("[QnA Cache] Starting background sync task (1-hour interval)")

    while not _stop_sync:
        try:
            # Wait 1 hour (3600 seconds)
            print(f"[QnA Cache] ⏰ Waiting 1 hour until next sync...")
            await asyncio.sleep(3600)

            if _stop_sync:
                print(f"[QnA Cache] Stop signal received, exiting background task")
                break

            print(f"\n[QnA Cache] ⏰ 1-hour timer elapsed, running scheduled sync...")
            logger.info("[QnA Cache] Running scheduled 1-hour sync")
            await sync_cache_async("both")

        except asyncio.CancelledError:
            print(f"[QnA Cache] Background sync task cancelled")
            logger.info("[QnA Cache] Background sync task cancelled")
            break
        except Exception as e:
            print(f"[QnA Cache] ❌ Background sync error: {e}")
            logger.exception(f"[QnA Cache] Background sync failed: {e}")
            # Continue running even if one sync fails
            print(f"[QnA Cache] Retrying in 5 minutes...")
            await asyncio.sleep(300)  # Wait 5 minutes before retrying


async def start_cache_sync():
    """
    Start the cache sync service.
    Called on application startup.
    """
    global _sync_task, _stop_sync, _cache_en, _cache_jp

    if _sync_task and not _sync_task.done():
        print(f"[QnA Cache] ⚠️  Background sync already running, skipping startup")
        logger.warning("[QnA Cache] Background sync already running")
        return

    _stop_sync = False

    # Try to load existing cache first
    print(f"\n{'='*80}")
    print(f"[QnA Cache] 🚀 STARTUP: Loading existing cache...")
    print(f"{'='*80}\n")

    _cache_en = await _load_from_excel_async(EXCEL_FILE_EN)
    _cache_jp = await _load_from_excel_async(EXCEL_FILE_JP)

    # Run initial sync to refresh cache
    print(f"\n{'='*80}")
    print(f"[QnA Cache] 🚀 STARTUP: Running initial cache sync...")
    print(f"{'='*80}\n")
    logger.info("[QnA Cache] Running initial cache sync on startup")
    await sync_cache_async("both")

    # Start background task
    _sync_task = asyncio.create_task(_background_sync_task())
    print(f"[QnA Cache] ✅ Background sync task started (1-hour interval)\n")
    logger.info("[QnA Cache] Background sync task started")


async def stop_cache_sync():
    """
    Stop the cache sync service.
    Called on application shutdown.
    """
    global _sync_task, _stop_sync

    print(f"\n[QnA Cache] 🛑 SHUTDOWN: Stopping background sync task...")
    logger.info("[QnA Cache] Stopping background sync task")
    _stop_sync = True

    if _sync_task and not _sync_task.done():
        _sync_task.cancel()
        try:
            await _sync_task
        except asyncio.CancelledError:
            pass

    print(f"[QnA Cache] ✅ Background sync task stopped\n")
    logger.info("[QnA Cache] Background sync task stopped")


def trigger_cache_sync(lang: str = "en"):
    """
    Trigger cache sync in background when QnA is added/edited/deleted.
    This runs async without blocking the API response.

    Args:
        lang: Language that was modified ("en" or "ja")
    """
    print(f"\n[QnA Cache] 🔔 TRIGGER: QnA changed in '{lang}', starting background sync...")
    logger.info(f"[QnA Cache] Triggering cache sync due to QnA change in {lang}")

    # Run sync in background without waiting
    asyncio.create_task(sync_cache_async(lang))
    print(f"[QnA Cache] ✓ Background sync task created\n")


__all__ = [
    "sync_cache_async",
    "fuzzy_search_qna",
    "start_cache_sync",
    "stop_cache_sync",
    "trigger_cache_sync",
]
