"""
Upload TSV sources for Custom QnA (Language Studio) by staging them in Azure Blob Storage
and calling the `addSources` API.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions, ContentSettings
import argparse, json, os, requests, base64
import time


def _load_env() -> dict[str, str]:
    # Load .env file from backend/app directory
    env_path = Path(__file__).parent.parent / "app" / ".env"
    load_dotenv(dotenv_path=env_path)

    cfg = {
        "endpoint": os.getenv("AZURE_LANGUAGE_ENDPOINT"),
        "key": os.getenv("AZURE_LANGUAGE_KEY"),
        "project_en": os.getenv("LANG_PROJECT_EN"),
        "project_ja": os.getenv("LANG_PROJECT_JA"),
        "storage_account": os.getenv("AZURE_STORAGE_ACCOUNT"),
        "storage_container": os.getenv("AZURE_STORAGE_CONTAINER"),
        "storage_key": os.getenv("AZURE_STORAGE_KEY"),
    }
    missing = [name for name, value in cfg.items() if not value]
    if missing:
        raise RuntimeError(f"Missing env vars: {', '.join(missing)}")

    # Remove trailing slash from endpoint if present
    cfg["endpoint"] = cfg["endpoint"].rstrip("/")
    return cfg  # type: ignore[return-value]


def _resolve_project(lang: str, cfg: dict[str, str]) -> str:
    return cfg["project_en"] if lang.lower() == "en" else cfg["project_ja"]


def _upload_to_blob(local_file: Path, cfg: dict[str, str]) -> str:
    """Upload file to Azure Blob Storage using Azure SDK and generate SAS URL"""
    account = cfg["storage_account"]
    container = cfg["storage_container"]
    storage_key = cfg["storage_key"]
    blob_name = local_file.name

    # Create connection string
    connection_string = (
        f"DefaultEndpointsProtocol=https;"
        f"AccountName={account};"
        f"AccountKey={storage_key};"
        f"EndpointSuffix=core.windows.net"
    )

    # Upload blob using Azure SDK
    blob_service_client = BlobServiceClient.from_connection_string(connection_string)
    blob_client = blob_service_client.get_blob_client(container=container, blob=blob_name)

    with local_file.open("rb") as fp:
        blob_client.upload_blob(
            fp,
            overwrite=True,
            content_settings=ContentSettings(content_type="text/tab-separated-values")
        )

    # Generate SAS token for the blob (valid for 1 hour)
    sas_token = generate_blob_sas(
        account_name=account,
        container_name=container,
        blob_name=blob_name,
        account_key=storage_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.now(timezone.utc) + timedelta(hours=1)
    )

    # Return blob URL with SAS token
    blob_url = f"https://{account}.blob.core.windows.net/{container}/{blob_name}?{sas_token}"
    return blob_url


def _wait_for_operation(operation_url: str, headers: dict[str, str], max_wait: int = 300) -> dict:
    """Wait for async operation to complete."""
    start_time = time.time()
    last_status = None

    while time.time() - start_time < max_wait:
        resp = requests.get(operation_url, headers=headers, timeout=30)

        if resp.status_code != 200:
            return {"error": f"Failed to check operation status: {resp.status_code}", "details": resp.text}

        result = resp.json()
        status = result.get("status", "").lower()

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
            time.sleep(5)
        else:
            # Unknown status
            time.sleep(5)

    return {"error": "Operation timeout", "details": f"Operation did not complete within {max_wait} seconds"}


def _encode_answer_to_base64(answer: str) -> tuple[str, bool]:
    """
    Encode answer to base64 if it contains HTML, tables, or special formatting.

    Args:
        answer: The answer text to encode

    Returns:
        Tuple of (encoded_answer, was_encoded)
    """
    # Check if answer contains HTML, tables, or complex formatting
    html_indicators = ['<table', '<tr>', '<td>', '<th>', '<a href', '<div', '<span', '<p>', '<br', '&lt;', '&gt;', '&amp;']

    needs_encoding = any(indicator in answer.lower() for indicator in html_indicators)

    if needs_encoding:
        # Encode to base64 without truncation
        answer_bytes = answer.encode('utf-8')
        base64_encoded = base64.b64encode(answer_bytes).decode('ascii')
        return base64_encoded, True
    else:
        return answer, False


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

        resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=120)

        if resp.status_code not in (200, 202):
            print(f"  ❌ Failed: {resp.status_code} - {resp.text[:500]}")
            raise RuntimeError(f"Delete batch failed")

        operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

        if operation_location:
            print(f"    Waiting...")
            result = _wait_for_operation(operation_location, headers, max_wait=300)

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


def _load_tsv_file(file_path: Path) -> list[dict]:
    """
    Load TSV file and parse into QnA pairs.
    Encodes HTML/table content to base64 and chunks if needed.
    """
    import csv

    qnas = []
    encoded_count = 0
    chunked_count = 0

    with open(file_path, 'r', encoding='utf-8') as f:
        reader = csv.reader(f, delimiter='\t')
        for i, row in enumerate(reader, 1):
            if len(row) < 2:
                continue

            question = row[0].strip()
            answer = row[1].strip()

            if not question or not answer:
                continue

            # Truncate question to 1,000 characters (Azure limit)
            if len(question) > 1000:
                question = question[:1000]

            # Encode answer to base64 if it contains HTML/tables
            encoded_answer, was_encoded = _encode_answer_to_base64(answer)

            metadata = {}
            if was_encoded:
                metadata['base64_encoded'] = 'true'
                encoded_count += 1

            # Check if we need to chunk the answer
            chunks = _chunk_base64_answer(encoded_answer, chunk_size=20000)

            if len(chunks) == 1:
                # Single QnA - no chunking needed
                qna = {
                    "questions": [question],
                    "answer": encoded_answer,
                    "source": file_path.name,
                    "metadata": metadata
                }
                qnas.append(qna)
            else:
                # Multiple chunks needed
                chunked_count += 1
                for chunk_index, chunk in enumerate(chunks):
                    chunk_metadata = metadata.copy()
                    chunk_metadata['chunk_index'] = str(chunk_index)
                    chunk_metadata['chunk_total'] = str(len(chunks))
                    chunk_metadata['chunk_base'] = question

                    # For chunks after the first, append chunk number to question
                    if chunk_index == 0:
                        chunk_question = question
                    else:
                        chunk_question = f"{question} [part {chunk_index + 1}]"

                    qna = {
                        "questions": [chunk_question],
                        "answer": chunk,
                        "source": file_path.name,
                        "metadata": chunk_metadata
                    }
                    qnas.append(qna)

    if encoded_count > 0:
        print(f"  ✓ Encoded {encoded_count} answers with HTML/tables to base64")
    if chunked_count > 0:
        print(f"  ✓ Chunked {chunked_count} large answers into multiple QnAs")

    return qnas


def _call_add_sources(
    *,
    project: str,
    lang: str,
    blob_urls: list[tuple[str, str]],  # (blob_url, filename)
    cfg: dict[str, str],
    classify_structure: str,
) -> None:
    # Use PATCH /qnas with "add" to preserve markdown links
    url = f"{cfg['endpoint']}/language/query-knowledgebases/projects/{project}/qnas"
    headers = {
        "Ocp-Apim-Subscription-Key": cfg["key"],
        "Content-Type": "application/json",
    }
    params = {"api-version": "2021-10-01"}

    for blob_url, filename in blob_urls:
        print(f"\nDownloading '{filename}'...")
        file_resp = requests.get(blob_url, timeout=120)

        if file_resp.status_code != 200:
            raise RuntimeError(f"Failed to download: {file_resp.status_code}")

        # Save temp
        temp_file = Path(__file__).parent / f"temp_{filename}"
        temp_file.write_bytes(file_resp.content)

        # Parse TSV
        print(f"Parsing TSV...")
        qnas = _load_tsv_file(temp_file)
        print(f"Found {len(qnas)} QnA pairs")

        temp_file.unlink()

        if not qnas:
            continue

        # Add in batches
        batch_size = 100
        total_batches = (len(qnas) + batch_size - 1) // batch_size

        print(f"\nAdding {len(qnas)} QnAs in {total_batches} batch(es)...")

        for batch_num in range(total_batches):
            start_idx = batch_num * batch_size
            end_idx = min(start_idx + batch_size, len(qnas))
            batch_qnas = qnas[start_idx:end_idx]

            payload = [{"op": "add", "value": qna} for qna in batch_qnas]

            print(f"\n  Batch {batch_num + 1}/{total_batches}: {len(batch_qnas)} QnAs...")

            resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=120)

            if resp.status_code not in (200, 202):
                print(f"❌ Failed: {resp.status_code} - {resp.text[:500]}")
                raise RuntimeError(f"Batch failed")

            operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

            if operation_location:
                print(f"    Waiting...")
                result = _wait_for_operation(operation_location, headers, max_wait=300)

                if "error" in result:
                    print(f"    ❌ {result['error']}")
                    if "details" in result:
                        print(f"    {json.dumps(result['details'], indent=2)}")
                    raise RuntimeError(f"Batch operation failed")

                print(f"    ✓ Done")
            else:
                print(f"    ✓ Done (sync)")

        print(f"\n✓ Added all {len(qnas)} QnAs from '{filename}'")
        print(f"  Markdown links preserved!")


def upload_files(
    *,
    lang: str,
    files: Iterable[Path],
    classify_structure: str,
) -> None:
    cfg = _load_env()
    project = _resolve_project(lang, cfg)

    # Interactive prompt: Delete all existing QnAs before import?
    print("\n" + "="*80)
    print("Azure Custom QnA Upload Script")
    print("="*80)
    print(f"Project: {project}")
    print(f"Language: {lang}")
    print(f"Files to upload: {len(list(files))}")
    print("="*80)

    response = input("\nDelete all existing QnAs before importing? (yes/no): ").strip().lower()

    if response == 'yes':
        _delete_all_qnas(project, cfg)
    else:
        print("\n✓ Keeping existing QnAs. New QnAs will be added.\n")

    staged_urls: list[tuple[str, str]] = []
    for file_path in files:
        if not file_path.exists():
            raise FileNotFoundError(file_path)
        blob_url = _upload_to_blob(file_path, cfg)
        staged_urls.append((blob_url, file_path.name))
        print(f"Uploaded '{file_path}' to blob '{blob_url}'.")
    _call_add_sources(
        project=project,
        lang=lang,
        blob_urls=staged_urls,
        cfg=cfg,
        classify_structure=classify_structure,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Upload TSV sources for Language Studio Custom QnA."
    )
    parser.add_argument(
        "--lang", choices=["en", "ja"], required=True, help="Target project language."
    )
    parser.add_argument(
        "--files",
        nargs="+",
        type=Path,
        required=True,
        help="Local TSV files to upload.",
    )
    parser.add_argument(
        "--classify-file-structure",
        default="auto",
        help="Classification ID for file structure (default: auto).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    upload_files(
        lang=args.lang,
        files=args.files,
        classify_structure=args.classify_file_structure,
    )


if __name__ == "__main__":
    main()
