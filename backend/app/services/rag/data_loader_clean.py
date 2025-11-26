"""
Enhanced data loader for clean JSON format.

This module loads cleaned JSON data (without HTML tags) and converts it
to LangChain Document format for semantic search.
"""

import json
from pathlib import Path
from typing import List, Union
from langchain.schema import Document
from langdetect import detect, DetectorFactory

DetectorFactory.seed = 0


def load_clean_json_as_documents(file_path: Union[str, Path]) -> List[Document]:
    """
    Load cleaned JSON file and convert to LangChain Documents.

    The cleaned JSON format:
    {
        "id": "MFTBC_HR_JP123",
        "questions": ["question 1", "question 2"],
        "answer": "clean answer text without HTML",
        "metadata": {...}
    }

    Args:
        file_path: Path to cleaned JSON file

    Returns:
        List of LangChain Document objects
    """
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"❌ File not found: {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Determine language from filename (more reliable than auto-detection)
    filename = file_path.stem.lower()
    if "-jp" in filename or "-ja" in filename or "japan" in filename:
        file_language = "ja"
    elif "-en" in filename or "english" in filename:
        file_language = "en"
    else:
        file_language = None  # Will use auto-detection

    docs = []

    for item in data:
        answer = item.get("answer", "").strip()
        questions = item.get("questions", [])
        intent_id = item.get("id", "")

        if not answer:
            continue

        # Use filename-based language if available, otherwise auto-detect
        if file_language:
            language = file_language
        else:
            try:
                language = detect(answer) if answer else "unknown"
            except Exception:
                language = "unknown"

        question_text = " | ".join(questions) if questions else ""
        searchable_content = f"{question_text}\n\n{answer}" if question_text else answer

        metadata = {
            "intent_id": intent_id,
            "questions": questions,
            "answer": answer,
            "language": language,
            "source": str(file_path.name),
            "num_questions": len(questions),
        }

        if "metadata" in item:
            original_meta = item["metadata"]
            metadata.update({
                "tags": original_meta.get("tags", []),
                "parent": original_meta.get("parent", ""),
                "is_disabled": original_meta.get("is_disabled", False),
            })

        doc = Document(
            page_content=searchable_content,
            metadata=metadata
        )
        docs.append(doc)

    return docs


def load_all_clean_json_as_documents(files: List[Union[str, Path]]) -> List[Document]:
    """
    Load multiple cleaned JSON files.

    Args:
        files: List of file paths to load

    Returns:
        Combined list of LangChain Documents
    """
    all_docs = []
    for f in files:
        file_path = Path(f)
        if file_path.exists():
            docs = load_clean_json_as_documents(file_path)
            all_docs.extend(docs)
            print(f"✅ Loaded {len(docs)} documents from {file_path.name}")
        else:
            print(f"⚠️  Skipping {file_path} (not found)")

    return all_docs


def get_document_stats(docs: List[Document]) -> dict:
    """
    Get statistics about loaded documents.

    Args:
        docs: List of documents

    Returns:
        Dictionary with statistics
    """
    total = len(docs)
    languages = {}
    avg_content_length = 0
    total_questions = 0

    for doc in docs:
        lang = doc.metadata.get("language", "unknown")
        languages[lang] = languages.get(lang, 0) + 1
        avg_content_length += len(doc.page_content)
        total_questions += doc.metadata.get("num_questions", 0)

    return {
        "total_documents": total,
        "languages": languages,
        "avg_content_length": avg_content_length // total if total > 0 else 0,
        "total_questions": total_questions,
        "avg_questions_per_intent": round(total_questions / total, 2) if total > 0 else 0
    }


if __name__ == "__main__":
    from pathlib import Path

    base_path = Path(__file__).parent
    data_dir = base_path / "data_cleaned"

    english_file = data_dir / "jinji-san-en-clean.json"
    japanese_file = data_dir / "jinji-san-jp-clean.json"

    print("\n" + "="*60)
    print("Loading Cleaned HR Data")
    print("="*60)

    try:
        documents = load_all_clean_json_as_documents([english_file, japanese_file])

        if documents:
            print(f"\n✅ Total documents loaded: {len(documents)}")

            stats = get_document_stats(documents)
            print("\n📊 Statistics:")
            print(f"   Total intents: {stats['total_documents']}")
            print(f"   Languages: {stats['languages']}")
            print(f"   Avg content length: {stats['avg_content_length']} chars")
            print(f"   Total questions: {stats['total_questions']}")
            print(f"   Avg questions per intent: {stats['avg_questions_per_intent']}")

            print("\n📄 Sample Documents:")
            for i, doc in enumerate(documents[:2]):
                print(f"\n--- Document {i+1} ---")
                print(f"Intent ID: {doc.metadata['intent_id']}")
                print(f"Language: {doc.metadata['language']}")
                print(f"Questions ({len(doc.metadata['questions'])}):")
                for q in doc.metadata['questions'][:2]:
                    print(f"  • {q}")
                print(f"Answer preview: {doc.metadata['answer'][:150]}...")
                print(f"Content length: {len(doc.page_content)} chars")
        else:
            print("\n⚠️  No documents loaded")

    except FileNotFoundError as e:
        print(f"\n❌ {e}")
        print("\nPlease run clean_json_data.py first to create cleaned data files.")
