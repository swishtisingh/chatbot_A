"""
Azure CQA to MD File Sync Service

This service syncs Azure Custom QnA data to local markdown files for the button flow system.
It runs on app startup and every 6 hours, and also syncs when QnAs are added/edited/deleted.
"""
import asyncio
import logging
import os
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import aiofiles
from bs4 import BeautifulSoup

from app.services.azure_qna import list_qnas
from app.core.settings import AZURE_QNA_PROJECT_EN, AZURE_QNA_PROJECT_JP

logger = logging.getLogger(__name__)

# File paths
BASE_DIR = Path(__file__).resolve().parents[2]
MD_FILE_EN = BASE_DIR / "data" / "HR_FAQ_en.md"
MD_FILE_JP = BASE_DIR / "data" / "HR_FAQ_jp.md"

# Background task control
_sync_task: Optional[asyncio.Task] = None
_stop_sync = False


def _html_to_markdown_text(html_content: str) -> str:
    """
    Convert HTML to plain markdown text, preserving structure but removing tags.

    Args:
        html_content: HTML string

    Returns:
        Cleaned markdown text
    """
    if not html_content or not html_content.strip():
        return ""

    try:
        soup = BeautifulSoup(html_content, 'html.parser')

        # Extract text with some basic markdown formatting
        text_parts = []

        for element in soup.descendants:
            if isinstance(element, str):
                text = element.strip()
                if text:
                    text_parts.append(text)
            elif element.name == 'br':
                text_parts.append('\n')
            elif element.name in ['p', 'div']:
                if text_parts and text_parts[-1] != '\n':
                    text_parts.append('\n')

        # Join and clean up
        result = ' '.join(text_parts)
        # Clean up multiple spaces
        import re
        result = re.sub(r' +', ' ', result)
        # Clean up multiple newlines
        result = re.sub(r'\n\s*\n+', '\n\n', result)

        return result.strip()
    except Exception as e:
        logger.warning(f"Failed to parse HTML: {e}")
        return html_content


async def _fetch_all_qnas_async(project_name: str) -> List[Dict[str, Any]]:
    """
    Fetch all QnA pairs from Azure CQA asynchronously.

    Args:
        project_name: Azure QnA project name

    Returns:
        List of QnA dictionaries
    """
    print(f"\n{'='*80}")
    print(f"[QnA Sync] Starting fetch from project: {project_name}")
    print(f"{'='*80}\n")
    logger.info(f"[QnA Sync] Fetching all QnAs from project: {project_name}")

    all_qnas = []
    skip = 0
    batch_size = 100

    # Run in executor to avoid blocking
    loop = asyncio.get_event_loop()

    batch_num = 1
    while True:
        print(f"[QnA Sync] Fetching batch {batch_num} (skip={skip}, batch_size={batch_size})...")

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
            error_msg = result['error']
            print(f"[QnA Sync] ❌ ERROR: Failed to fetch QnAs: {error_msg}")
            logger.error(f"[QnA Sync] Failed to fetch QnAs: {error_msg}")
            break

        qnas = result.get("value", [])
        if not qnas:
            print(f"[QnA Sync] No more QnAs to fetch (empty batch)")
            break

        all_qnas.extend(qnas)
        print(f"[QnA Sync] ✓ Batch {batch_num} fetched: {len(qnas)} QnAs (Total: {len(all_qnas)})")
        skip += batch_size
        batch_num += 1

        # Check if there are more results
        if not result.get("nextLink"):
            print(f"[QnA Sync] No nextLink found, finished fetching")
            break

        # Small delay to avoid rate limiting
        await asyncio.sleep(0.1)

    print(f"\n[QnA Sync] ✅ Successfully fetched {len(all_qnas)} QnAs from {project_name}\n")
    logger.info(f"[QnA Sync] Fetched {len(all_qnas)} QnAs from {project_name}")
    return all_qnas


