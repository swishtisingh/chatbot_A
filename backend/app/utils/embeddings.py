# embeddings.py
# ------------------------------------------------------------------
# Create embeddings using LangChain + Azure OpenAI (text-embedding-ada-002)
# ------------------------------------------------------------------

import os
from typing import List
from dotenv import load_dotenv
from langchain_community.embeddings import OpenAIEmbeddings

# Load environment variables
load_dotenv()

# -------------------- 1. Initialize LangChain Embeddings --------------------
# Uses Azure OpenAI embedding deployment
embeddings_model = OpenAIEmbeddings(
    model="text-embedding-ada-002",                  # Your Azure embedding model
    deployment="text-embedding-ada-002",            # Azure deployment name
    chunk_size=1                                    # Process one document at a time
)

# -------------------- 2. Generate embeddings --------------------
def generate_embeddings(texts: List[str]) -> List[List[float]]:
    """
    Generate embeddings for a list of text strings using LangChain + Azure OpenAI.

    Args:
        texts (List[str]): List of text strings to embed.

    Returns:
        List[List[float]]: List of embedding vectors.
    """
    if not texts:
        raise ValueError("❌ 'texts' list is empty.")

    # Ensure all items are strings and remove empty strings
    clean_texts = [str(t).strip() for t in texts if t and str(t).strip()]
    if not clean_texts:
        raise ValueError("❌ No valid text content found to embed.")

    print(f"🧠 Generating embeddings for {len(clean_texts)} texts...")
    embeddings_list = embeddings_model.embed_documents(clean_texts)
    print(f"✅ Generated {len(embeddings_list)} embeddings successfully.")
    return embeddings_list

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
