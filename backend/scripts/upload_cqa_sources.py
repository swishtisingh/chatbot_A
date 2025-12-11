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
import argparse, json, os, requests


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


def _call_add_sources(
    *,
    project: str,
    lang: str,
    blob_urls: list[tuple[str, str]],  # (blob_url, filename)
    cfg: dict[str, str],
    classify_structure: str,
) -> None:
    # For TSV files, use the :import endpoint with format=tsv
    url = (
        f"{cfg['endpoint']}/language/query-knowledgebases/projects/"
        f"{project}/:import?api-version=2021-10-01&format=tsv"
    )

    headers = {
        "Ocp-Apim-Subscription-Key": cfg["key"],
        "Content-Type": "application/json",
    }

    # Import each TSV file separately
    for blob_url, filename in blob_urls:
        payload = {
            "fileUri": blob_url
        }

        print(f"DEBUG: Importing TSV file: {filename}")
        print(f"DEBUG: Calling URL: {url}")
        print(f"DEBUG: Payload: {json.dumps(payload, indent=2)}")

        resp = requests.post(url, headers=headers, data=json.dumps(payload), timeout=120)

        print(f"DEBUG: Response status: {resp.status_code}")
        print(f"DEBUG: Response headers: {dict(resp.headers)}")
        print(f"DEBUG: Response: {resp.text}")

        if resp.status_code not in (200, 202):
            raise RuntimeError(
                f"Import failed for '{filename}' ({resp.status_code}): {resp.text}"
            )

        # Check for operation location header
        if "operation-location" in resp.headers:
            print(f"Job queued for '{filename}'. Track status at: {resp.headers['operation-location']}")

        print(f"Successfully queued import for '{filename}' in project '{project}' ({lang}).")


def upload_files(
    *,
    lang: str,
    files: Iterable[Path],
    classify_structure: str,
) -> None:
    cfg = _load_env()
    project = _resolve_project(lang, cfg)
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
