from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = BASE_DIR / ".env"
load_dotenv(ENV_PATH)


def _resolve(path: str) -> str:
    if not path:
        return ""
    path = path.strip()
    return path if path.startswith("/") else str((BASE_DIR / path).resolve())


DEFAULT_LANG = os.getenv("DEFAULT_LANG", "en")
AZURE_QNA_ENDPOINT = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
AZURE_QNA_KEY = os.getenv("AZURE_QNA_KEY", "")
AZURE_QNA_PROJECT_EN = os.getenv("AZURE_QNA_PROJECT_EN", "")
AZURE_QNA_PROJECT_JP = os.getenv("AZURE_QNA_PROJECT_JP", "")
AZURE_QNA_DEPLOYMENT = os.getenv("AZURE_QNA_DEPLOYMENT", "production")

CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.80"))
TOP_K = int(os.getenv("TOP_K", "3"))
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*")

SUGGEST_TSV_EN = _resolve(os.getenv("SUGGEST_TSV_EN", ""))
SUGGEST_TSV_JP = _resolve(os.getenv("SUGGEST_TSV_JP", ""))
SUGGEST_SOURCE = os.getenv("SUGGEST_SOURCE", "tsv").strip().lower()
SUGGEST_QNA_REFRESH_SECONDS = int(os.getenv("SUGGEST_QNA_REFRESH_SECONDS", "30"))

APP_VERSION = "2.1.0"


__all__ = [
    "ALLOWED_ORIGINS",
    "AZURE_QNA_DEPLOYMENT",
    "AZURE_QNA_ENDPOINT",
    "AZURE_QNA_KEY",
    "AZURE_QNA_PROJECT_EN",
    "AZURE_QNA_PROJECT_JP",
    "APP_VERSION",
    "BASE_DIR",
    "CONFIDENCE_THRESHOLD",
    "DEFAULT_LANG",
    "SUGGEST_SOURCE",
    "SUGGEST_QNA_REFRESH_SECONDS",
    "SUGGEST_TSV_EN",
    "SUGGEST_TSV_JP",
    "TOP_K",
]