async def _write_qnas_to_md_async(qnas: List[Dict[str, Any]], md_file_path: Path) -> None:
    """
    Write QnA pairs to markdown file asynchronously.

    Format:
    **Q:** Question text here
    **A:** Answer text here

    ---

    Args:
        qnas: List of QnA dictionaries
        md_file_path: Path to markdown file
    """
    print(f"\n[QnA Sync] 📝 Writing {len(qnas)} QnAs to {md_file_path}")
    logger.info(f"[QnA Sync] Writing {len(qnas)} QnAs to {md_file_path}")

    # Build markdown content
    md_lines = []
    md_lines.append(f"# HR FAQ - Auto-generated from Azure CQA")
    md_lines.append(f"# Last updated: {datetime.utcnow().isoformat()}Z")
    md_lines.append("")

    total_qa_pairs = 0
    for idx, qna in enumerate(qnas, 1):
        questions = qna.get("questions", [])
        answer = qna.get("answer", "")
        qna_id = qna.get("id", "N/A")

        # Convert HTML answer to markdown text
        answer_text = _html_to_markdown_text(answer)

        # Write each question as a separate Q/A block
        for q_idx, question in enumerate(questions, 1):
            md_lines.append("**Q:** " + question.strip())
            md_lines.append("**A:** " + answer_text)
            md_lines.append("")
            md_lines.append("---")
            md_lines.append("")
            total_qa_pairs += 1

        if idx % 100 == 0:
            print(f"[QnA Sync]   Processed {idx}/{len(qnas)} QnAs...")

    print(f"[QnA Sync]   Total Q/A pairs written: {total_qa_pairs}")

    # Write to file asynchronously
    content = "\n".join(md_lines)

    # Ensure directory exists
    md_file_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"[QnA Sync]   Directory ensured: {md_file_path.parent}")

    # Write asynchronously
    print(f"[QnA Sync]   Writing to file...")
    async with aiofiles.open(md_file_path, 'w', encoding='utf-8') as f:
        await f.write(content)

    file_size = len(content.encode('utf-8')) / 1024  # KB
    print(f"[QnA Sync] ✅ Successfully wrote to {md_file_path} ({file_size:.1f} KB)\n")
    logger.info(f"[QnA Sync] Successfully wrote to {md_file_path}")


async def sync_qna_to_md_async(lang: str = "both") -> Dict[str, Any]:
    """
    Sync Azure CQA to markdown files asynchronously.

    Args:
        lang: Language to sync ("en", "ja", or "both")

    Returns:
        Dict with sync status
    """
    print(f"\n{'#'*80}")
    print(f"# QnA SYNC STARTED - Language: {lang}")
    print(f"{'#'*80}\n")
    logger.info(f"[QnA Sync] Starting sync for language: {lang}")

    results = {}

    try:
        if lang in ["en", "both"]:
            if AZURE_QNA_PROJECT_EN:
                print(f"[QnA Sync] 🇬🇧 Syncing English QnAs from project: {AZURE_QNA_PROJECT_EN}")
                logger.info(f"[QnA Sync] Syncing English QnAs from {AZURE_QNA_PROJECT_EN}")
                qnas_en = await _fetch_all_qnas_async(AZURE_QNA_PROJECT_EN)
                await _write_qnas_to_md_async(qnas_en, MD_FILE_EN)
                results["en"] = {
                    "status": "success",
                    "qna_count": len(qnas_en),
                    "file": str(MD_FILE_EN)
                }
                print(f"[QnA Sync] ✅ English sync completed: {len(qnas_en)} QnAs")
            else:
                print(f"[QnA Sync] ⚠️  English sync skipped: No project configured")
                results["en"] = {"status": "skipped", "reason": "No project configured"}

        if lang in ["ja", "both"]:
            if AZURE_QNA_PROJECT_JP:
                print(f"\n[QnA Sync] 🇯🇵 Syncing Japanese QnAs from project: {AZURE_QNA_PROJECT_JP}")
                logger.info(f"[QnA Sync] Syncing Japanese QnAs from {AZURE_QNA_PROJECT_JP}")
                qnas_jp = await _fetch_all_qnas_async(AZURE_QNA_PROJECT_JP)
                await _write_qnas_to_md_async(qnas_jp, MD_FILE_JP)
                results["ja"] = {
                    "status": "success",
                    "qna_count": len(qnas_jp),
                    "file": str(MD_FILE_JP)
                }
                print(f"[QnA Sync] ✅ Japanese sync completed: {len(qnas_jp)} QnAs")
            else:
                print(f"[QnA Sync] ⚠️  Japanese sync skipped: No project configured")
                results["ja"] = {"status": "skipped", "reason": "No project configured"}

        print(f"\n{'#'*80}")
        print(f"# QnA SYNC COMPLETED SUCCESSFULLY")
        print(f"# Results: {results}")
        print(f"{'#'*80}\n")
        logger.info(f"[QnA Sync] Sync completed: {results}")
        return {"success": True, "results": results}

    except Exception as e:
        print(f"\n{'#'*80}")
        print(f"# ❌ QnA SYNC FAILED")
        print(f"# Error: {str(e)}")
        print(f"{'#'*80}\n")
        logger.exception(f"[QnA Sync] Sync failed: {e}")
        return {"success": False, "error": str(e)}


