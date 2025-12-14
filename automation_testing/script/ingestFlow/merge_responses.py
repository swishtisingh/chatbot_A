#!/usr/bin/env python3
"""Merge chatbot test results with Cognigy responses for shared questions."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

import pandas as pd


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Find questions common to both chatbot test results and Cognigy responses, "
            "ensuring the question text matches exactly after normalization."
        )
    )
    parser.add_argument("cognigy_file", help="Path to HR_CHATBOT_COGNIGY_RESPONSE.xlsx")
    parser.add_argument("chatbot_file", help="Path to chatbot_test_results_en.xlsx")
    parser.add_argument(
        "-o",
        "--output",
        default="automation_testing/script/nonBtnFlow/common_questions.xlsx",
        help="Output Excel file path (default: automation_testing/script/nonBtnFlow/common_questions.xlsx)",
    )
    return parser.parse_args(argv)


def normalize(text: str) -> str:
    if text is None:
        return ""
    condensed = " ".join(str(text).split())
    return condensed.strip().lower()


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    cognigy_path = Path(args.cognigy_file)
    chatbot_path = Path(args.chatbot_file)

    cognigy_df = pd.read_excel(cognigy_path)
    chatbot_df = pd.read_excel(chatbot_path)

    cognigy_df = cognigy_df.rename(columns=lambda col: col.strip())
    chatbot_df = chatbot_df.rename(columns=lambda col: col.strip())

    cognigy_df["__question_norm"] = cognigy_df["Query"].map(normalize)
    chatbot_df["__question_norm"] = chatbot_df["Question"].map(normalize)

    merged = pd.merge(
        chatbot_df,
        cognigy_df,
        left_on="__question_norm",
        right_on="__question_norm",
        how="inner",
    )

    # Ensure the original question text matches once normalized.
    mismatched = merged[
        merged["Question"].map(lambda x: normalize(x))
        != merged["Query"].map(lambda x: normalize(x))
    ]
    if not mismatched.empty:
        print("Found questions that do not match exactly:", file=sys.stderr)
        print(mismatched[["Question", "Query"]], file=sys.stderr)
        return 1

    output_df = merged[
        [
            "Qno",
            "Question",
            "Answer from Team",
            "Answer from our chatbot",
            "Actual Congnigy Response",
        ]
    ].rename(columns={"Actual Congnigy Response": "Answer of Alok"})

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_df.to_excel(output_path, index=False)
    print(f"Wrote {len(output_df)} rows to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

