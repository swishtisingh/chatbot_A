#!/usr/bin/env python3
"""Convert intent JSON data into pipe-delimited Q|A rows."""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
from typing import Iterable, List, Tuple

Row = Tuple[str, str]


def _collapse_whitespace(value: str) -> str:
    """Condense consecutive whitespace (including newlines) into single spaces."""
    return re.sub(r"\s+", " ", value.replace("\r", " ")).strip()


def _format_rows(entry: dict) -> List[Row]:
    """Return structured question/answer rows for a single intent entry."""
    answers = entry.get("defaultReply", {}).get("text") or []
    answer_parts: List[str] = [
        part for part in answers if isinstance(part, str) and part.strip()
    ]
    if not answer_parts:
        return []

    answer_text = _collapse_whitespace(" ".join(answer_parts))
    if not answer_text:
        return []

    questions = entry.get("exampleSentences") or []
    if not questions:
        fallback = entry.get("name", "").strip()
        questions = [fallback] if fallback else []

    rows: List[Row] = []
    for question in questions:
        if not isinstance(question, str):
            continue
        question_text = _collapse_whitespace(question)
        if not question_text:
            continue
        rows.append((question_text, answer_text))

    return rows


def convert(source: pathlib.Path) -> List[Row]:
    """Parse the provided JSON file and return rendered rows."""
    data = json.loads(source.read_text(encoding="utf-8"))
    rows: List[Row] = []
    for entry in data if isinstance(data, list) else [data]:
        if not isinstance(entry, dict):
            continue
        rows.extend(_format_rows(entry))
    return rows


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Convert intent JSON into 'question | answer' rows."
    )
    parser.add_argument(
        "source",
        nargs="?",
        default="/Users/abhishek/Desktop/HR-chatbot/automation_testing/json/nonBtnFlow/chitchat.json",
        help="Path to the input JSON file (default: automation_testing/Main_intents_en.json)",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Optional path to write the output (defaults to stdout)",
    )
    parser.add_argument(
        "--excel",
        help="Optional path to write an Excel file with Question/Answer columns",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    source_path = pathlib.Path(args.source)
    if not source_path.exists():
        parser.error(f"Input file not found: {source_path}")

    rows = convert(source_path)
    text_rows = [f"{question} | {answer}" for question, answer in rows]
    output_text = "\n".join(text_rows)

    if args.output:
        pathlib.Path(args.output).write_text(output_text, encoding="utf-8")
    elif not args.excel:
        try:
            print(output_text)
        except BrokenPipeError:
            return 0

    if args.excel:
        import pandas as pd

        df = pd.DataFrame(rows, columns=["Question", "Answer"])
        df.to_excel(args.excel, index=False)

    return 0


if __name__ == "__main__":
    sys.exit(main())
