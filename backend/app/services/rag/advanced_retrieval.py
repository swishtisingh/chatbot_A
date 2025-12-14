"""
Advanced Retrieval Strategies for Improved RAG Quality
=======================================================

This module provides enhanced retrieval strategies to address semantic search quality issues:

1. **Multi-Query Retrieval**: Generate query variations to capture different aspects
2. **Contextual Compression**: Filter and compress retrieved chunks
3. **Ensemble Retrieval**: Combine multiple retrieval strategies
4. **Semantic Reranking**: Use LLM to rerank results by relevance

These strategies work with the existing Azure AI Search hybrid search.
"""

import os
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
from dotenv import load_dotenv

from langchain_core.prompts import PromptTemplate
from langchain_openai import AzureChatOpenAI
from langchain.retrievers import (
    ContextualCompressionRetriever,
    EnsembleRetriever,
)
from langchain.retrievers.multi_query import MultiQueryRetriever
from langchain_core.documents import Document


env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)

logger = logging.getLogger(__name__)


AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_CHAT_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")


class MultiQueryGenerator:
    """Generate multiple query variations to improve retrieval coverage."""

    def __init__(self, llm: Optional[AzureChatOpenAI] = None):
        self.llm = llm or AzureChatOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_API_KEY,
            deployment_name=AZURE_OPENAI_CHAT_DEPLOYMENT,
            api_version=AZURE_OPENAI_API_VERSION,
            temperature=0.3,
            request_timeout=30,
        )

    def generate_queries(self, query: str, language: str = "en", num_queries: int = 3) -> List[str]:
        """
        Generate multiple query variations to capture different search aspects.

        Args:
            query: Original user query
            language: Query language (en or ja)
            num_queries: Number of variations to generate

        Returns:
            List of query variations (including original)
        """
        if language.lower() in {"ja", "jp"}:
            prompt = f"""あなたは検索クエリの生成アシスタントです。
ユーザーの質問に対して、異なる角度から検索するための{num_queries}つのバリエーションを生成してください。

元の質問: {query}

以下のような観点でバリエーションを作成してください:
1. より具体的な表現
2. より一般的な表現
3. 同義語や関連語を使った表現

各バリエーションを1行ずつ、番号なしで出力してください。
"""
        else:
            prompt = f"""You are a search query generator. Generate {num_queries} different variations of the user's question to search from different angles.

Original question: {query}

Create variations that:
1. Are more specific
2. Are more general
3. Use synonyms or related terms

Output each variation on a new line without numbering.
"""

        try:
            messages = [{"role": "user", "content": prompt}]
            response = self.llm.invoke(messages)
            variations = [line.strip() for line in response.content.strip().split("\n") if line.strip()]

            # Add original query
            all_queries = [query] + variations[:num_queries]
            logger.info(f"[MULTI-QUERY] Generated {len(all_queries)} query variations")
            return all_queries

        except Exception as e:
            logger.error(f"Multi-query generation failed: {e}")
            return [query]  # Return original only


class SemanticReranker:
    """Rerank search results using LLM-based relevance scoring."""

    def __init__(self, llm: Optional[AzureChatOpenAI] = None):
        self.llm = llm or AzureChatOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_API_KEY,
            deployment_name=AZURE_OPENAI_CHAT_DEPLOYMENT,
            api_version=AZURE_OPENAI_API_VERSION,
            temperature=0.0,  # Deterministic for ranking
            request_timeout=30,
        )

    def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 5,
        language: str = "en"
    ) -> List[Dict[str, Any]]:
        """
        Rerank documents using LLM-based relevance scoring.

        Args:
            query: User query
            documents: List of document dicts with 'content' or 'answer' field
            top_k: Number of top documents to return
            language: Query language

        Returns:
            Reranked list of documents with relevance scores
        """
        if not documents:
            return []

        # For large document sets, only rerank top candidates
        candidates = documents[:min(20, len(documents))]

        if language.lower() in {"ja", "jp"}:
            prompt = f"""質問と複数の文書が与えられます。各文書が質問にどの程度関連しているかを0～10のスコアで評価してください。

質問: {query}

各文書を評価し、以下の形式で出力してください:
1: [スコア]
2: [スコア]
...

文書:
"""
        else:
            prompt = f"""Given a question and multiple documents, rate how relevant each document is to answering the question on a scale of 0-10.

Question: {query}

Rate each document and output in this format:
1: [score]
2: [score]
...

Documents:
"""

        # Add document snippets
        for i, doc in enumerate(candidates, 1):
            content = doc.get("answer") or doc.get("content") or ""
            snippet = content[:300] + "..." if len(content) > 300 else content
            prompt += f"\n{i}. {snippet}\n"

        try:
            messages = [{"role": "user", "content": prompt}]
            response = self.llm.invoke(messages)

            # Parse scores
            scores = {}
            for line in response.content.strip().split("\n"):
                if ":" in line:
                    try:
                        idx_str, score_str = line.split(":", 1)
                        idx = int(idx_str.strip())
                        score = float(score_str.strip())
                        scores[idx - 1] = score  # 0-indexed
                    except Exception:
                        continue

            # Apply scores and sort
            for i, doc in enumerate(candidates):
                doc["llm_relevance_score"] = scores.get(i, 0.0)

            reranked = sorted(candidates, key=lambda d: d.get("llm_relevance_score", 0.0), reverse=True)
            logger.info(f"[RERANKER] Reranked {len(candidates)} documents")

            return reranked[:top_k]

        except Exception as e:
            logger.error(f"LLM reranking failed: {e}")
            return candidates[:top_k]


