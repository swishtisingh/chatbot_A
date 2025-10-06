# test_azure_search.py
import os
from dotenv import load_dotenv
from embeddings import generate_embeddings
from data_loader import load_json_as_documents
from langchain_community.vectorstores import AzureSearch
from langchain_community.embeddings import OpenAIEmbeddings

# Load environment variables
load_dotenv()

# === CONFIGURATION ===
INDEX_NAME = "test-index"
VECTOR_DIM = 1536
DATA_FILE = "data/sample.json"
DEPLOYMENT_NAME = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
AZURE_SEARCH_KEY = os.getenv("AZURE_AI_SEARCH_KEY")
# ======================

def main():
    # 1️⃣ Load documents
    print("📄 Loading documents...")
    docs = load_json_as_documents(DATA_FILE)
    print(f"✅ Loaded {len(docs)} documents.")

    # 2️⃣ Generate embeddings using LangChain OpenAIEmbeddings
    print("🧠 Generating embeddings...")
    embeddings_model = OpenAIEmbeddings(
        deployment=DEPLOYMENT_NAME,
        model="text-embedding-ada-002",
        chunk_size=1,
        openai_api_base=os.getenv("AZURE_OPENAI_ENDPOINT"),
        openai_api_key=os.getenv("AZURE_OPENAI_KEY"),
        openai_api_version="2023-05-15",
        openai_api_type="azure"
    )

    # 3️⃣ Create AzureSearch vectorstore and upload documents
    print(f"🚀 Uploading documents to Azure AI Search index '{INDEX_NAME}'...")
    vectorstore = AzureSearch.from_documents(
        documents=docs,
        embedding=embeddings_model,
        index_name=INDEX_NAME,
        search_type="vector",
        azure_search_endpoint=AZURE_SEARCH_ENDPOINT,
        azure_search_key=AZURE_SEARCH_KEY
    )
    print("🎉 Upload complete!")

if __name__ == "__main__":
    main()
