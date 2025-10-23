"""
Reingest cleaned data to Azure Cognitive Search with improved semantic configuration.

This script:
1. Deletes the old index (if it exists)
2. Creates a new index with enhanced semantic search configuration
3. Loads cleaned JSON data (without HTML)
4. Generates embeddings
5. Uploads to Azure Search with proper metadata

Usage:
    python reingest_clean_data.py
"""

import os
import time
from pathlib import Path
from dotenv import load_dotenv

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import HttpResponseError
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchIndex,
    SearchField,
    SimpleField,
    SearchableField,
    SearchFieldDataType,
    VectorSearch,
    VectorSearchProfile,
    HnswAlgorithmConfiguration,
    SemanticConfiguration,
    SemanticField,
    SemanticPrioritizedFields,
    SemanticSearch,
)

# Local imports
from data_loader_clean import load_all_clean_json_as_documents, get_document_stats
from embeddings import generate_embeddings_from_docs
from langchain.schema import Document

# ---------------- CONFIGURATION ----------------
load_dotenv()
AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
AZURE_SEARCH_KEY = os.getenv("AZURE_AI_SEARCH_KEY")
INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME", "fuso-hr-clean")

# Mask API key
def mask_key(key: str) -> str:
    if not key:
        return "(empty)"
    return f"{key[:4]}...{key[-4:]}"

print("\n" + "="*70)
print("AZURE COGNITIVE SEARCH - CLEAN DATA REINGESTION")
print("="*70)
print(f"🔹 Endpoint   : {AZURE_SEARCH_ENDPOINT}")
print(f"🔹 API Key    : {mask_key(AZURE_SEARCH_KEY)}")
print(f"🔹 Index Name : {INDEX_NAME}")
print("="*70 + "\n")

if not AZURE_SEARCH_ENDPOINT or not AZURE_SEARCH_KEY:
    raise ValueError("❌ Missing Azure Search credentials in .env file")

# ---------------- CONNECT ----------------
credential = AzureKeyCredential(AZURE_SEARCH_KEY)
index_client = SearchIndexClient(endpoint=AZURE_SEARCH_ENDPOINT, credential=credential)
search_client = SearchClient(
    endpoint=AZURE_SEARCH_ENDPOINT,
    index_name=INDEX_NAME,
    credential=credential
)


def delete_index_if_exists():
    """Delete the index if it already exists."""
    try:
        index_client.get_index(INDEX_NAME)
        print(f"🗑️  Deleting existing index '{INDEX_NAME}'...")
        index_client.delete_index(INDEX_NAME)
        print(f"✅ Index '{INDEX_NAME}' deleted successfully")
        time.sleep(2)  # Wait for deletion to complete
    except HttpResponseError as e:
        if getattr(e, "status_code", None) == 404:
            print(f"ℹ️  Index '{INDEX_NAME}' does not exist (nothing to delete)")
        else:
            raise


def create_enhanced_index():
    """
    Create index with enhanced semantic search configuration.

    Features:
    - Vector search for semantic similarity
    - Semantic search configuration for better ranking
    - Proper field mappings for questions and answers
    - Language-aware fields
    """
    print(f"\n📝 Creating enhanced index '{INDEX_NAME}'...")

    embedding_dim = 1536  # OpenAI ada-002 dimension

    fields = [
        # Primary key for Azure Search
        SimpleField(
            name="id",
            type=SearchFieldDataType.String,
            key=True,
            filterable=True
        ),

        # Intent identifier
        SimpleField(
            name="intent_id",
            type=SearchFieldDataType.String,
            filterable=True,
            sortable=True,
            facetable=True
        ),

        # Searchable title/name
        SearchableField(
            name="title",
            type=SearchFieldDataType.String,
            searchable=True,
            filterable=True,
            sortable=True,
            analyzer_name="ja.microsoft"  # Japanese analyzer
        ),

        # Main searchable content (questions + answer)
        SearchableField(
            name="content",
            type=SearchFieldDataType.String,
            searchable=True,
            analyzer_name="ja.microsoft"
        ),

        # Separate answer field for semantic ranking
        SearchableField(
            name="answer",
            type=SearchFieldDataType.String,
            searchable=True,
            analyzer_name="ja.microsoft"
        ),

        # Questions as searchable collection
        SearchField(
            name="questions",
            type=SearchFieldDataType.Collection(SearchFieldDataType.String),
            searchable=True,
            analyzer_name="ja.microsoft"
        ),

        # Vector embedding for semantic similarity
        SearchField(
            name="content_vector",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=embedding_dim,
            vector_search_profile_name="hr-vector-profile",
        ),

        # Metadata fields
        SimpleField(
            name="language",
            type=SearchFieldDataType.String,
            filterable=True,
            facetable=True
        ),

        SimpleField(
            name="source",
            type=SearchFieldDataType.String,
            filterable=True,
            facetable=True
        ),

        SimpleField(
            name="num_questions",
            type=SearchFieldDataType.Int32,
            filterable=True,
            sortable=True
        ),
    ]

    # Configure vector search
    vector_search = VectorSearch(
        profiles=[
            VectorSearchProfile(
                name="hr-vector-profile",
                algorithm_configuration_name="hr-hnsw-config"
            )
        ],
        algorithms=[
            HnswAlgorithmConfiguration(
                name="hr-hnsw-config",
                parameters={
                    "m": 4,
                    "efConstruction": 400,
                    "efSearch": 500,
                    "metric": "cosine"
                }
            )
        ]
    )

    # Configure semantic search for better ranking
    semantic_config = SemanticConfiguration(
        name="hr-semantic-config",
        prioritized_fields=SemanticPrioritizedFields(
            title_field=SemanticField(field_name="title"),
            content_fields=[
                SemanticField(field_name="content"),
                SemanticField(field_name="answer")
            ],
            keywords_fields=[
                SemanticField(field_name="questions")
            ]
        )
    )

    semantic_search = SemanticSearch(
        configurations=[semantic_config]
    )

    # Create index
    index = SearchIndex(
        name=INDEX_NAME,
        fields=fields,
        vector_search=vector_search,
        semantic_search=semantic_search
    )

    try:
        index_client.create_index(index)
        print(f"✅ Enhanced index '{INDEX_NAME}' created successfully!")
        print(f"   ✓ Vector search enabled")
        print(f"   ✓ Semantic search configured")
        print(f"   ✓ Japanese language analyzer")
    except Exception as e:
        print(f"❌ Error creating index: {e}")
        raise


