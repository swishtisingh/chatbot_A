"""
Clean JSON data by removing HTML tags and restructuring for better semantic search.

This script:
1. Removes all HTML tags from answers
2. Extracts clean text content
3. Preserves links as plain text with context
4. Creates cleaner semantic structure
"""

import json
import re
from pathlib import Path
from typing import Dict, List
from html.parser import HTMLParser


class HTMLTextExtractor(HTMLParser):
    """Extract clean text from HTML while preserving link text."""

    def __init__(self):
        super().__init__()
        self.text_parts = []
        # Track the active href so we can emit Markdown links rather than stripping them.
        self.current_link = None

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            # Extract href for reference
            for attr, value in attrs:
                if attr == 'href':
                    self.current_link = value

    def handle_endtag(self, tag):
        if tag == 'a':
            self.current_link = None

    def handle_data(self, data):
        cleaned = data.strip()
        if cleaned:
            if self.current_link:
                # Wrap link text using Markdown so downstream renderers keep it clickable.
                self.text_parts.append(f"[{cleaned}]({self.current_link})")
            else:
                self.text_parts.append(cleaned)

    def get_text(self) -> str:
        return ' '.join(self.text_parts)


def clean_html_text(html_text: str) -> str:
    """
    Remove HTML tags and extract clean text.

    Args:
        html_text: Text containing HTML tags

    Returns:
        Clean text without HTML tags
    """
    if not html_text:
        return ""

    # Remove template variables like {{input.text}}
    text = re.sub(r'\{\{[^}]+\}\}', '', html_text)

    # Use HTMLParser to extract text
    parser = HTMLTextExtractor()
    try:
        parser.feed(text)
        clean_text = parser.get_text()
    except Exception:
        # Fallback: simple regex-based cleaning
        clean_text = re.sub(r'<[^>]+>', ' ', text)
        clean_text = re.sub(r'\s+', ' ', clean_text).strip()

    # Clean up extra whitespace
    clean_text = re.sub(r'\s+', ' ', clean_text).strip()

    # Remove common artifacts
    clean_text = re.sub(r'^Q\)\s*', '', clean_text)  # Remove Q) prefix
    clean_text = clean_text.replace('&rarr;', '→')
    clean_text = clean_text.replace('&nbsp;', ' ')

    return clean_text


def transform_intent_to_clean_format(intent: Dict) -> Dict:
    """
    Transform intent data to clean format.

    Args:
        intent: Original intent dictionary with HTML

    Returns:
        Cleaned intent dictionary
    """
    # Extract answer text
    answer_parts = intent.get('defaultReply', {}).get('text', [])
    raw_answer = ' '.join(answer_parts) if isinstance(answer_parts, list) else str(answer_parts)

    # Clean the answer
    clean_answer = clean_html_text(raw_answer)

    # Build clean structure
    clean_intent = {
        'id': intent.get('name', ''),
        'questions': intent.get('exampleSentences', []),
        'answer': clean_answer,
        'metadata': {
            'original_name': intent.get('name', ''),
            'tags': intent.get('tags', []),
            'is_disabled': intent.get('isDisabled', False),
            'parent': intent.get('parent', ''),
        }
    }

    return clean_intent


def clean_json_file(input_path: Path, output_path: Path) -> Dict[str, int]:
    """
    Clean a JSON file by removing HTML and restructuring.

    Args:
        input_path: Path to input JSON file
        output_path: Path to output cleaned JSON file

    Returns:
        Statistics about the cleaning process
    """
    print(f"\n{'='*60}")
    print(f"Cleaning: {input_path.name}")
    print(f"{'='*60}")

    # Load original data
    with open(input_path, 'r', encoding='utf-8') as f:
        original_data = json.load(f)

    # Transform each intent
    cleaned_data = []
    skipped = 0

    for intent in original_data:
        try:
            clean_intent = transform_intent_to_clean_format(intent)

            # Skip if no answer or questions
            if not clean_intent['answer'] or not clean_intent['questions']:
                skipped += 1
                continue

            cleaned_data.append(clean_intent)
        except Exception as e:
            print(f"⚠️  Error processing {intent.get('name', 'unknown')}: {e}")
            skipped += 1

    # Save cleaned data
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(cleaned_data, f, ensure_ascii=False, indent=2)

    stats = {
        'original_count': len(original_data),
        'cleaned_count': len(cleaned_data),
        'skipped_count': skipped,
        'reduction_percent': round((1 - len(cleaned_data) / len(original_data)) * 100, 2) if original_data else 0
    }

    print(f"\n✅ Results:")
    print(f"   Original intents: {stats['original_count']}")
    print(f"   Cleaned intents:  {stats['cleaned_count']}")
    print(f"   Skipped:          {stats['skipped_count']}")

    # Calculate size reduction
    original_size = input_path.stat().st_size / 1024  # KB
    output_size = output_path.stat().st_size / 1024    # KB
    print(f"   File size: {original_size:.1f}KB → {output_size:.1f}KB ({((1 - output_size/original_size) * 100):.1f}% reduction)")

    return stats


def main():
    """Clean all JSON data files."""
    # Set up paths
    script_dir = Path(__file__).parent
    data_dir = script_dir / 'data'
    output_dir = script_dir / 'data_cleaned'

    # Create output directory
    output_dir.mkdir(exist_ok=True)

    # Files to clean
    files_to_clean = [
        ('JIniji-san-jp.json', 'jinji-san-jp-clean.json'),
        ('Jinji-san-en.json', 'jinji-san-en-clean.json'),
    ]

    print("\n" + "="*60)
    print("HR Chatbot Data Cleaning Utility")
    print("="*60)

    all_stats = []

    for input_name, output_name in files_to_clean:
        input_path = data_dir / input_name
        output_path = output_dir / output_name

        if not input_path.exists():
            print(f"\n⚠️  Skipping {input_name} (not found)")
            continue

        try:
            stats = clean_json_file(input_path, output_path)
            all_stats.append((output_name, stats))
        except Exception as e:
            print(f"\n❌ Error cleaning {input_name}: {e}")

    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)

    for filename, stats in all_stats:
        print(f"\n{filename}:")
        print(f"  ✓ {stats['cleaned_count']} clean intents created")
        print(f"  ✓ {stats['skipped_count']} skipped")

    print(f"\n✅ Cleaned files saved to: {output_dir}")
    print("\nNext steps:")
    print("  1. Review cleaned files in data_cleaned/")
    print("  2. Run reingest_clean_data.py to upload to Azure Search")


if __name__ == '__main__':
    main()
