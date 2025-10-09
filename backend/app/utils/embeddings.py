# embeddings.py
# ------------------------------------------------------------------
# Create embeddings using LangChain + Azure OpenAI (text-embedding-ada-002)
# ------------------------------------------------------------------

import os
from typing import List
from dotenv import load_dotenv
from pathlib import Path
from langchain_openai import AzureOpenAIEmbeddings
from langchain.schema import Document
import time
from more_itertools import chunked  # pip install more-itertools

# ✅ Always load the .env from the project root
env_path = Path(__file__).resolve().parents[2] / ".env"   # go up 2 levels to backend/.env
load_dotenv(dotenv_path=env_path)

# -------------------- 1. Initialize LangChain Embeddings --------------------
print(f"\n🧠 AZURE_OPENAI_ENDPOINT: {os.getenv('AZURE_OPENAI_ENDPOINT')}")
print(f"\n🧠 AZURE_OPENAI_API_KEY: {os.getenv('AZURE_OPENAI_API_KEY')}")
print(f"\n🧠 AZURE_OPENAI_EMBEDDING_DEPLOYMENT: {os.getenv('AZURE_OPENAI_EMBEDDING_DEPLOYMENT')}")
print(f"\n🧠 AZURE_OPENAI_API_VERSION: {os.getenv('AZURE_OPENAI_API_VERSION')}")

embeddings_model = AzureOpenAIEmbeddings(
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    api_key=os.getenv("AZURE_OPENAI_API_KEY"),
    model=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT"),
)

# -------------------- Helper: retry for 503 --------------------
def embed_with_retry(batch: List[str], retries=3, delay=5) -> List[List[float]]:
    for attempt in range(retries):
        try:
            return embeddings_model.embed_documents(batch)
        except Exception as e:
            if "InternalServerError" in str(e) or "503" in str(e):
                print(f"⚠️ Batch failed with 503/ServerError. Retry {attempt+1}/{retries}...")
                time.sleep(delay)
            else:
                raise e
    raise Exception("❌ Failed to embed batch after retries")

# -------------------- 2. Generate embeddings in chunks --------------------
BATCH_SIZE = 50  # safe starting point, can tune based on document length

def generate_embeddings_in_chunks(texts: List[str]) -> List[List[float]]:
    all_embeddings = []
    for i, batch in enumerate(chunked(texts, BATCH_SIZE), 1):
        print(f"🧠 Generating embeddings for batch {i} ({len(batch)} texts)...")
        batch_embeddings = embed_with_retry(batch)
        all_embeddings.extend(batch_embeddings)
    return all_embeddings

def generate_embeddings(texts: List[str]) -> List[List[float]]:
    """
    Generate embeddings for a list of text strings using LangChain + Azure OpenAI.
    """
    if not texts:
        raise ValueError("❌ 'texts' list is empty.")

    # Ensure all items are strings and remove empty strings
    clean_texts = [str(t).strip() for t in texts if t and str(t).strip()]
    if not clean_texts:
        raise ValueError("❌ No valid text content found to embed.")

    print(f"🧠 Generating embeddings for {len(clean_texts)} texts...")
    embeddings_list = generate_embeddings_in_chunks(clean_texts)
    print(f"✅ Generated {len(embeddings_list)} embeddings successfully.")
    return embeddings_list

def generate_embeddings_from_docs(docs: List[Document]) -> List[List[float]]:
    """
    Generate embeddings directly from a list of LangChain Document objects.
    """
    if not docs:
        raise ValueError("❌ 'docs' list is empty.")
    
    texts = [d.page_content for d in docs if d.page_content.strip()]
    return generate_embeddings(texts)

# -------------------- 3. Test Run (optional) --------------------
if __name__ == "__main__":
    # Sample texts to test embedding generation
    sample_texts = [
        "Hello world!",
        "Azure OpenAI embeddings are great for semantic search.",
        "This is a test for embeddings."
    ]

    # Generate embeddings
    embs = generate_embeddings(sample_texts)

    # Print summary
    for i, emb in enumerate(embs):
        print(f"\n🧠 Text: {sample_texts[i]}")
        print(f"Embedding length: {len(emb)}")
        print(f"First 5 values: {emb[:5]}")
