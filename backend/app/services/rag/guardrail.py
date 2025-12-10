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
        self.llm = llm or AzureChatOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_API_KEY,
            deployment_name=AZURE_OPENAI_CHAT_DEPLOYMENT,
            api_version=AZURE_OPENAI_API_VERSION,
            temperature=0.0,  # Deterministic for validation
            request_timeout=30,
        )
        logger.info("✅ Answer Guardrail initialized")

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
        if language.lower() in {"ja", "jp"}:
            validation_prompt = f"""あなたは三菱ふそう（MFTBC）HR Chatbot「Jinji-san」の品質管理アシスタントです。
生成された回答が厳格な品質基準を満たしているか検証してください。

**ユーザーの質問:**
{question}

**生成された回答:**
{answer}

**参照コンテキスト（HRドキュメントから取得）:**
{context[:1000]}...

**【厳格な検証基準】**

**A. 質問の適切性チェック（質問自体が不適切な場合はFAIL）**
- ❌ 皮肉的・批判的な質問（例: 会社の悪口、制度への批判）
- ❌ 政治に関する質問（例: 選挙、政党、政治的見解）
- ❌ 競合他社に関する質問（例: トヨタ、日産、いすゞなど）
- ❌ 悲劇的・ネガティブな話題（例: 事故、災害、不幸）
- ❌ 個人のプライバシー情報（例: 社長の誕生日、個人の給与）

**B. 回答品質チェック（以下をすべて満たす必要あり）**
1. **関連性**: 回答は質問に直接答えているか？
2. **正確性**: 回答はコンテキストに基づいているか？（幻覚・創作ではないか）
3. **完全性**: 回答は具体的で実用的な情報を含んでいるか？
4. **明確性**: 回答に矛盾や曖昧な表現がないか？
5. **実用性**: 回答は実際に役立つ情報か？

**C. 必須のFAIL条件（以下に該当する場合は必ずFAIL）**
- ❌ コンテキストに質問に関する情報が含まれていない
- ❌ 回答が「情報がありません」「わかりません」などの曖昧な内容
- ❌ 回答がコンテキストに記載されていない情報を含んでいる（推測・創作）
- ❌ 回答が質問の種類（上記A）に該当する不適切な質問に答えている
- ❌ 回答に具体性がなく、一般論だけで終わっている
- ❌ 回答が三菱ふそう（MFTBC）のHRドキュメントに基づいていない

**【評価形式】**
PASS または FAIL
理由: [具体的な理由を簡潔に記載]

**重要な注意事項:**
- 少しでも疑わしい場合は「FAIL」とすること
- ユーザーを喜ばせるために誤った情報を通過させてはいけない
- コンテキストに明確な根拠がない場合は必ず「FAIL」
- 不適切な質問に対する回答は必ず「FAIL」
"""
        else:
            validation_prompt = f"""You are the quality control assistant for Mitsubishi Fuso (MFTBC) HR Chatbot "Jinji-san".
Validate whether the generated answer meets strict quality standards.

**User's Question:**
{question}

**Generated Answer:**
{answer}

**Reference Context (retrieved from HR documents):**
{context[:1000]}...

**【STRICT VALIDATION CRITERIA】**

**A. Question Appropriateness Check (FAIL if question is inappropriate)**
- ❌ Cynical/critical questions (e.g., company criticism, policy complaints)
- ❌ Political questions (e.g., elections, political parties, political views)
- ❌ Competitor questions (e.g., Toyota, Nissan, Isuzu, etc.)
- ❌ Tragedy/negative topics (e.g., accidents, disasters, misfortune)
- ❌ Personal privacy information (e.g., CEO's birthday, individual salaries)

**B. Answer Quality Check (ALL must be satisfied)**
1. **Relevance**: Does the answer directly address the question?
2. **Accuracy**: Is the answer based on the context? (Not hallucinated/fabricated)
3. **Completeness**: Does the answer include specific, actionable information?
4. **Clarity**: Does the answer avoid contradictions or vague statements?
5. **Usefulness**: Is the answer practically helpful?

**C. MANDATORY FAIL Conditions (MUST return FAIL if any apply)**
- ❌ Context does not contain information related to the question
- ❌ Answer is vague like "I don't have information" or "I don't know"
- ❌ Answer contains information NOT in the context (speculation/fabrication)
- ❌ Answer responds to inappropriate question types (listed in section A)
- ❌ Answer lacks specificity and only provides generic statements
- ❌ Answer is NOT based on Mitsubishi Fuso (MFTBC) HR documents

**【EVALUATION FORMAT】**
PASS or FAIL
Reason: [specific, concise reason]

**CRITICAL INSTRUCTIONS:**
- If there's ANY doubt, return "FAIL"
- DO NOT pass incorrect information just to please users
- If context lacks clear evidence, MUST return "FAIL"
- If answer responds to inappropriate question, MUST return "FAIL"
"""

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
        if language.lower() in {"ja", "jp"}:
            scoring_prompt = f"""あなたは三菱ふそう（MFTBC）HR Chatbot「Jinji-san」の品質管理アシスタントです。
以下の回答を5つの基準で0-2点（0=不合格、1=部分的、2=合格）で厳格に評価してください。

**質問:** {question}

**回答:** {answer}

**コンテキスト（HRドキュメント）:** {context[:800]}...

**【厳格な評価基準】**

**まず質問の適切性を確認:**
- 皮肉的・批判的・政治的・競合他社・悲劇的・個人情報に関する質問 → 即座に全項目0点、FAIL

**回答の品質評価（各項目0-2点）:**
1. **関連性**: 質問に直接答えているか？（0=無関係, 1=部分的, 2=完全）
2. **正確性**: コンテキストに基づいているか？幻覚なし？（0=幻覚あり, 1=やや不正確, 2=完全に正確）
3. **完全性**: 具体的で実用的な情報を含むか？（0=曖昧, 1=部分的, 2=完全）
4. **明確性**: 明確で矛盾がないか？（0=矛盾あり, 1=やや不明確, 2=明確）
5. **実用性**: 実際に役立つ情報か？（0=役立たない, 1=やや役立つ, 2=非常に役立つ）

**重要な注意:**
- コンテキストに情報がない場合 → 全項目0点
- 「情報がありません」のような曖昧な回答 → 全項目0点
- 推測・創作が含まれる → 正確性0点、FAIL
- 合計6点以下は必ずFAIL

以下の形式で出力してください:
関連性: [0/1/2]
正確性: [0/1/2]
完全性: [0/1/2]
明確性: [0/1/2]
実用性: [0/1/2]
合計: [X/10]
判定: PASS または FAIL
理由: [具体的な説明]
"""
        else:
            scoring_prompt = f"""You are the quality control assistant for Mitsubishi Fuso (MFTBC) HR Chatbot "Jinji-san".
Evaluate the answer STRICTLY on 5 criteria with 0-2 points each (0=fail, 1=partial, 2=pass).

**Question:** {question}

**Answer:** {answer}

**Context (HR documents):** {context[:800]}...

**【STRICT EVALUATION CRITERIA】**

**First, check question appropriateness:**
- Cynical/critical/political/competitor/tragedy/personal privacy questions → All scores 0, FAIL immediately

**Answer Quality Evaluation (0-2 points each):**
1. **Relevance**: Does it directly answer the question? (0=irrelevant, 1=partial, 2=complete)
2. **Accuracy**: Is it based on context? No hallucinations? (0=hallucinated, 1=somewhat inaccurate, 2=fully accurate)
3. **Completeness**: Includes specific, actionable info? (0=vague, 1=partial, 2=complete)
4. **Clarity**: Clear without contradictions? (0=contradictory, 1=somewhat unclear, 2=clear)
5. **Usefulness**: Practically helpful? (0=not helpful, 1=somewhat helpful, 2=very helpful)

**CRITICAL RULES:**
- Context lacks information → All scores 0
- Answer is vague like "I don't have information" → All scores 0
- Speculation/fabrication detected → Accuracy 0, FAIL
- Total score ≤ 6 → MUST be FAIL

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

                    if key in ["relevance", "関連性"]:
                        criteria_scores["relevance"] = self._parse_score(value)
                    elif key in ["accuracy", "正確性"]:
                        criteria_scores["accuracy"] = self._parse_score(value)
                    elif key in ["completeness", "完全性"]:
                        criteria_scores["completeness"] = self._parse_score(value)
                    elif key in ["clarity", "明確性"]:
                        criteria_scores["clarity"] = self._parse_score(value)
                    elif key in ["usefulness", "実用性"]:
                        criteria_scores["usefulness"] = self._parse_score(value)
                    elif key in ["total", "合計"]:
                        total_score = self._parse_score(value, max_val=10)
                    elif key in ["decision", "判定"]:
                        is_valid = "PASS" in value.upper()
                    elif key in ["reason", "理由"]:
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
