"""
Upload TSV sources for Custom QnA (Language Studio) by staging them in Azure Blob Storage
and calling the `addSources` API.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Iterable

import requests
from dotenv import load_dotenv


def _load_env() -> dict[str, str]:
    load_dotenv()
    cfg = {
        "region": os.getenv("AZURE_LANGUAGE_REGION"),
        "key": os.getenv("AZURE_LANGUAGE_KEY"),
        "project_en": os.getenv("LANG_PROJECT_EN"),
        "project_ja": os.getenv("LANG_PROJECT_JA"),
        "storage_account": os.getenv("AZURE_STORAGE_ACCOUNT"),
        "storage_container": os.getenv("AZURE_STORAGE_CONTAINER"),
        "storage_sas_token": os.getenv("AZURE_STORAGE_SAS_TOKEN"),
    }
    missing = [name for name, value in cfg.items() if not value]
    if missing:
        raise RuntimeError(f"Missing env vars: {', '.join(missing)}")

    authoring_base = f"https://{cfg['region']}.api.cognitive.microsoft.com"
    cfg["authoring_base"] = authoring_base
    return cfg  # type: ignore[return-value]


def _resolve_project(lang: str, cfg: dict[str, str]) -> str:
    return cfg["project_en"] if lang.lower() == "en" else cfg["project_ja"]


def _upload_to_blob(local_file: Path, cfg: dict[str, str]) -> str:
    account = cfg["storage_account"]
    container = cfg["storage_container"]
    sas_token = cfg["storage_sas_token"].lstrip("?")
    blob_name = local_file.name
    blob_url = f"https://{account}.blob.core.windows.net/{container}/{blob_name}"
    put_url = f"{blob_url}?{sas_token}"

    with local_file.open("rb") as fp:
        data = fp.read()

    resp = requests.put(
        put_url,
        headers={
            "x-ms-blob-type": "BlockBlob",
            "Content-Type": "text/tab-separated-values",
        },
        data=data,
        timeout=120,
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(
            f"Blob upload failed for {local_file} ({resp.status_code}): {resp.text}"
        )
    return blob_url


def _call_add_sources(
    *,
    project: str,
    lang: str,
    blob_urls: list[str],
    cfg: dict[str, str],
    classify_structure: str,
) -> None:
    url = (
        f"{cfg['authoring_base']}/language/query-knowledgebases/projects/"
        f"{project}:addSources?api-version=2023-04-01"
    )
    payload = {
        "value": [
            {
                "sourceUri": blob_url,
                "displayName": Path(blob_url).name,
                "sourceKind": "file",
                "fileFormat": "tsv",
                "classificationId": classify_structure,
            }
            for blob_url in blob_urls
        ]
    }
    headers = {
        "Ocp-Apim-Subscription-Key": cfg["key"],
        "Content-Type": "application/json",
    }
    resp = requests.post(url, headers=headers, data=json.dumps(payload), timeout=120)
    if resp.status_code not in (200, 202):
        raise RuntimeError(
            f"addSources failed ({resp.status_code}): {resp.text}"
        )
    print(f"Queued addSources for project '{project}' ({lang}).")


def upload_files(
    *,
    lang: str,
    files: Iterable[Path],
    classify_structure: str,
) -> None:
    cfg = _load_env()
    project = _resolve_project(lang, cfg)
    staged_urls: list[str] = []
    for file_path in files:
        if not file_path.exists():
            raise FileNotFoundError(file_path)
        blob_url = _upload_to_blob(file_path, cfg)
        staged_urls.append(blob_url)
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
