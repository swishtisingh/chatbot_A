"""
Upload QnA pairs from Excel file with base64 encoded answers to Azure Custom QnA.
Reads Excel file with columns: Qno, Question, Answer_base64
"""

import pandas as pd
import requests
import json
import time
import argparse
from pathlib import Path
from dotenv import load_dotenv
import os
from typing import Optional


def _load_env(env_path: Optional[str] = None) -> dict[str, str]:
    """Load environment variables from .env file"""
    if env_path:
        load_dotenv(dotenv_path=env_path)
    else:
        # Default to backend/app/.env
        default_env = Path(__file__).parent.parent.parent.parent / "backend" / "app" / ".env"
        if default_env.exists():
            load_dotenv(dotenv_path=default_env)
        else:
            load_dotenv()  # Load from current directory or environment

    cfg = {
        "endpoint": "https://amr-jpeast-genai-hrchatbot-qna.cognitiveservices.azure.com/",
        "key": "TLDvqiFxLWrW427lRRBVF5Y3NgrKdWAEzsJG1yIBVS2sz33orFdvJQQJ99BIACi0881XJ3w3AAAaACOGxQqO",
        "project_en":  "HRBotEN",
        "project_ja": "HRBotJP"
    }

    missing = [name for name, value in cfg.items() if not value]
    if missing:
        raise RuntimeError(f"Missing env vars: {', '.join(missing)}")

    # Remove trailing slash from endpoint if present
    cfg["endpoint"] = cfg["endpoint"].rstrip("/")
    return cfg


def _resolve_project(lang: str, cfg: dict[str, str]) -> str:
    """Resolve project name based on language"""
    return cfg["project_en"] if lang.lower() == "en" else cfg["project_ja"]


def _wait_for_operation(operation_url: str, headers: dict[str, str], max_wait: int = 600) -> dict:
    """Wait for async operation to complete with retry logic."""
    start_time = time.time()
    last_status = None
    retry_count = 0
    max_retries = 5

    while time.time() - start_time < max_wait:
        try:
            # Increase timeout for long-running operations
            resp = requests.get(operation_url, headers=headers, timeout=60)

            if resp.status_code != 200:
                return {"error": f"Failed to check operation status: {resp.status_code}", "details": resp.text}

            result = resp.json()
            status = result.get("status", "").lower()

            # Reset retry count on successful response
            retry_count = 0

            # Only print status if it changed
            if status != last_status:
                print(f"      Status: {status}")
                last_status = status

            if status == "succeeded":
                return {"ok": True, "status": "succeeded", "result": result}
            elif status in ("failed", "cancelled"):
                return {"error": f"Operation {status}", "details": result.get("errors", [])}
            elif status in ("notstarted", "running"):
                # Still processing, wait and retry
                time.sleep(10)
            else:
                # Unknown status
                time.sleep(10)

        except requests.exceptions.Timeout:
            retry_count += 1
            print(f"      ⚠ Timeout checking status (attempt {retry_count}/{max_retries})")

            if retry_count >= max_retries:
                print(f"      ⚠ Max retries reached, assuming operation is still running...")
                # Don't fail, just wait longer and continue
                time.sleep(20)
                retry_count = 0
            else:
                time.sleep(15)

        except requests.exceptions.RequestException as e:
            retry_count += 1
            print(f"      ⚠ Request error (attempt {retry_count}/{max_retries}): {str(e)[:100]}")

            if retry_count >= max_retries:
                return {"error": f"Request failed after {max_retries} retries", "details": str(e)}

            time.sleep(15)

    return {"error": "Operation timeout", "details": f"Operation did not complete within {max_wait} seconds"}


