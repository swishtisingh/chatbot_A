#create embeddings
'''
import os
import openai
from typing import List

# -------------------- 1. Set Azure OpenAI credentials --------------------
openai.api_base = os.getenv("AZURE_OPENAI_ENDPOINT")  # e.g., "https://<your-resource>.openai.azure.com/"
openai.api_key = os.getenv("AZURE_OPENAI_KEY")
openai.api_type = "azure"
openai.api_version = "2023-05-15"  # Required for Azure

# -------------------- 2. Generate embeddings --------------------
def generate_embeddings(texts: List[str], deployment_id: str) -> List[List[float]]:
    """
    Generate embeddings for a list of texts using Azure OpenAI
    """
    embeddings = []
    batch_size = 20

    for i in range(0, len(texts), batch_size):
        batch = texts[i:i+batch_size]

        response = openai.Embedding.create(
            engine=deployment_id,  # Your Azure OpenAI embedding deployment name
            input=batch
        )

        for item in response['data']:
            embeddings.append(item['embedding'])

    return embeddings
'''