class ContextualCompressor:
    """Compress and filter retrieved documents to improve relevance."""

    def __init__(self, llm: Optional[AzureChatOpenAI] = None):
        self.llm = llm or AzureChatOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_API_KEY,
            deployment_name=AZURE_OPENAI_CHAT_DEPLOYMENT,
            api_version=AZURE_OPENAI_API_VERSION,
            temperature=0.0,
            request_timeout=30,
        )

    def compress(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        language: str = "en"
    ) -> List[Dict[str, Any]]:
        """
        Extract only the relevant parts of each document that answer the query.

        Args:
            query: User query
            documents: Retrieved documents
            language: Query language

        Returns:
            Compressed documents with only relevant content
        """
        if not documents:
            return []

        compressed = []

        for doc in documents[:10]:  # Compress top 10 only
            content = doc.get("answer") or doc.get("content") or ""

            if len(content) < 500:
                # Short enough, keep as is
                compressed.append(doc)
                continue

            if language.lower() in {"ja", "jp"}:
                prompt = f"""以下の文書から、この質問に答えるために関連する部分のみを抽出してください:

質問: {query}

文書:
{content}

関連する部分のみを抽出してください（元の文を保持）:
"""
            else:
                prompt = f"""Extract only the parts of this document that are relevant to answering the question:

Question: {query}

Document:
{content}

Extract only relevant parts (preserve original sentences):
"""

            try:
                messages = [{"role": "user", "content": prompt}]
                response = self.llm.invoke(messages)
                compressed_content = response.content.strip()

                # Create compressed version
                compressed_doc = doc.copy()
                compressed_doc["answer"] = compressed_content
                compressed_doc["original_length"] = len(content)
                compressed_doc["compressed_length"] = len(compressed_content)
                compressed.append(compressed_doc)

                logger.debug(
                    f"[COMPRESSOR] Compressed {len(content)} → {len(compressed_content)} chars"
                )

            except Exception as e:
                logger.warning(f"Compression failed for doc, keeping original: {e}")
                compressed.append(doc)

        return compressed


class EnhancedRetriever:
    """
    Enhanced retrieval combining multiple strategies:
    - Multi-query expansion
    - Hybrid search (keyword + vector + semantic)
    - LLM-based reranking
    - Contextual compression
    """

    def __init__(self):
        self.multi_query_generator = MultiQueryGenerator()
        self.semantic_reranker = SemanticReranker()
        self.contextual_compressor = ContextualCompressor()
        logger.info("✅ Enhanced Retriever initialized")

    def retrieve(
        self,
        query: str,
        search_function,  # Function that performs hybrid search
        language: str = "en",
        top_k: int = 5,
        use_multi_query: bool = True,
        use_reranking: bool = True,
        use_compression: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Enhanced retrieval with multiple strategies.

        Args:
            query: User query
            search_function: Callable that performs search (e.g., hybrid_search)
            language: Query language
            top_k: Final number of documents to return
            use_multi_query: Enable multi-query expansion
            use_reranking: Enable LLM-based reranking
            use_compression: Enable contextual compression

        Returns:
            List of enhanced search results
        """
        all_results = []
        seen_intent_ids = set()

        # Step 1: Multi-query expansion (optional)
        if use_multi_query:
            queries = self.multi_query_generator.generate_queries(query, language, num_queries=2)
            logger.info(f"[ENHANCED RETRIEVAL] Using {len(queries)} query variations")
        else:
            queries = [query]

        # Step 2: Execute search for each query variation
        for q in queries:
            results = search_function(q, language)

            # Deduplicate by intent_id
            for result in results:
                intent_id = result.get("intent_id")
                if intent_id and intent_id not in seen_intent_ids:
                    seen_intent_ids.add(intent_id)
                    all_results.append(result)

        logger.info(f"[ENHANCED RETRIEVAL] Retrieved {len(all_results)} unique documents")

        if not all_results:
            return []

        # Step 3: LLM-based reranking (optional)
        if use_reranking and len(all_results) > top_k:
            all_results = self.semantic_reranker.rerank(
                query=query,
                documents=all_results,
                top_k=top_k * 2,  # Get more for compression
                language=language
            )
            logger.info(f"[ENHANCED RETRIEVAL] Reranked to top {len(all_results)} documents")

        # Step 4: Contextual compression (optional)
        if use_compression:
            all_results = self.contextual_compressor.compress(
                query=query,
                documents=all_results[:top_k * 2],
                language=language
            )
            logger.info(f"[ENHANCED RETRIEVAL] Compressed {len(all_results)} documents")

        # Return top_k results
        return all_results[:top_k]


# Global instance
_enhanced_retriever: Optional[EnhancedRetriever] = None


def get_enhanced_retriever() -> EnhancedRetriever:
    """Get or create global enhanced retriever instance."""
    global _enhanced_retriever
    if _enhanced_retriever is None:
        _enhanced_retriever = EnhancedRetriever()
    return _enhanced_retriever


__all__ = [
    "MultiQueryGenerator",
    "SemanticReranker",
    "ContextualCompressor",
    "EnhancedRetriever",
    "get_enhanced_retriever",
]