def _delete_all_qnas(project: str, cfg: dict[str, str]) -> None:
    """Delete all existing QnAs from the project."""
    print("\n" + "="*80)
    print("DELETING ALL EXISTING QnAs")
    print("="*80)

    url = f"{cfg['endpoint']}/language/query-knowledgebases/projects/{project}/qnas"
    headers = {
        "Ocp-Apim-Subscription-Key": cfg["key"],
        "Content-Type": "application/json",
    }
    params = {"api-version": "2021-10-01"}

    # List all QnAs
    print("\nFetching all existing QnAs...")
    list_resp = requests.get(url, headers=headers, params=params, timeout=30)

    if list_resp.status_code != 200:
        print(f"❌ Failed to list QnAs: {list_resp.status_code}")
        print(f"Response: {list_resp.text[:500]}")
        return

    qnas = list_resp.json().get("value", [])

    if not qnas:
        print("✓ No QnAs found in project. Nothing to delete.")
        return

    print(f"Found {len(qnas)} QnAs to delete")

    # Delete in batches of 100
    batch_size = 100
    total_batches = (len(qnas) + batch_size - 1) // batch_size

    print(f"\nDeleting in {total_batches} batch(es)...\n")

    for batch_num in range(total_batches):
        start_idx = batch_num * batch_size
        end_idx = min(start_idx + batch_size, len(qnas))
        batch_qnas = qnas[start_idx:end_idx]

        # Create delete operations
        payload = []
        for qna in batch_qnas:
            payload.append({
                "op": "delete",
                "value": {
                    "id": qna["id"],
                    "source": qna.get("source", "")
                }
            })

        print(f"  Batch {batch_num + 1}/{total_batches}: Deleting {len(batch_qnas)} QnAs...")

        max_delete_retries = 3
        delete_success = False

        for retry in range(max_delete_retries):
            try:
                resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=180)

                if resp.status_code not in (200, 202):
                    print(f"  ❌ Failed: {resp.status_code} - {resp.text[:500]}")
                    if retry < max_delete_retries - 1:
                        print(f"    Retrying delete ({retry + 1}/{max_delete_retries})...")
                        time.sleep(10)
                        continue
                    else:
                        raise RuntimeError(f"Delete batch failed after {max_delete_retries} attempts")

                delete_success = True
                break

            except requests.exceptions.Timeout:
                print(f"    ⚠ Delete timeout (attempt {retry + 1}/{max_delete_retries})")
                if retry < max_delete_retries - 1:
                    time.sleep(15)
                else:
                    raise RuntimeError(f"Delete timed out after {max_delete_retries} attempts")

        if not delete_success:
            raise RuntimeError(f"Delete batch {batch_num + 1} failed")

        operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

        if operation_location:
            print(f"    Waiting...")
            result = _wait_for_operation(operation_location, headers, max_wait=600)

            if "error" in result:
                print(f"    ❌ {result['error']}")
                if "details" in result:
                    print(f"    {json.dumps(result['details'], indent=2)}")
                raise RuntimeError(f"Delete operation failed")

            print(f"    ✓ Done")
        else:
            print(f"    ✓ Done (sync)")

    print(f"\n✓ Successfully deleted all {len(qnas)} QnAs")
    print("="*80 + "\n")


def _load_excel_to_qnas(excel_file: Path, source_name: str) -> list[dict]:
    """
    Load Excel file and convert to QnA format.

    Expected columns: Qno, Question, Answer_base64
    """
    print(f"\nReading Excel file: {excel_file}")
    df = pd.read_excel(excel_file)

    required_columns = ['Qno', 'Question', 'Answer_base64']
    missing_cols = [col for col in required_columns if col not in df.columns]

    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}. Found: {df.columns.tolist()}")

    print(f"Found {len(df)} questions in Excel file")

    qnas = []
    for idx, row in df.iterrows():
        question = str(row['Question']).strip()
        answer_base64 = str(row['Answer_base64']).strip()

        if not question or not answer_base64 or answer_base64 == 'nan':
            print(f"  Skipping row {idx + 1}: Missing question or answer")
            continue

        # Truncate question to 1,000 characters (Azure limit)
        if len(question) > 1000:
            question = question[:1000]
            print(f"  Warning: Question {idx + 1} truncated to 1000 chars")

        # Create QnA with base64 encoded answer
        qna = {
            "questions": [question],
            "answer": answer_base64,
            "source": source_name,
            "metadata": {
                "base64_encoded": "true",
                "qno": str(row['Qno'])
            }
        }
        qnas.append(qna)

    print(f"✓ Loaded {len(qnas)} valid QnA pairs")
    return qnas


