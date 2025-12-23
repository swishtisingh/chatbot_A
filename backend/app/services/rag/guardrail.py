"""
Guardrail LLM for Answer Quality Validation
===========================================

This module implements a guardrail LLM that validates whether the generated answer
is sufficient and accurate before sending it to the user.

The guardrail checks:
1. Does the answer actually address the user's question?
2. Is the answer based on the retrieved context (not hallucinated)?
3. Is the answer complete and actionable?
4. Does the answer avoid contradictions or vague statements?
"""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv
from typing import Dict, Tuple
from langchain_openai import AzureChatOpenAI


env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)

logger = logging.getLogger(__name__)


AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_CHAT_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")


class AnswerGuardrail:
    """
    LLM-based guardrail to validate answer quality before sending to user.
    """

    def __init__(self, llm=None):
        """Initialize guardrail with LLM."""
        if llm is not None:
            self.llm = llm
        elif all([AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_CHAT_DEPLOYMENT, AZURE_OPENAI_API_VERSION]):
            try:
                self.llm = AzureChatOpenAI(
                    azure_endpoint=AZURE_OPENAI_ENDPOINT,
                    api_key=AZURE_OPENAI_API_KEY,
                    deployment_name=AZURE_OPENAI_CHAT_DEPLOYMENT,
                    api_version=AZURE_OPENAI_API_VERSION,
                    temperature=0.0,  # Deterministic for validation
                    request_timeout=30,
                )
                logger.info("✅ Answer Guardrail initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize Answer Guardrail LLM: {str(e)[:200]}. Guardrail will be disabled.")
                self.llm = None
        else:
            logger.info("Azure OpenAI credentials missing. Answer Guardrail will be disabled.")
            self.llm = None

    def validate(
        self,
        question: str,
        answer: str,
        context: str,
        language: str = "en"
    ) -> Tuple[bool, str]:
        """
        Validate whether the answer is good enough to send to the user.

        Args:
            question: User's original question
            answer: Generated answer to validate
            context: Retrieved context used to generate answer
            language: Language of the question/answer

        Returns:
            Tuple of (is_valid: bool, reason: str)
            - is_valid: True if answer passes validation, False otherwise
            - reason: Explanation of validation result
        """
        # Single English-only validation prompt (question/answer already in English from translation)
        validation_prompt = f"""You are the quality control assistant for Mitsubishi Fuso (MFTBC) HR Chatbot "Jinji-san".
Validate whether the generated answer meets strict quality standards.

**User's Question:**
{question}

**Generated Answer:**
{answer}

**Reference Context (retrieved from HR documents):**
{context[:1000]}...

**【VALIDATION CRITERIA】**

**A. Question Type Classification**
- ✅ SMALL TALK (greetings, thanks, how are you, casual chat) → PASS (always allowed)
- ✅ HR-RELATED QUESTIONS → Validate using criteria B & C below
- ✅ OFF-TOPIC (weather, sports, news) with polite redirect → PASS (appropriate handling)
- ❌ INAPPROPRIATE (cynical, political, competitor, tragedy, personal info) → FAIL

**B. Answer Quality Check (for HR questions ONLY)**
1. **Relevance**: Does answer directly address the question?
2. **Accuracy**: Is answer based on context? (Not hallucinated/fabricated)
3. **Completeness**: Includes specific, actionable information?
4. **Clarity**: No contradictions or vague statements?
5. **Usefulness**: Practically helpful?

**C. MANDATORY FAIL Conditions (for HR questions ONLY)**
- ❌ Context completely lacks information related to question
- ❌ Answer is vague like "I don't have information" or "I don't know"
- ❌ Answer contains SIGNIFICANT fabricated info NOT in context
- ❌ Answer is entirely generic with no specific details
- ❌ Answer directly contradicts MFTBC HR documents

**【EVALUATION FORMAT】**
PASS or FAIL
Reason: [specific, concise reason]

**CRITICAL INSTRUCTIONS:**
- Small talk / polite redirects → PASS (appropriate responses)
- If answer is MOSTLY accurate and helpful, even if not perfect → PASS
- Minor omissions or lack of full detail → OK to PASS
- Only FAIL if answer is clearly wrong, fabricated, or unhelpful
- PASS answers that provide useful, accurate information based on context
"""

        if self.llm is None:
            # If LLM not available, skip validation and pass (allow answer through)
            logger.debug("Guardrail LLM not available, skipping validation")
            return True, "Guardrail disabled - answer allowed"
        
        try:
            messages = [{"role": "user", "content": validation_prompt}]
            response = self.llm.invoke(messages)
            result = response.content.strip()

            # Parse result
            lines = result.split("\n")
            decision_line = lines[0].strip().upper()
            is_valid = "PASS" in decision_line

            # Extract reason
            reason = "No reason provided"
            for line in lines:
                if line.strip().lower().startswith("reason:") or line.strip().lower().startswith("理由:"):
                    reason = line.split(":", 1)[1].strip()
                    break

            logger.info(f"[GUARDRAIL] Decision: {'PASS' if is_valid else 'FAIL'} | Reason: {reason}")

            return is_valid, reason

        except Exception as e:
            logger.error(f"[GUARDRAIL] Validation failed with error: {e}")
            # On error, fail safe: assume answer is invalid
            return False, f"Validation error: {str(e)}"

    def validate_with_score(
        self,
        question: str,
        answer: str,
        context: str,
        language: str = "en"
    ) -> Dict:
        """
        Validate answer and return detailed score breakdown.

        Returns:
            Dict with:
            - is_valid: bool
            - overall_score: float (0.0-1.0)
            - criteria_scores: dict of individual criteria scores
            - reason: str
        """
        # Single English-only scoring prompt (same as validate method)
        scoring_prompt = f"""You are the quality control assistant for Mitsubishi Fuso (MFTBC) HR Chatbot "Jinji-san".
Evaluate the answer STRICTLY on 5 criteria with 0-2 points each (0=fail, 1=partial, 2=pass).

**Question:** {question}

**Answer:** {answer}

**Context (HR documents):** {context[:800]}...

**【EVALUATION CRITERIA】**

**First, classify question type:**
- Small talk / polite redirects → Give full points (2/2 all criteria), PASS
- HR questions → Evaluate using criteria below
- Inappropriate questions → All scores 0, FAIL immediately

**Answer Quality Evaluation (0-2 points each for HR questions):**
1. **Relevance**: Directly answers question? (0=irrelevant, 1=partial, 2=complete)
2. **Accuracy**: Based on context? No hallucinations? (0=hallucinated, 1=mostly accurate, 2=fully accurate)
3. **Completeness**: Specific, actionable info? (0=no details, 1=some details, 2=comprehensive)
4. **Clarity**: Clear without contradictions? (0=contradictory, 1=mostly clear, 2=very clear)
5. **Usefulness**: Practically helpful? (0=not helpful, 1=somewhat helpful, 2=very helpful)

**CRITICAL RULES:**
- Small talk → All 2/2, PASS (appropriate handling)
- Context completely lacks information → All 0, FAIL
- Vague answer like "I don't have information" → All 0, FAIL
- SIGNIFICANT fabrication → Accuracy 0, FAIL
- Total score ≤ 5 → FAIL (was 6, now more lenient)
- Total score 6-7 → Consider context, usually PASS if mostly accurate
- Total score ≥ 8 → PASS

Output in this format:
Relevance: [0/1/2]
Accuracy: [0/1/2]
Completeness: [0/1/2]
Clarity: [0/1/2]
Usefulness: [0/1/2]
Total: [X/10]
Decision: PASS or FAIL
Reason: [specific explanation]
"""

        if self.llm is None:
            # If LLM not available, return default score (passing)
            logger.debug("Guardrail LLM not available, returning default score")
            return {
                "relevance": 2,
                "accuracy": 2,
                "completeness": 2,
                "clarity": 2,
                "usefulness": 2,
                "total": 10,
                "decision": "PASS",
                "reason": "Guardrail disabled - default passing score"
            }
        
        try:
            messages = [{"role": "user", "content": scoring_prompt}]
            response = self.llm.invoke(messages)
            result = response.content.strip()

            # Parse scores
            criteria_scores = {}
            total_score = 0
            is_valid = False
            reason = "No reason provided"

            for line in result.split("\n"):
                line = line.strip()
                if ":" in line:
                    key, value = line.split(":", 1)
                    key = key.strip().lower()
                    value = value.strip()

                    if key == "relevance":
                        criteria_scores["relevance"] = self._parse_score(value)
                    elif key == "accuracy":
                        criteria_scores["accuracy"] = self._parse_score(value)
                    elif key == "completeness":
                        criteria_scores["completeness"] = self._parse_score(value)
                    elif key == "clarity":
                        criteria_scores["clarity"] = self._parse_score(value)
                    elif key == "usefulness":
                        criteria_scores["usefulness"] = self._parse_score(value)
                    elif key == "total":
                        total_score = self._parse_score(value, max_val=10)
                    elif key == "decision":
                        is_valid = "PASS" in value.upper()
                    elif key == "reason":
                        reason = value

            # Calculate overall score (0.0-1.0)
            overall_score = total_score / 10.0 if total_score > 0 else 0.0

            logger.info(
                f"[GUARDRAIL DETAILED] Score: {overall_score:.2f} | "
                f"Decision: {'PASS' if is_valid else 'FAIL'}"
            )

            return {
                "is_valid": is_valid,
                "overall_score": overall_score,
                "criteria_scores": criteria_scores,
                "reason": reason,
            }

        except Exception as e:
            logger.error(f"[GUARDRAIL] Detailed validation failed: {e}")
            return {
                "is_valid": False,
                "overall_score": 0.0,
                "criteria_scores": {},
                "reason": f"Validation error: {str(e)}",
            }

    @staticmethod
    def _parse_score(value: str, max_val: int = 2) -> int:
        """Parse score from string like '2' or '2/2' or '[2]'."""
        try:
            # Extract first number
            import re
            match = re.search(r'\d+', value)
            if match:
                score = int(match.group())
                return min(score, max_val)
            return 0
        except Exception:
            return 0


# Global instance
_guardrail: AnswerGuardrail = None


def get_guardrail() -> AnswerGuardrail:
    """Get or create global guardrail instance."""
    global _guardrail
    if _guardrail is None:
        _guardrail = AnswerGuardrail()
    return _guardrail


__all__ = ["AnswerGuardrail", "get_guardrail"]
