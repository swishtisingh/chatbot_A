#!/usr/bin/env python3
"""Extract Q/A pairs from intent JSON and store answers as base64 strings in Excel."""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
from typing import Iterable, List, Sequence

import pandas as pd


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Read a Main_intents JSON file, extract example sentences as questions, "
            "encode the intent replies (defaultReply.text) as base64, and write an Excel sheet."
        )
    )
    parser.add_argument(
        "source",
        help="Path to the Main_intents_*.json file",
    )
    parser.add_argument(
        "-o",
        "--output",
        help=(
            "Destination Excel file. Defaults to automation_testing/data/<source basename>_base64.xlsx"
        ),
    )
    return parser.parse_args(argv)


def normalize_answer(entry: dict) -> str:
    """Return the combined default reply text for an intent."""
    reply = entry.get("defaultReply", {})
    text_field = reply.get("text")
    if isinstance(text_field, list):
        parts: List[str] = [part for part in text_field if isinstance(part, str)]
        return "".join(parts).strip()
    if isinstance(text_field, str):
        return text_field.strip()
    return ""


def to_base64(value: str) -> str:
    """Encode text as base64 (UTF-8)."""
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


def build_rows(data: List[dict]) -> List[dict]:
    """Convert JSON entries into flat rows."""
    rows: List[dict] = []
    qno = 1
    for entry in data:
        if not isinstance(entry, dict):
            continue
        answer_text = normalize_answer(entry)
        answer_b64 = to_base64(answer_text) if answer_text else ""
        for question in entry.get("exampleSentences") or []:
            if not isinstance(question, str):
                continue
            question_text = question.strip()
            if not question_text:
                continue
            rows.append(
                {
                    "Qno": qno,
                    "Question": question_text,
                    "Answer_base64": answer_b64,
                }
            )
            qno += 1
    return rows


def determine_output_path(source_path: Path, override: str | None) -> Path:
    if override:
        return Path(override)
    data_dir = Path("automation_testing/data")
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / f"{source_path.stem}_base64.xlsx"


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    source_path = Path(args.source)
    if not source_path.exists():
        raise SystemExit(f"Input file not found: {source_path}")

    data = json.loads(source_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit("Expected the source JSON to contain a list of intents.")

    rows = build_rows(data)
    df = pd.DataFrame(rows, columns=["Qno", "Question", "Answer_base64"])

    output_path = determine_output_path(source_path, args.output)
    df.to_excel(output_path, index=False)
    print(f"Wrote {len(df)} rows to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

