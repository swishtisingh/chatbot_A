# Uploads embeddings to Azure AI Search
'''
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes.models import Vector, SearchIndex, SimpleField, ComplexField, SearchableField
from azure.search.documents.indexes import SearchIndexClient
import os

def get_search_client(index_name: str):
    endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
    key = os.getenv("AZURE_SEARCH_KEY")
    return SearchClient(endpoint=endpoint, index_name=index_name, credential=AzureKeyCredential(key))

def create_index(index_name: str, vector_dim: int):
    """
    Create Azure Search index for vector search
    """
    endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
    key = os.getenv("AZURE_SEARCH_KEY")
    index_client = SearchIndexClient(endpoint=endpoint, credential=AzureKeyCredential(key))
    
    fields = [
        SimpleField(name="id", type="Edm.String", key=True),
        SearchableField(name="content", type="Edm.String"),
        ComplexField(name="metadata", fields=[
            SimpleField(name="name", type="Edm.String"),
            SimpleField(name="questions", type="Collection(Edm.String)"),
            SimpleField(name="source", type="Edm.String"),
            SimpleField(name="language", type="Edm.String")
        ]),
        Vector(name="embedding", dimensions=vector_dim, vector_search_configuration="default")
    ]
    
    index = SearchIndex(name=index_name, fields=fields, vector_search={"algorithmConfigurations": [{"name": "default", "kind": "hnsw"}]})
    
    try:
        index_client.create_index(index)
        print(f"✅ Index {index_name} created")
    except Exception as e:
        print(f"⚠️ Index creation skipped: {e}")

def upload_documents(client, documents: list, embeddings: list):
    """
    Upload list of Documents with embeddings to Azure Search
    """
    search_docs = []
    for i, doc in enumerate(documents):
        search_docs.append({
            "id": str(i),
            "content": doc.page_content,
            "metadata": doc.metadata,
            "embedding": embeddings[i]
        })
    result = client.upload_documents(search_docs)
    print("✅ Documents uploaded:", result)
'''