def validate_document(doc: dict, index: int) -> tuple[bool, str]:
    """
    Validate a document before upload.

    Returns:
        (is_valid, error_message)
    """
    required_fields = ['id', 'intent_id', 'title', 'content', 'answer', 'questions', 'content_vector']

    for field in required_fields:
        if field not in doc:
            return False, f"Missing required field: {field}"

    # Check types
    if not isinstance(doc['id'], str):
        return False, f"'id' must be string, got {type(doc['id'])}"

    if not isinstance(doc['questions'], list):
        return False, f"'questions' must be list, got {type(doc['questions'])}"

    if not isinstance(doc['content_vector'], list):
        return False, f"'content_vector' must be list, got {type(doc['content_vector'])}"

    # Check vector dimensions
    if len(doc['content_vector']) != 1536:
        return False, f"'content_vector' must have 1536 dimensions, got {len(doc['content_vector'])}"

    # Check for empty required strings
    if not doc['content'].strip():
        return False, f"'content' cannot be empty"

    return True, ""


def upload_documents_in_batches(documents: list[dict], batch_size: int = 500, test_mode: bool = False):
    """
    Upload documents in batches with retry logic.

    Args:
        documents: List of document dictionaries
        batch_size: Number of documents per batch
        test_mode: If True, only upload first batch for testing
    """
    # Validate first few documents
    print(f"\n🔍 Validating documents...")
    validation_sample = min(5, len(documents))
    for i in range(validation_sample):
        is_valid, error_msg = validate_document(documents[i], i)
        if not is_valid:
            print(f"   ❌ Validation failed for document {i}: {error_msg}")
            print(f"   Document keys: {documents[i].keys()}")
            raise ValueError(f"Document validation failed: {error_msg}")

    print(f"   ✅ Validation passed for sample documents")

    if test_mode:
        documents = documents[:batch_size]
        print(f"\n⚠️  TEST MODE: Only uploading first {len(documents)} documents")

    total_batches = (len(documents) + batch_size - 1) // batch_size
    print(f"\n⬆️  Uploading {len(documents)} documents in {total_batches} batches...")

    for i in range(0, len(documents), batch_size):
        batch = documents[i:i + batch_size]
        batch_num = i // batch_size + 1

        attempt = 0
        max_retries = 3

        while attempt < max_retries:
            try:
                results = search_client.upload_documents(batch)
                success_count = sum(1 for r in results if r.succeeded)
                failed_count = len(batch) - success_count

                if failed_count > 0:
                    print(f"   ⚠️  Batch {batch_num}/{total_batches}: {success_count}/{len(batch)} succeeded, {failed_count} failed")
                    # Show first failure details
                    for r in results:
                        if not r.succeeded:
                            print(f"      Error: {r.error_message} (status: {r.status_code})")
                            break
                else:
                    print(f"   ✅ Batch {batch_num}/{total_batches}: {success_count}/{len(batch)} docs uploaded")
                break
            except HttpResponseError as e:
                attempt += 1
                wait_time = 2 ** attempt
                error_detail = str(e)
                status = getattr(e, 'status_code', 'unknown')
                print(f"   ⚠️  Batch {batch_num} HTTP Error (status {status}): {error_detail[:200]}")
                print(f"      Retry {attempt}/{max_retries} (waiting {wait_time}s)")
                if attempt >= max_retries:
                    print(f"   ❌ Full error details:")
                    print(f"      {e}")
                time.sleep(wait_time)
            except Exception as e:
                attempt += 1
                wait_time = 2 ** attempt
                print(f"   ⚠️  Batch {batch_num} error: {type(e).__name__}: {str(e)[:200]}")
                print(f"      Retry {attempt}/{max_retries} (waiting {wait_time}s)")
                if attempt >= max_retries:
                    print(f"   ❌ Full error details:")
                    print(f"      {e}")
                time.sleep(wait_time)
        else:
            print(f"   ❌ Batch {batch_num} failed after {max_retries} retries")
            raise RuntimeError(f"Failed to upload batch {batch_num}")

    print(f"\n✅ All {len(documents)} documents uploaded successfully!")


