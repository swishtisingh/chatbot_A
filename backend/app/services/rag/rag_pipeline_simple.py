# NOTE: RAG temporarily disabled in this file per client request.
# All RAG source code is preserved in multiline comments for future reactivation.
'''
-----------------------------------------------------------------------------
RAG DISABLED (CLIENT REQUEST - TEMPORARY)
The client has asked us to switch off the RAG pipeline for now.
Original RAG source code is preserved below for future reactivation.
-----------------------------------------------------------------------------
"""
Simplified RAG Pipeline with Guardrails
========================================

Flow:
1. User Query (Any Language)
2. Try CQA (Azure Custom QnA)
3. If CQA fails/low confidence → FALLBACK:
   a. Translate query to English
   b. Search Vector Database
   c. LLM Generate Answer
   d. Guardrail Validation
   e. If PASS → Translate to target language → Return
   f. If FAIL → Return "cannot be found" message
"""

import os
import time
import logging
from pathlib import Path
from dotenv import load_dotenv
from typing import Dict, Any, Optional, List

from langchain_openai import AzureChatOpenAI, AzureOpenAIEmbeddings
from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential
from azure.search.documents.models import VectorizedQuery

from app.services.azure_qna import query_kb
from app.services.azure_translator import get_translator, AzureTranslatorError
from app.services.rag.guardrail import get_guardrail


env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)

logger = logging.getLogger(__name__)


# Azure Search Configuration
AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
AZURE_SEARCH_KEY = os.getenv("AZURE_AI_SEARCH_KEY")
AZURE_SEARCH_INDEX = os.getenv("AZURE_SEARCH_INDEX_NAME")

# Azure OpenAI Configuration
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_CHAT_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT")
AZURE_OPENAI_EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")

# CQA Configuration
AZURE_QNA_PROJECT_EN = os.getenv("AZURE_QNA_PROJECT_EN")
AZURE_QNA_PROJECT_JP = os.getenv("AZURE_QNA_PROJECT_JP")
CQA_CONFIDENCE_THRESHOLD = float(os.getenv("CQA_CONFIDENCE_THRESHOLD", "0.80"))

# Guardrail Configuration
ENABLE_GUARDRAIL = os.getenv("ENABLE_GUARDRAIL", "1") == "1"


class SimpleRAGPipeline:
    """
    Simplified RAG pipeline: CQA → Translation → Vector Search → LLM → Guardrail
    """

    def __init__(self):
        """Initialize all components."""
        logger.info("🚀 Initializing Simple RAG Pipeline with Guardrails...")

        # Azure Search Client
        self.search_client = SearchClient(
            endpoint=AZURE_SEARCH_ENDPOINT,
            index_name=AZURE_SEARCH_INDEX,
            credential=AzureKeyCredential(AZURE_SEARCH_KEY)
        )
        logger.info("✅ Azure Search client initialized")

        # Azure OpenAI Embeddings
        self.embeddings = AzureOpenAIEmbeddings(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_API_KEY,
            azure_deployment=AZURE_OPENAI_EMBEDDING_DEPLOYMENT,
            api_version=AZURE_OPENAI_API_VERSION,
        )
        logger.info("✅ Azure OpenAI Embeddings initialized")

        # Azure OpenAI Chat LLM
        self.llm = AzureChatOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_API_KEY,
            deployment_name=AZURE_OPENAI_CHAT_DEPLOYMENT,
            api_version=AZURE_OPENAI_API_VERSION,
            temperature=0.3,
            request_timeout=60,
        )
        logger.info("✅ Azure OpenAI Chat LLM initialized")

        # Azure Translator
        try:
            self.translator = get_translator()
            logger.info("✅ Azure Translator initialized")
        except Exception as e:
            logger.error(f"❌ Azure Translator initialization failed: {e}")
            self.translator = None

        # Guardrail LLM
        if ENABLE_GUARDRAIL:
            try:
                self.guardrail = get_guardrail()
                logger.info("✅ Guardrail LLM initialized")
            except Exception as e:
                logger.warning(f"⚠️ Guardrail initialization failed: {e}")
                self.guardrail = None
        else:
            self.guardrail = None
            logger.info("Guardrail is disabled")

        logger.info("✅ Simple RAG Pipeline ready!")

    def get_answer(
        self,
        query: str,
        language: str = "en",
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Main RAG flow with guardrails.

        Flow:
        1. Try CQA
        2. If fail → Translate to English → Vector Search → LLM → Guardrail → Translate back

        Args:
            query: User question (any language)
            language: User's language (en, ja, etc.)
            session_id: Session ID for context (optional)

        Returns:
            Dict with answer, source, confidence, etc.
        """
        start_time = time.time()
        original_query = query
        original_language = language

        logger.info(f"🔍 Simple RAG Query: '{query}' (lang: {language})")

        # ============================================================
        # STEP 1: Try Azure Custom QnA
        # ============================================================
        project_name = AZURE_QNA_PROJECT_JP if language == "ja" else AZURE_QNA_PROJECT_EN
        logger.info(f"[CQA] Trying Azure Custom QnA (project: {project_name})...")

        try:
            cqa_response = query_kb(
                query,
                project_name=project_name,
                top=1,
                timeout=10.0,
            )

            if cqa_response and "answers" in cqa_response and cqa_response["answers"]:
                best_answer = max(
                    cqa_response["answers"],
                    key=lambda a: float(a.get("confidenceScore", 0.0))
                )

                answer_text = (best_answer.get("answer") or "").strip()
                confidence = float(best_answer.get("confidenceScore") or 0.0)
                qna_id = best_answer.get("id")

                logger.info(f"[CQA] Got answer | id={qna_id} | conf={confidence:.3f}")

                # Check if CQA answer is good enough
                if confidence >= CQA_CONFIDENCE_THRESHOLD and answer_text:
                    logger.info(f"[CQA] High confidence ({confidence:.3f} >= {CQA_CONFIDENCE_THRESHOLD}). Using CQA answer.")

                    total_time_ms = int((time.time() - start_time) * 1000)
                    return {
                        "answer": answer_text,
                        "confidenceScore": confidence,
                        "source": "azure_cqa",
                        "qnaId": qna_id,
                        "metadata": {
                            "_pipeline": {
                                "workflow": "cqa_direct",
                                "cqa_status": "success",
                                "rag_status": "skipped",
                                "guardrail_status": "skipped",
                            },
                            "generation_time_ms": total_time_ms,
                        },
                    }
                else:
                    logger.info(f"[CQA] Low confidence ({confidence:.3f} < {CQA_CONFIDENCE_THRESHOLD}). Proceeding to RAG fallback.")

        except Exception as e:
            logger.warning(f"[CQA] Failed: {e}. Proceeding to RAG fallback.")

        # ============================================================
        # STEP 2: RAG FALLBACK FLOW
        # ============================================================
        logger.info("[RAG FALLBACK] Starting RAG pipeline...")

        # Step 2a: Translate query to English (if not already English)
        english_query = query
        if language != "en":
            if not self.translator:
                logger.error("[RAG FALLBACK] Translator not available. Cannot proceed.")
                return self._not_found_response(original_language)

            try:
                logger.info(f"[TRANSLATE] Translating query from {language} to English...")
                english_query = self.translator.translate(
                    text=query,
                    target_language="en",
                    source_language=language
                )
                logger.info(f"[TRANSLATE] Query translated: '{english_query}'")
            except Exception as e:
                logger.error(f"[TRANSLATE] Translation failed: {e}")
                return self._not_found_response(original_language)

        # Step 2b: Search Vector Database
        logger.info("[VECTOR SEARCH] Searching vector database...")
        try:
            search_results = self._vector_search(english_query, top_k=5)
            logger.info(f"[VECTOR SEARCH] Retrieved {len(search_results)} documents")

            if not search_results:
                logger.warning("[VECTOR SEARCH] No results found")
                return self._not_found_response(original_language)

        except Exception as e:
            logger.error(f"[VECTOR SEARCH] Search failed: {e}")
            return self._not_found_response(original_language)

        # Step 2c: LLM Generate Answer
        logger.info("[LLM] Generating answer...")
        try:
            # Build context from search results
            context_sections = []
            for idx, result in enumerate(search_results, start=1):
                content = result.get("answer") or result.get("content") or ""
                context_sections.append(f"[Document {idx}]\n{content}\n")
            context = "\n".join(context_sections)

            # Generate answer in English
            generated_answer = self._generate_answer(english_query, context, language="en")
            logger.info(f"[LLM] Answer generated: '{generated_answer[:100]}...'")

        except Exception as e:
            logger.error(f"[LLM] Answer generation failed: {e}")
            return self._not_found_response(original_language)

        # Step 2d: Guardrail Validation
        if ENABLE_GUARDRAIL and self.guardrail:
            logger.info("[GUARDRAIL] Validating answer quality...")
            try:
                is_valid, reason = self.guardrail.validate(
                    question=english_query,
                    answer=generated_answer,
                    context=context,
                    language="en"
                )

                logger.info(f"[GUARDRAIL] Result: {'PASS' if is_valid else 'FAIL'} | Reason: {reason}")

                if not is_valid:
                    logger.warning(f"[GUARDRAIL] Answer failed validation: {reason}")
                    return self._not_found_response(original_language)

            except Exception as e:
                logger.error(f"[GUARDRAIL] Validation failed: {e}")
                # Fail-safe: if guardrail fails, reject the answer
                return self._not_found_response(original_language)
        else:
            logger.info("[GUARDRAIL] Guardrail disabled, skipping validation")

        # Step 2e: Translate answer back to target language
        final_answer = generated_answer
        if original_language != "en":
            if not self.translator:
                logger.error("[TRANSLATE] Translator not available for answer translation")
                return self._not_found_response(original_language)

            try:
                logger.info(f"[TRANSLATE] Translating answer from English to {original_language}...")
                final_answer = self.translator.translate(
                    text=generated_answer,
                    target_language=original_language,
                    source_language="en"
                )
                logger.info(f"[TRANSLATE] Answer translated to {original_language}")
            except Exception as e:
                logger.error(f"[TRANSLATE] Answer translation failed: {e}")
                # Use English answer if translation fails
                final_answer = generated_answer

        # Return successful response
        total_time_ms = int((time.time() - start_time) * 1000)
        logger.info(f"✅ RAG complete in {total_time_ms}ms")

        return {
            "answer": final_answer,
            "confidenceScore": 0.85,  # Default confidence for RAG
            "source": "rag_with_guardrail",
            "metadata": {
                "_pipeline": {
                    "workflow": "cqa_fallback_to_rag_with_guardrail",
                    "cqa_status": "low_confidence",
                    "rag_status": "success",
                    "guardrail_status": "pass" if ENABLE_GUARDRAIL else "skipped",
                    "translation_used": original_language != "en",
                },
                "generation_time_ms": total_time_ms,
                "search_results": [
                    {
                        "intent_id": r.get("intent_id"),
                        "score": r.get("score"),
                        "snippet": (r.get("answer") or "")[:150]
                    }
                    for r in search_results[:3]
                ],
            },
        }

    def _vector_search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """
        Perform vector search in Azure AI Search.

        Args:
            query: Search query (should be in English)
            top_k: Number of results to return

        Returns:
            List of search result dictionaries
        """
        # Generate query embedding
        query_vector = self.embeddings.embed_query(query)

        # Create vector query
        vector_query = VectorizedQuery(
            vector=query_vector,
            k_nearest_neighbors=top_k * 2,
            fields="content_vector",
        )

        # Execute hybrid search (keyword + vector + semantic)
        search_params = {
            "search_text": query,
            "vector_queries": [vector_query],
            "top": top_k,
            "select": ["intent_id", "title", "content", "answer", "questions", "language", "source"],
        }

        # Try with semantic ranking first
        try:
            search_params["query_type"] = "semantic"
            search_params["semantic_configuration_name"] = "hr-semantic-config"
            results = list(self.search_client.search(**search_params))
        except Exception:
            # Fallback without semantic ranking
            logger.warning("Semantic ranking not available, using basic hybrid search")
            search_params.pop("query_type", None)
            search_params.pop("semantic_configuration_name", None)
            results = list(self.search_client.search(**search_params))

        # Convert to list of dicts
        search_results = []
        for result in results:
            search_results.append({
                "intent_id": result.get("intent_id", ""),
                "answer": result.get("answer") or result.get("content") or "",
                "questions": result.get("questions") or [],
                "score": result.get("@search.score", 0.0),
                "rerank_score": result.get("@search.reranker_score"),
                "language": result.get("language", "unknown"),
                "source": result.get("source", ""),
            })

        return search_results

    def _generate_answer(self, query: str, context: str, language: str = "en") -> str:
        """
        Generate answer using LLM.

        Args:
            query: User question
            context: Retrieved context
            language: Generation language

        Returns:
            Generated answer
        """
        if language.lower() in {"ja", "jp"}:
            system_prompt = """あなたは三菱ふそうのHRアシスタントです。
提供されたドキュメントの内容だけを使用し、丁寧で実務的な回答を作成してください。

重要なルール:
- ドキュメントに情報がない場合は推測しない
- リンクやURLはそのまま保持する
- 会社を指すときは『当社（三菱ふそう）』と表現する
- 簡潔で明確な回答を心がける
"""
            user_prompt = f"""質問: {query}

参照ドキュメント:
{context}

上記の情報のみを使用して、質問に答えてください。"""
        else:
            system_prompt = """You are the Mitsubishi Fuso HR assistant.
Use ONLY the provided documents to craft a professional, helpful answer.

Important rules:
- Do NOT make up information if it's not in the documents
- Preserve any links/URLs exactly as they appear
- Refer to the company as "Mitsubishi Fuso" or "MFTBC"
- Keep answers concise and clear
"""
            user_prompt = f"""Question: {query}

Reference documents:
{context}

Using ONLY the information above, provide a clear answer."""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        response = self.llm.invoke(messages)
        return response.content.strip()

    def _not_found_response(self, language: str) -> Dict[str, Any]:
        """
        Return 'cannot be found' response in the appropriate language.

        Args:
            language: Target language

        Returns:
            Response dict with "cannot be found" message
        """
        if language.lower() in {"ja", "jp"}:
            message = "申し訳ございません。ご質問に対する情報を見つけることができませんでした。HRサービスデスクにお問い合わせいただくか、別の言い方でお試しください。"
        else:
            message = "I apologize, but I couldn't find specific information about that. Please contact the HR Service Desk for assistance or try rephrasing your question."

        return {
            "answer": message,
            "confidenceScore": 0.0,
            "source": "not_found",
            "metadata": {
                "_pipeline": {
                    "workflow": "not_found",
                    "cqa_status": "low_confidence",
                    "rag_status": "failed",
                    "guardrail_status": "fail",
                },
            },
        }


# Global pipeline instance
_pipeline: Optional[SimpleRAGPipeline] = None


def get_simple_rag_pipeline() -> SimpleRAGPipeline:
    """Get or create global simple RAG pipeline instance."""
    global _pipeline
    if _pipeline is None:
        _pipeline = SimpleRAGPipeline()
    return _pipeline


def get_answer_simple_rag(
    query: str,
    language: str = "en",
    session_id: Optional[str] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Convenience function to get answer using simple RAG pipeline.

    Args:
        query: User question
        language: User's language
        session_id: Session ID (optional)

    Returns:
        Answer dict
    """
    pipeline = get_simple_rag_pipeline()
    return pipeline.get_answer(query, language, session_id)


__all__ = [
    "SimpleRAGPipeline",
    "get_simple_rag_pipeline",
    "get_answer_simple_rag",
]

'''

from typing import Dict, Any, Optional


def get_simple_rag_pipeline():
    # RAG disabled; no pipeline instance.
    return None


def get_answer_simple_rag(
    query: str,
    language: str = "en",
    session_id: Optional[str] = None,
    **kwargs,
) -> Dict[str, Any]:
    return {
        "answer": "I do not have enough information.",
        "confidenceScore": 0.0,
        "source": "rag_disabled",
        "metadata": {
            "_pipeline": {
                "workflow": "rag_disabled",
                "cqa_status": "not_run",
                "rag_status": "disabled",
                "is_fallback": True,
            }
        },
    }