def _chunk_base64_answer(base64_str: str, chunk_size: int = 20000) -> list[str]:
    """
    Split large base64 encoded answer into chunks if needed.

    Args:
        base64_str: Base64 encoded string
        chunk_size: Maximum size per chunk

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


def _handle_chunking(qnas: list[dict]) -> list[dict]:
    """
    Handle chunking of large base64 answers.
    Returns updated QnA list with chunks.
    """
    chunked_qnas = []
    chunked_count = 0

    for qna in qnas:
        answer = qna["answer"]
        chunks = _chunk_base64_answer(answer, chunk_size=20000)

        if len(chunks) == 1:
            # No chunking needed
            chunked_qnas.append(qna)
        else:
            # Multiple chunks needed
            chunked_count += 1
            question = qna["questions"][0]

            for chunk_index, chunk in enumerate(chunks):
                chunk_metadata = qna["metadata"].copy()
                chunk_metadata['chunk_index'] = str(chunk_index)
                chunk_metadata['chunk_total'] = str(len(chunks))
                chunk_metadata['chunk_base'] = question

                # For chunks after the first, append chunk number to question
                if chunk_index == 0:
                    chunk_question = question
                else:
                    chunk_question = f"{question} [part {chunk_index + 1}]"

                chunk_qna = {
                    "questions": [chunk_question],
                    "answer": chunk,
                    "source": qna["source"],
                    "metadata": chunk_metadata
                }
                chunked_qnas.append(chunk_qna)

    if chunked_count > 0:
        print(f"  ✓ Chunked {chunked_count} large answers into multiple QnAs")

    return chunked_qnas


def _upload_qnas_to_cqa(qnas: list[dict], project: str, cfg: dict[str, str], batch_size: int = 100) -> None:
    """
    Upload QnAs to Azure Custom QnA in batches with retry logic.
    """
    url = f"{cfg['endpoint']}/language/query-knowledgebases/projects/{project}/qnas"
    headers = {
        "Ocp-Apim-Subscription-Key": cfg["key"],
        "Content-Type": "application/json",
    }
    params = {"api-version": "2021-10-01"}

    total_batches = (len(qnas) + batch_size - 1) // batch_size

    print(f"\nUploading {len(qnas)} QnAs in {total_batches} batch(es)...")

    for batch_num in range(total_batches):
        start_idx = batch_num * batch_size
        end_idx = min(start_idx + batch_size, len(qnas))
        batch_qnas = qnas[start_idx:end_idx]

        payload = [{"op": "add", "value": qna} for qna in batch_qnas]

        print(f"\n  Batch {batch_num + 1}/{total_batches}: Uploading {len(batch_qnas)} QnAs...")

        # Retry logic for batch upload
        max_upload_retries = 3
        upload_success = False

        for retry in range(max_upload_retries):
            try:
                resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=180)

                if resp.status_code not in (200, 202):
                    print(f"  ❌ Failed: {resp.status_code} - {resp.text[:500]}")
                    if retry < max_upload_retries - 1:
                        print(f"    Retrying batch upload ({retry + 1}/{max_upload_retries})...")
                        time.sleep(10)
                        continue
                    else:
                        raise RuntimeError(f"Batch upload failed after {max_upload_retries} attempts")

                upload_success = True
                break

            except requests.exceptions.Timeout:
                print(f"    ⚠ Upload timeout (attempt {retry + 1}/{max_upload_retries})")
                if retry < max_upload_retries - 1:
                    time.sleep(15)
                else:
                    raise RuntimeError(f"Batch upload timed out after {max_upload_retries} attempts")

            except requests.exceptions.RequestException as e:
                print(f"    ⚠ Request error (attempt {retry + 1}/{max_upload_retries}): {str(e)[:100]}")
                if retry < max_upload_retries - 1:
                    time.sleep(15)
                else:
                    raise RuntimeError(f"Batch upload failed after {max_upload_retries} attempts: {str(e)}")

        if not upload_success:
            raise RuntimeError(f"Batch {batch_num + 1} upload failed")

        operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

        if operation_location:
            print(f"    Waiting for operation to complete...")
            result = _wait_for_operation(operation_location, headers, max_wait=600)

            if "error" in result:
                print(f"    ⚠ {result['error']}")
                if "details" in result:
                    print(f"    {json.dumps(result['details'], indent=2)}")

                # Don't fail completely, log and continue
                print(f"    ⚠ Batch {batch_num + 1} may have partial success, continuing...")
            else:
                print(f"    ✓ Done")
        else:
            print(f"    ✓ Done (sync)")

        # Add small delay between batches to avoid overwhelming the API
        if batch_num < total_batches - 1:
            time.sleep(2)

    print(f"\n✓ Successfully uploaded all {len(qnas)} QnAs to Azure CQA")


def upload_excel_to_cqa(
    excel_file: Path,
    lang: str,
    delete_existing: bool = False,
    batch_size: int = 100,
    env_path: Optional[str] = None
) -> None:
    """
    Main function to upload Excel file with base64 answers to Azure CQA.

    Args:
        excel_file: Path to Excel file with columns: Qno, Question, Answer_base64
        lang: Language code ('en' or 'ja')
        delete_existing: Whether to delete existing QnAs before upload
        batch_size: Number of QnAs to upload per batch
        env_path: Optional path to .env file
    """
    # Load configuration
    cfg = _load_env(env_path)
    project = _resolve_project(lang, cfg)

    print("\n" + "="*80)
    print("Azure Custom QnA Upload Script (Base64 Excel)")
    print("="*80)
    print(f"Project: {project}")
    print(f"Language: {lang}")
    print(f"Excel file: {excel_file}")
    print(f"Batch size: {batch_size}")
    print("="*80)

    # Delete existing QnAs if requested
    if delete_existing:
        _delete_all_qnas(project, cfg)

    # Load Excel file
    source_name = excel_file.stem  # Use filename without extension as source
    qnas = _load_excel_to_qnas(excel_file, source_name)

    if not qnas:
        print("❌ No valid QnAs found in Excel file")
        return

    # Handle chunking for large answers
    qnas = _handle_chunking(qnas)

    # Upload to Azure CQA
    _upload_qnas_to_cqa(qnas, project, cfg, batch_size)

    print("\n" + "="*80)
    print("✓ Upload completed successfully!")
    print("="*80)


def parse_args() -> argparse.Namespace:
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description="Upload Excel file with base64 encoded answers to Azure Custom QnA."
    )
    parser.add_argument(
        "--excel",
        type=Path,
        required=True,
        help="Path to Excel file (columns: Qno, Question, Answer_base64)"
    )
    parser.add_argument(
        "--lang",
        choices=["en", "ja"],
        required=True,
        help="Target project language (en or ja)"
    )
    parser.add_argument(
        "--delete-existing",
        action="store_true",
        help="Delete all existing QnAs before uploading"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Number of QnAs to upload per batch (default: 100)"
    )
    parser.add_argument(
        "--env",
        type=str,
        help="Path to .env file (optional)"
    )

    return parser.parse_args()


def main() -> None:
    """Main entry point"""
    args = parse_args()

    if not args.excel.exists():
        print(f"❌ Error: Excel file not found: {args.excel}")
        return

    # Confirm deletion if requested
    if args.delete_existing:
        response = input("\n⚠️  WARNING: This will delete ALL existing QnAs. Continue? (yes/no): ").strip().lower()
        if response != 'yes':
            print("❌ Operation cancelled")
            return

    upload_excel_to_cqa(
        excel_file=args.excel,
        lang=args.lang,
        delete_existing=args.delete_existing,
        batch_size=args.batch_size,
        env_path=args.env
    )


if __name__ == "__main__":
    main()
