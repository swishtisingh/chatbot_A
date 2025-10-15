# create_azure_index.py
# ---------------------------------------------------------------
# Create Azure Cognitive Search index and upload documents safely
# (Preserves data exactly as-is; no truncation or modification)
# ---------------------------------------------------------------

import os
import json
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
    VectorSearch,
    VectorSearchProfile,
    HnswAlgorithmConfiguration,
)

# local imports
from data_loader import load_all_json_as_documents
from embeddings import generate_embeddings_from_docs
from langchain.schema import Document

# ---------------- CONFIGURATION ----------------
load_dotenv()
AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
AZURE_SEARCH_KEY = os.getenv("AZURE_AI_SEARCH_KEY")
INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME", "fuso-hr-documents")

# Mask API key for safe display
def mask_key(key: str) -> str:
    if not key:
        return "(empty)"
    return f"{key[:4]}...{key[-4:]}"

print("\n================= AZURE SEARCH CONFIG =================")
print(f"🔹 Endpoint   : {AZURE_SEARCH_ENDPOINT}")
print(f"🔹 API Key    : {mask_key(AZURE_SEARCH_KEY)}")
print(f"🔹 Index Name : {INDEX_NAME}")
print("========================================================\n")

if not AZURE_SEARCH_ENDPOINT or not AZURE_SEARCH_KEY:
    raise ValueError("❌ Missing Azure Search credentials in .env file")

# ---------------- CONNECT ----------------
credential = AzureKeyCredential(AZURE_SEARCH_KEY)
index_client = SearchIndexClient(endpoint=AZURE_SEARCH_ENDPOINT, credential=credential)
search_client = SearchClient(endpoint=AZURE_SEARCH_ENDPOINT, index_name=INDEX_NAME, credential=credential)

# ---------------- CREATE INDEX ----------------
def ensure_index():
    """Create index if it doesn't exist."""
    try:
        index_client.get_index(INDEX_NAME)
        print(f"ℹ️ Index '{INDEX_NAME}' already exists — skipping creation.")
        return
    except HttpResponseError as e:
        if getattr(e, "status_code", None) != 404:
            raise

    embedding_dim = 1536

    fields = [
        # Separate unique Azure Search ID field
        SimpleField(name="id", type="Edm.String", key=True),
        # Your original intent identifier
        SimpleField(name="intent_id", type="Edm.String", filterable=True, sortable=True, facetable=True),
        SearchableField(name="title", type="Edm.String", searchable=True, filterable=True, sortable=True),
        SearchableField(name="content", type="Edm.String", searchable=True),
        SearchField(
            name="content_vector",
            type="Collection(Edm.Single)",
            searchable=True,
            vector_search_dimensions=embedding_dim,
            vector_search_profile_name="my-vector-profile",
        ),
    ]

    vector_search = VectorSearch(
        profiles=[VectorSearchProfile(name="my-vector-profile", algorithm_configuration_name="my-hnsw-config")],
        algorithms=[HnswAlgorithmConfiguration(name="my-hnsw-config")]
    )

    index = SearchIndex(name=INDEX_NAME, fields=fields, vector_search=vector_search)

    index_client.create_index(index)
    print(f"✅ Index '{INDEX_NAME}' created successfully!")

# ---------------- UPLOAD HELPERS ----------------
def upload_in_batches(documents: list[dict], batch_size: int = 500):
    """Upload documents in smaller batches safely."""
    for i in range(0, len(documents), batch_size):
        batch = documents[i:i + batch_size]
        attempt = 0
        while attempt < 3:
            try:
                results = search_client.upload_documents(batch)
                print(f"✅ Uploaded batch {i // batch_size + 1} ({len(batch)} docs)")
                break
            except HttpResponseError as e:
                attempt += 1
                wait = 2 ** attempt
                print(f"⚠️ Retry {attempt}/3 after {wait}s (status: {getattr(e, 'status_code', '?')}) — {e}")
                time.sleep(wait)
            except Exception as e:
                attempt += 1
                wait = 2 ** attempt
                print(f"⚠️ Retry {attempt}/3 after {wait}s — Unexpected error: {e}")
                time.sleep(wait)
        else:
            print(f"❌ Failed to upload batch {i // batch_size + 1} after 3 retries.")
            raise RuntimeError("Batch upload failed")

# ---------------- MAIN ----------------
if __name__ == "__main__":
    ensure_index()

    # Load documents
    base_path = Path(__file__).parent.parent.parent
    json_files = [
        base_path / "data" / "Jinji-san-en.json",
        base_path / "data" / "Jinji-san-jp.json",
    ]
    docs: list[Document] = load_all_json_as_documents(json_files)
    print(f"✅ Loaded {len(docs)} documents")

    # Generate embeddings
    print(f"🧠 Generating embeddings for {len(docs)} documents...")
    embeddings = generate_embeddings_from_docs(docs)
    print(f"✅ Generated {len(embeddings)} embeddings")

    # Prepare upload payload (preserving exact content)
    documents_to_upload = []
    for i, (doc, emb) in enumerate(zip(docs, embeddings)):
        intent_id = str(doc.metadata.get("name") or doc.metadata.get("id") or f"intent-{i}")
        azure_id = f"az-{i}"  # unique Azure key
        documents_to_upload.append({
            "id": azure_id,
            "intent_id": intent_id,
            "title": doc.metadata.get("name", ""),
            "content": doc.page_content,
            "content_vector": emb,
        })

    # Upload documents (no truncation)
    print(f"⬆️ Uploading {len(documents_to_upload)} documents to Azure Search...")
    upload_in_batches(documents_to_upload, batch_size=500)

    print("🎉 All documents uploaded successfully — data preserved exactly.")
