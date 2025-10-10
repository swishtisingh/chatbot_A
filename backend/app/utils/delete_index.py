# delete_index.py
from azure.core.credentials import AzureKeyCredential
from azure.search.documents.indexes import SearchIndexClient
import os
from dotenv import load_dotenv

load_dotenv()
endpoint = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
key = os.getenv("AZURE_AI_SEARCH_KEY")
index_name = "fuso-hr-documents"

index_client = SearchIndexClient(endpoint=endpoint, credential=AzureKeyCredential(key))

try:
    index_client.delete_index(index_name)
    print(f"✅ Index '{index_name}' deleted successfully!")
except Exception as e:
    print("⚠️ Index may not exist:", e)
