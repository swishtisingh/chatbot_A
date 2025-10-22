"""
Test Azure Search upload with a single document.

This script helps diagnose upload issues by:
1. Testing Azure connection
2. Verifying index exists and has correct schema
3. Uploading a single test document
4. Showing detailed error messages
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import HttpResponseError
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent))

from data_loader_clean import load_all_clean_json_as_documents
from embeddings import generate_embeddings_from_docs

# ---------------- CONFIGURATION ----------------
load_dotenv()
AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
AZURE_SEARCH_KEY = os.getenv("AZURE_AI_SEARCH_KEY")
INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME", "fuso-hr-clean")

print("\n" + "="*70)
print("AZURE SEARCH DIAGNOSTIC TEST")
print("="*70)
print(f"Endpoint: {AZURE_SEARCH_ENDPOINT}")
print(f"Index: {INDEX_NAME}")
print("="*70 + "\n")

if not AZURE_SEARCH_ENDPOINT or not AZURE_SEARCH_KEY:
    print("❌ Missing Azure credentials in .env")
    sys.exit(1)

# Connect
credential = AzureKeyCredential(AZURE_SEARCH_KEY)
index_client = SearchIndexClient(endpoint=AZURE_SEARCH_ENDPOINT, credential=credential)
search_client = SearchClient(
    endpoint=AZURE_SEARCH_ENDPOINT,
    index_name=INDEX_NAME,
    credential=credential
)


def test_connection():
    """Test Azure Search connection."""
    print("TEST 1: Testing connection...")
    try:
        indexes = list(index_client.list_indexes())
        print(f"✅ Connected! Found {len(indexes)} indexes")
        for idx in indexes:
            print(f"   - {idx.name}")
        return True
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        return False


def test_index_exists():
    """Test if target index exists."""
    print(f"\nTEST 2: Checking if index '{INDEX_NAME}' exists...")
    try:
        index = index_client.get_index(INDEX_NAME)
        print(f"✅ Index exists!")
        print(f"   Fields ({len(index.fields)}):")
        for field in index.fields:
            print(f"      - {field.name}: {field.type}")
        return True, index
    except HttpResponseError as e:
        if e.status_code == 404:
            print(f"❌ Index '{INDEX_NAME}' not found!")
            print(f"   Run reingest_clean_data.py to create it")
        else:
            print(f"❌ Error checking index: {e}")
        return False, None
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False, None


def test_single_document_upload():
    """Test uploading a single document."""
    print(f"\nTEST 3: Testing single document upload...")

    # Load one document
    base_path = Path(__file__).parent
    data_dir = base_path / "data_cleaned"
    japanese_file = data_dir / "jinji-san-jp-clean.json"

    if not japanese_file.exists():
        print(f"❌ Clean data not found. Run clean_json_data.py first")
        return False

    try:
        docs = load_all_clean_json_as_documents([japanese_file])
        if not docs:
            print("❌ No documents loaded")
            return False

        # Take first document
        doc = docs[0]
        print(f"✅ Loaded test document: {doc.metadata.get('intent_id', 'unknown')}")

        # Generate embedding
        print("   Generating embedding...")
        embeddings = generate_embeddings_from_docs([doc])
        if not embeddings or len(embeddings) != 1:
            print("❌ Failed to generate embedding")
            return False

        emb = embeddings[0]
        print(f"✅ Generated embedding (dim: {len(emb)})")

        # Prepare document
        test_doc = {
            "id": "test-doc-001",
            "intent_id": doc.metadata.get("intent_id", "test-intent"),
            "title": doc.metadata.get("intent_id", "test-intent"),
            "content": doc.page_content,
            "answer": doc.metadata.get("answer", ""),
            "questions": doc.metadata.get("questions", []),
            "content_vector": emb,
            "language": doc.metadata.get("language", "ja"),
            "source": doc.metadata.get("source", "test"),
            "num_questions": doc.metadata.get("num_questions", 0),
        }

        # Validate structure
        print("\n   Document structure:")
        for key, value in test_doc.items():
            if key == 'content_vector':
                print(f"      {key}: [vector with {len(value)} dimensions]")
            elif key == 'content':
                print(f"      {key}: {str(value)[:100]}...")
            elif key == 'questions':
                print(f"      {key}: {len(value)} questions")
            else:
                print(f"      {key}: {value}")

        # Try upload
        print("\n   Attempting upload...")
        results = search_client.upload_documents([test_doc])

        # Check result
        for result in results:
            if result.succeeded:
                print(f"✅ Upload successful!")
                print(f"   Document ID: {result.key}")
                return True
            else:
                print(f"❌ Upload failed!")
                print(f"   Error: {result.error_message}")
                print(f"   Status: {result.status_code}")
                return False

    except HttpResponseError as e:
        print(f"❌ HTTP Error during upload:")
        print(f"   Status: {e.status_code}")
        print(f"   Message: {e.message}")
        if hasattr(e, 'error'):
            print(f"   Details: {e.error}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error during upload:")
        print(f"   Type: {type(e).__name__}")
        print(f"   Message: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all diagnostic tests."""
    print("Running diagnostic tests...\n")

    # Test 1: Connection
    if not test_connection():
        print("\n❌ Connection test failed. Check your Azure credentials.")
        return

    # Test 2: Index exists
    exists, index = test_index_exists()
    if not exists:
        print("\n❌ Index not found. Run reingest_clean_data.py first.")
        return

    # Test 3: Upload single document
    if test_single_document_upload():
        print("\n" + "="*70)
        print("✅ ALL TESTS PASSED!")
        print("="*70)
        print("\nYou can now run reingest_clean_data.py safely.")
    else:
        print("\n" + "="*70)
        print("❌ UPLOAD TEST FAILED")
        print("="*70)
        print("\nPlease check the error messages above.")
        print("Common issues:")
        print("  - Field type mismatch in index schema")
        print("  - Missing required fields")
        print("  - Vector dimension mismatch")
        print("  - Network/firewall issues")


if __name__ == "__main__":
    main()
