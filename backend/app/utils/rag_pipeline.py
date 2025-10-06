# rag_pipeline.py
# ------------------------------------------------------------------
# RAG pipeline using LangChain + Azure OpenAI + Azure Cognitive Search
# ------------------------------------------------------------------

from typing import Optional
from langchain.vectorstores import AzureSearch
from langchain.chains import RetrievalQA
from langchain.chat_models import AzureChatOpenAI
from langchain.prompts import PromptTemplate
from azure_search_utils import load_vectorstore  # your wrapper for Azure Vector Search
from embeddings import generate_embeddings
from data_loader import load_json_as_documents
import os
import requests

# Load environment variables
AZURE_QNA_ENDPOINT = os.getenv("AZURE_QNA_ENDPOINT")
AZURE_QNA_KEY = os.getenv("AZURE_QNA_KEY")
AZURE_QNA_KB_ID = os.getenv("AZURE_QNA_KB_ID")
SIMILARITY_THRESHOLD = 0.6  # Only use RAG if QnA similarity < 0.6

# -------------------- 1. QnA Service Query --------------------
def query_azure_qna(question: str) -> dict:
    """
    Query Azure QnA service and return the top answer and confidence score.
    """
    url = f"{AZURE_QNA_ENDPOINT}/qnamaker/knowledgebases/{AZURE_QNA_KB_ID}/generateAnswer"
    headers = {
        "Authorization": f"EndpointKey {AZURE_QNA_KEY}",
        "Content-Type": "application/json"
    }
    payload = {"question": question, "top": 1}
    response = requests.post(url, headers=headers, json=payload)
    response.raise_for_status()
    result = response.json()
    
    if not result.get("answers"):
        return {"answer": None, "score": 0.0}
    
    top_answer = result["answers"][0]
    return {"answer": top_answer["answer"], "score": float(top_answer["score"])}

# -------------------- 2. RAG Pipeline using LangChain --------------------
# Initialize Chat Model
llm = AzureChatOpenAI(
    deployment_name=os.getenv("AZURE_CHAT_DEPLOYMENT"),
    model_name=os.getenv("AZURE_CHAT_MODEL"),
    temperature=0,
    api_version="2023-03-15-preview"  # Use the version your Azure deployment supports
)


# Custom prompt to ensure RAG answers don't deviate
PROMPT = """
You are a helpful assistant. Answer the user's question **only** using the information 
provided from the retrieved documents. Do not hallucinate or include external knowledge.
If the answer is not contained in the documents, reply: "I do not have enough information."
Question: {question}
Documents:
{context}
Answer:
"""

prompt_template = PromptTemplate(template=PROMPT, input_variables=["question", "context"])

def rag_answer(question: str, vector_store: AzureSearch) -> str:
    """
    Use RAG to answer a question based on the vector database.
    """
    retriever = vector_store.as_retriever(
        search_type="similarity", 
        search_kwargs={"k": 5}  # top 5 documents
    )
    
    qa_chain = RetrievalQA.from_chain_type(
        llm=llm,
        retriever=retriever,
        chain_type_kwargs={"prompt": prompt_template},
        return_source_documents=False
    )
    
    return qa_chain.run(question)

# -------------------- 3. Unified Pipeline --------------------
def get_answer(question: str, vector_store: AzureSearch) -> str:
    """
    Unified function to decide whether to use QnA or RAG.
    """
    # Step 1: Query QnA
    qna_result = query_azure_qna(question)
    qna_score = qna_result["score"]
    qna_answer = qna_result["answer"]

    # Step 2: Decide based on similarity score
    if qna_score >= SIMILARITY_THRESHOLD and qna_answer:
        return qna_answer
    else:
        # Step 3: Use RAG pipeline
        rag_response = rag_answer(question, vector_store)
        return rag_response

# -------------------- 4. Test Run --------------------
if __name__ == "__main__":
    # Load the vector store
    vector_store = load_vectorstore("your-index-name")

    # Create a retriever
    retriever = vector_store.as_retriever(search_kwargs={"k": 3})

    # Initialize LLM
    llm = AzureChatOpenAI(
        deployment_name=os.getenv("AZURE_CHAT_DEPLOYMENT"),
        model_name=os.getenv("AZURE_CHAT_MODEL"),
        temperature=0,
        api_version="2023-03-15-preview"
    )

    # Combine retriever + LLM (RAG)
    from langchain.chains import RetrievalQA
    qa_chain = RetrievalQA.from_chain_type(
        llm=llm,
        retriever=retriever,
        return_source_documents=True
    )

    # -------------------- Interactive Query --------------------
    while True:
        query = input("\nEnter your query (or 'exit' to quit): ")
        if query.lower() == "exit":
            break

        result = qa_chain.run(query)
        print(f"\n💡 Response:\n{result}")


