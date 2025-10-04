'''
import json
from pathlib import Path
from typing import List, Union
from langchain.schema import Document  # LangChain v0.x, Pydantic v1
from langdetect import detect, DetectorFactory

# Fix randomness in langdetect
DetectorFactory.seed = 0


def load_json_as_documents(file_path: Union[str, Path]) -> List[Document]:
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"❌ File not found: {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    docs = []
    for item in data:
        answer_text = " ".join(item.get("defaultReply", {}).get("text", []))
        example_questions = item.get("exampleSentences", [])

        # Detect language automatically from answer text
        language = detect(answer_text) if answer_text.strip() else "unknown"

        doc = Document(
            page_content=answer_text,
            metadata={
                "name": item.get("name", ""),
                "questions": example_questions,
                "source": str(file_path),
                "language": language
            }
        )
        docs.append(doc)

    return docs


def load_all_json_as_documents(files: List[Union[str, Path]]) -> List[Document]:
    all_docs = []
    for f in files:
        all_docs.extend(load_json_as_documents(f))
    return all_docs


# -------------------- Example usage --------------------
if __name__ == "__main__":
    from pathlib import Path

    # Go up from utils -> app -> backend, then into data
    base_path = Path(__file__).parent.parent.parent  # utils -> app -> backend
    english_file = base_path / "data" / "Jinji-san-en.json"
    japanese_file = base_path / "data" / "Jinji-san-jp.json"


    try:
        documents = load_all_json_as_documents([english_file, japanese_file])
        print(f"✅ Loaded {len(documents)} documents from both files")

        # Example: print first 2 documents
        for i, doc in enumerate(documents[:2]):
            print(f"\nDocument {i+1} content:", doc.page_content)
            print(f"Document {i+1} metadata:", doc.metadata)

    except FileNotFoundError as e:
        print(e)
'''