def main():
    """Main reingestion process."""
    print("Starting clean data reingestion process...\n")

    # Step 1: Delete old index
    print("STEP 1: Deleting old index")
    print("-" * 70)
    delete_index_if_exists()

    # Step 2: Create new enhanced index
    print("\nSTEP 2: Creating enhanced index")
    print("-" * 70)
    create_enhanced_index()

    # Step 3: Load cleaned data
    print("\nSTEP 3: Loading cleaned data")
    print("-" * 70)

    base_path = Path(__file__).parent
    data_dir = base_path / "data_cleaned"

    json_files = [
        data_dir / "jinji-san-jp-clean.json",
        data_dir / "jinji-san-en-clean.json",
    ]

    docs: list[Document] = load_all_clean_json_as_documents(json_files)

    if not docs:
        print("\n❌ No documents loaded! Please run clean_json_data.py first.")
        return

    # Show stats
    stats = get_document_stats(docs)
    print(f"\n📊 Data Statistics:")
    print(f"   Total documents: {stats['total_documents']}")
    print(f"   Languages: {stats['languages']}")
    print(f"   Avg content length: {stats['avg_content_length']} chars")
    print(f"   Total questions: {stats['total_questions']}")

    # Step 4: Generate embeddings
    print("\nSTEP 4: Generating embeddings")
    print("-" * 70)
    print(f"🧠 Generating embeddings for {len(docs)} documents...")
    embeddings = generate_embeddings_from_docs(docs)
    print(f"✅ Generated {len(embeddings)} embeddings")

    # Step 5: Prepare upload payload
    print("\nSTEP 5: Preparing documents for upload")
    print("-" * 70)

    documents_to_upload = []
    for i, (doc, emb) in enumerate(zip(docs, embeddings)):
        intent_id = doc.metadata.get("intent_id", f"intent-{i}")
        azure_id = f"clean-{i}"

        upload_doc = {
            "id": azure_id,
            "intent_id": intent_id,
            "title": intent_id,
            "content": doc.page_content,
            "answer": doc.metadata.get("answer", ""),
            "questions": doc.metadata.get("questions", []),
            "content_vector": emb,
            "language": doc.metadata.get("language", "unknown"),
            "source": doc.metadata.get("source", ""),
            "num_questions": doc.metadata.get("num_questions", 0),
        }
        documents_to_upload.append(upload_doc)

    print(f"✅ Prepared {len(documents_to_upload)} documents for upload")

    # Step 6: Verify index is ready
    print("\nSTEP 6: Verifying index is ready")
    print("-" * 70)
    time.sleep(3)  # Give Azure time to finalize index creation
    try:
        index = index_client.get_index(INDEX_NAME)
        print(f"✅ Index '{INDEX_NAME}' is ready")
        print(f"   Fields: {len(index.fields)}")
    except Exception as e:
        print(f"⚠️  Could not verify index: {e}")

    # Step 7: Upload to Azure (with smaller batch size for reliability)
    print("\nSTEP 7: Uploading to Azure Cognitive Search")
    print("-" * 70)
    # Use smaller batch size for more reliability
    upload_documents_in_batches(documents_to_upload, batch_size=100, test_mode=False)

    # Summary
    print("\n" + "="*70)
    print("🎉 REINGESTION COMPLETE!")
    print("="*70)
    print(f"✅ Index: {INDEX_NAME}")
    print(f"✅ Documents: {len(documents_to_upload)}")
    print(f"✅ Clean data (no HTML tags)")
    print(f"✅ Enhanced semantic search enabled")
    print("\n" + "="*70)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ Reingestion failed: {e}")
        raise