async def _background_sync_task():
    """
    Background task that syncs QnA every 6 hours.
    """
    global _stop_sync

    print(f"\n[QnA Sync] 🔄 Background sync task started (6-hour interval)")
    logger.info("[QnA Sync] Starting background sync task (6-hour interval)")

    while not _stop_sync:
        try:
            # Wait 6 hours (21600 seconds)
            print(f"[QnA Sync] ⏰ Waiting 6 hours until next sync...")
            await asyncio.sleep(21600)

            if _stop_sync:
                print(f"[QnA Sync] Stop signal received, exiting background task")
                break

            print(f"\n[QnA Sync] ⏰ 6-hour timer elapsed, running scheduled sync...")
            logger.info("[QnA Sync] Running scheduled 6-hour sync")
            await sync_qna_to_md_async("both")

        except asyncio.CancelledError:
            print(f"[QnA Sync] Background sync task cancelled")
            logger.info("[QnA Sync] Background sync task cancelled")
            break
        except Exception as e:
            print(f"[QnA Sync] ❌ Background sync error: {e}")
            logger.exception(f"[QnA Sync] Background sync failed: {e}")
            # Continue running even if one sync fails
            print(f"[QnA Sync] Retrying in 1 minute...")
            await asyncio.sleep(60)  # Wait 1 minute before retrying


async def start_background_sync():
    """
    Start the background sync task.
    Called on application startup.
    """
    global _sync_task, _stop_sync

    if _sync_task and not _sync_task.done():
        print(f"[QnA Sync] ⚠️  Background sync already running, skipping startup")
        logger.warning("[QnA Sync] Background sync already running")
        return

    _stop_sync = False

    # Run initial sync immediately
    print(f"\n{'='*80}")
    print(f"[QnA Sync] 🚀 STARTUP: Running initial sync...")
    print(f"{'='*80}\n")
    logger.info("[QnA Sync] Running initial sync on startup")
    await sync_qna_to_md_async("both")

    # Start background task
    _sync_task = asyncio.create_task(_background_sync_task())
    print(f"[QnA Sync] ✅ Background sync task started\n")
    logger.info("[QnA Sync] Background sync task started")


async def stop_background_sync():
    """
    Stop the background sync task.
    Called on application shutdown.
    """
    global _sync_task, _stop_sync

    print(f"\n[QnA Sync] 🛑 SHUTDOWN: Stopping background sync task...")
    logger.info("[QnA Sync] Stopping background sync task")
    _stop_sync = True

    if _sync_task and not _sync_task.done():
        _sync_task.cancel()
        try:
            await _sync_task
        except asyncio.CancelledError:
            pass

    print(f"[QnA Sync] ✅ Background sync task stopped\n")
    logger.info("[QnA Sync] Background sync task stopped")


async def trigger_sync_on_change(lang: str = "en"):
    """
    Trigger a sync when QnA is added/edited/deleted.
    This is called after QnA CRUD operations.

    Args:
        lang: Language that was modified ("en" or "ja")
    """
    print(f"\n[QnA Sync] 🔔 TRIGGER: QnA changed in '{lang}', starting sync...")
    logger.info(f"[QnA Sync] Triggering sync due to QnA change in {lang}")

    # Run sync in background without waiting
    asyncio.create_task(sync_qna_to_md_async(lang))


__all__ = [
    "sync_qna_to_md_async",
    "start_background_sync",
    "stop_background_sync",
    "trigger_sync_on_change",
]
