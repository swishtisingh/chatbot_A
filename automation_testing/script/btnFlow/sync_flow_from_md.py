#!/usr/bin/env python3
"""Sync button-flow JSON questions with answers extracted from a Markdown FAQ."""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
import re


WIKI_LINK_RE = re.compile(r"\[\[(.*?)(?:\|(.*?))?\]\]")
QA_BLOCK_RE = re.compile(
    r"\*\*Q:\*\*\s*(.*?)\s*(?:\r?\n)+\*\*A:\*\*\s*(.*?)(?=(?:\r?\n)+---|\Z)",
    re.S,
)

FIELDS_TO_REMOVE = ("sub_category_description", "description", "global_description")


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Clean a flow JSON file (remove unused description fields) and populate "
            "each question with answers parsed from a Markdown FAQ."
        )
    )
    parser.add_argument("json_file", help="Path to the flow JSON file to update")
    parser.add_argument("md_file", help="Path to the Markdown FAQ containing Q/A pairs")
    parser.add_argument(
        "-o",
        "--output",
        help="Optional output path (defaults to overwriting the JSON input)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.6,
        help="Similarity ratio (0-1) required for fuzzy question matches (default: 0.6)",
    )
    parser.add_argument(
        "--map",
        dest="map_file",
        help=(
            "Optional JSON file mapping question text in the flow to question text in the Markdown "
            "source when no direct or fuzzy match exists (format: {\"flow question\": \"faq question\"})"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run the matching logic and report statistics without writing output",
    )
    return parser.parse_args(argv)


def strip_wiki_links(text: str) -> str:
    """Replace wiki-style [[key|value]] patterns with their display text."""

    def repl(match: re.Match[str]) -> str:
        target = match.group(1) or match.group(2) or ""
        return target.strip()

    return WIKI_LINK_RE.sub(repl, text)


def normalize_question(text: str) -> str:
    """Normalize question text for matching."""
    if not text:
        return ""
    stripped = strip_wiki_links(text)
    stripped = re.sub(r"\s+", " ", stripped).strip()
    stripped = stripped.rstrip(" .!?")
    stripped = stripped.replace("’", "'")
    return stripped.lower()


def load_manual_map(path: Optional[str]) -> Dict[str, str]:
    """Load manual overrides mapping flow questions to FAQ questions."""
    if not path:
        return {}
    mapping_path = Path(path)
    data = json.loads(mapping_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Manual map should be a JSON object: {mapping_path}")

    mapping: Dict[str, str] = {}
    for key, value in data.items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise ValueError("Manual map entries must be strings")
        mapping[normalize_question(key)] = normalize_question(value)
    return mapping


def load_md_questions(md_path: Path) -> List[Tuple[str, str, str]]:
    """Return list of (normalized_question, original_question, answer_html)."""
    text = md_path.read_text(encoding="utf-8")
    entries: List[Tuple[str, str, str]] = []

    for match in QA_BLOCK_RE.finditer(text):
        question_block = match.group(1).strip()
        answer = match.group(2).strip()

        # Split sections that contain multiple **Q:** entries before a shared answer.
        question_variants = re.split(r"\*\*Q:\*\*\s*", question_block)
        if question_variants:
            # The first element already excludes the **Q:** prefix from the regex match.
            for idx, question in enumerate(question_variants):
                question_text = question.strip()
                if not question_text:
                    continue
                normalized = normalize_question(question_text)
                if not normalized:
                    continue
                entries.append((normalized, question_text, answer))
        else:
            normalized = normalize_question(question_block)
            if not normalized:
                continue
            entries.append((normalized, question_block, answer))

    return entries


def build_answer_map(entries: Iterable[Tuple[str, str, str]]) -> Dict[str, str]:
    """Build dictionary from normalized question to answer html."""
    answer_map: Dict[str, str] = {}
    for normalized, _, answer in entries:
        answer_map[normalized] = answer
    return answer_map


_TOKEN_RE = re.compile(r"[a-z0-9']+")


def _token_overlap_ratio(a: str, b: str) -> float:
    tokens_a = set(_TOKEN_RE.findall(a))
    tokens_b = set(_TOKEN_RE.findall(b))
    if not tokens_a:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a)


def find_best_match(
    normalized_question: str,
    entries: Sequence[Tuple[str, str, str]],
    *,
    threshold: float,
) -> Tuple[Optional[str], Optional[str], float]:
    """Return (answer_html, matched_question_text, similarity_score)."""
    if not normalized_question:
        return None, None, 0.0

    best_score = 0.0
    best_answer: Optional[str] = None
    best_question: Optional[str] = None

    for normalized, question_text, answer_text in entries:
        seq_score = difflib.SequenceMatcher(None, normalized_question, normalized).ratio()
        overlap_score = _token_overlap_ratio(normalized_question, normalized)
        score = max(seq_score, overlap_score)
        if score > best_score:
            best_score = score
            best_answer = answer_text
            best_question = question_text

    if best_score >= threshold and best_answer is not None:
        return best_answer, best_question, best_score
    return None, best_question, best_score


def clean_entry(entry: dict) -> None:
    """Remove unused keys from a flow entry."""
    for field in FIELDS_TO_REMOVE:
        entry.pop(field, None)


def process_flow(
    flow_data: List[dict],
    answer_map: Dict[str, str],
    entries: Sequence[Tuple[str, str, str]],
    *,
    threshold: float,
    manual_map: Dict[str, str],
) -> Tuple[int, int, int, int, List[str]]:
    """Populate questions with answers from Markdown entries."""
    total_questions = 0
    exact_matches = 0
    fuzzy_matches = 0
    manual_matches = 0
    missing_questions: List[str] = []

    for entry in flow_data:
        if not isinstance(entry, dict):
            continue

        clean_entry(entry)
        normalized_questions = []
        new_questions = []

        for question in entry.get("questions", []):
            total_questions += 1
            if isinstance(question, dict):
                question_text = question.get("question", "") or ""
                existing_answer = question.get("answer", "") or ""
            else:
                question_text = str(question)
                existing_answer = ""

            normalized = normalize_question(question_text)
            normalized_questions.append(normalized)

            answer_html = answer_map.get(normalized)

            if answer_html is None and normalized:
                mapped_target = manual_map.get(normalized)
                if mapped_target:
                    answer_html = answer_map.get(mapped_target)
                    match_type = "manual"
                    if answer_html is not None:
                        manual_matches += 1

            if answer_html is None and normalized:
                answer_html, matched_question, score = find_best_match(
                    normalized, entries, threshold=threshold
                )
                if answer_html is not None:
                    fuzzy_matches += 1

            if answer_html is None:
                answer_html = existing_answer
                missing_questions.append(question_text)
            else:
                if normalized in answer_map:
                    exact_matches += 1

            new_questions.append({"question": question_text, "answer": answer_html})

        entry["questions"] = new_questions

    unresolved = len(missing_questions)
    exact_matches = total_questions - fuzzy_matches - manual_matches - unresolved
    return total_questions, exact_matches, fuzzy_matches, manual_matches, missing_questions


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)

    json_path = Path(args.json_file)
    md_path = Path(args.md_file)

    flow_data = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(flow_data, list):
        raise ValueError(f"Expected top-level list in {json_path}")

    md_entries = load_md_questions(md_path)
    answer_map = build_answer_map(md_entries)
    manual_map = load_manual_map(args.map_file)

    (
        total_questions,
        exact_count,
        fuzzy_count,
        manual_count,
        missing,
    ) = process_flow(
        flow_data,
        answer_map,
        md_entries,
        threshold=args.threshold,
        manual_map=manual_map,
    )

    print(f"Loaded {len(md_entries)} Q/A pairs from {md_path}")
    print(f"Total questions processed: {total_questions}")
    print(f"Exact matches: {exact_count}")
    print(f"Fuzzy matches: {fuzzy_count}")
    print(f"Manual matches: {manual_count}")

    if missing:
        print(f"Questions without answers: {len(missing)}")
        for question in missing:
            print(f" - {question}")
    else:
        print("All questions matched to answers.")

    if args.dry_run:
        print("Dry-run enabled; no files were written.")
        return 0

    output_path = Path(args.output) if args.output else json_path
    output_path.write_text(json.dumps(flow_data, ensure_ascii=False, indent=2))
    print(f"Wrote updated flow to {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
