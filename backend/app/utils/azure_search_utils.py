# azure_search_utils.py
# ------------------------------------------------------------------
# Upload documents and manage Azure Cognitive Search index using LangChain Community
# ------------------------------------------------------------------

import os
from dotenv import load_dotenv
from langchain_community.vectorstores import AzureSearch
from langchain_community.embeddings import OpenAIEmbeddings
from langchain.schema import Document

# Load environment variables
load_dotenv()

# -------------------- 1. Initialize embeddings --------------------
from langchain_openai import AzureOpenAIEmbeddings

embeddings_model = AzureOpenAIEmbeddings(
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    api_key=os.getenv("AZURE_OPENAI_API_KEY"),
    model=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-ada-002"),
    api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")
)

# -------------------- 2. Create / connect Azure Search index --------------------
def get_vectorstore(documents: list[Document], index_name: str) -> AzureSearch:
    """
    Creates or connects to an Azure Cognitive Search index and uploads documents.
    
    Args:
        documents (list[Document]): List of LangChain Document objects.
        index_name (str): Name of the Azure Search index.
    
    Returns:
        AzureSearch: A LangChain AzureSearch vector store instance.
    """
    endpoint = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
    key = os.getenv("AZURE_AI_SEARCH_KEY")

    if not endpoint or not key:
        raise ValueError("❌ Missing AZURE_AI_SEARCH_ENDPOINT or AZURE_AI_SEARCH_KEY in .env")

    print(f"⚙️ Creating or connecting to Azure Search index '{index_name}'...")

    vectorstore = AzureSearch.from_documents(
        documents=documents,
        embedding=embeddings_model,  # ✅ Add this line
        azure_search_endpoint=endpoint,
        azure_search_key=key,
        index_name=index_name,
    )


    print(f"✅ Azure Search index '{index_name}' is ready with {len(documents)} documents.")
    return vectorstore


# -------------------- 3. Utility function for RAG pipeline --------------------
def load_vectorstore(index_name: str) -> AzureSearch:
    """
    Load an existing Azure Search vector store (without uploading new documents).
    This is what your RAG pipeline should call.
    """
    endpoint = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
    key = os.getenv("AZURE_AI_SEARCH_KEY")

    if not endpoint or not key:
        raise ValueError("❌ Missing AZURE_AI_SEARCH_ENDPOINT or AZURE_AI_SEARCH_KEY in .env")

    vectorstore = AzureSearch(
        azure_search_endpoint=endpoint,
        azure_search_key=key,
        index_name=index_name,
        embedding_function=embeddings_model.embed_query
    )
    return vectorstore


# -------------------- 4. Test Run (optional) --------------------
if __name__ == "__main__":
    # Sample documents
    sample_docs = [
        Document(page_content="Hello world!", metadata={"name": "Sample1"}),
        Document(page_content="Azure OpenAI embeddings are great for semantic search.", metadata={"name": "Sample2"})
    ]

    # Upload documents to index
    index_name = "test-index"
    vectorstore = get_vectorstore(sample_docs, index_name)

    # Load vectorstore
    loaded_vs = load_vectorstore(index_name)

    # Use hybrid_search directly, specify k
    results = loaded_vs.hybrid_search("semantic search", k=2)

    print(f"\n🔍 Retrieved {len(results)} documents:")
    for doc in results:
        print(f"- {doc.page_content}")



