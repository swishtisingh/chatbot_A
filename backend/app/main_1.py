'''
from utils.data_loader import load_all_json_as_documents
from utils.embeddings import generate_embeddings
from utils.azure_search import get_search_client, create_index, upload_documents

# Load documents
docs = load_all_json_as_documents([
    "../../data/Jinji-san-en.json",
    "../../data/Jinji-san-jp.json"
])
print(f"Loaded {len(docs)} documents")

# Generate embeddings
deployment_id = "text-embedding-3-large"  # Azure OpenAI deployment
texts = [doc.page_content for doc in docs]
embeddings = generate_embeddings(texts, deployment_id)

# Create index if not exists
index_name = "rag-qa-index"
vector_dim = len(embeddings[0])
create_index(index_name, vector_dim)

# Upload to Azure Search
client = get_search_client(index_name)
upload_documents(client, docs, embeddings)
'''