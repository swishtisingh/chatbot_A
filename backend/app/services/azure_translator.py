"""
Azure Translator Service
========================

Provides translation functionality using Azure Cognitive Services Translator API.
Used as a fallback strategy to improve RAG retrieval quality by:
1. Translating non-English queries to English
2. Searching in English document base
3. Translating results back to user's language
"""

import os
import uuid
import requests
import logging
from typing import Optional, List, Dict
from pathlib import Path
from dotenv import load_dotenv


env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)

logger = logging.getLogger(__name__)


class AzureTranslatorError(Exception):
    """Exception raised when Azure Translator API fails."""
    pass


class AzureTranslator:
    """Azure Cognitive Services Translator API client."""

    def __init__(
        self,
        key: Optional[str] = None,
        endpoint: Optional[str] = None,
        region: Optional[str] = None,
    ):
        """
        Initialize Azure Translator client.

        Args:
            key: Azure Translator subscription key
            endpoint: Azure Translator endpoint URL
            region: Azure region (e.g., 'japaneast')
        """
        self.key = key or os.getenv("AZURE_TRANSLATOR_KEY")
        self.endpoint = endpoint or os.getenv(
            "AZURE_TRANSLATOR_ENDPOINT",
            "https://api.cognitive.microsofttranslator.com"
        )
        self.region = region or os.getenv("AZURE_TRANSLATOR_REGION", "japaneast")

        if not self.key:
            raise AzureTranslatorError("Azure Translator key is required")

        # Ensure endpoint doesn't have trailing slash
        self.endpoint = self.endpoint.rstrip("/")

        logger.info(
            f"✅ Azure Translator initialized (region: {self.region}, endpoint: {self.endpoint})"
        )

    def translate(
        self,
        text: str,
        target_language: str,
        source_language: Optional[str] = None,
    ) -> str:
        """
        Translate text to target language.

        Args:
            text: Text to translate
            target_language: Target language code (e.g., 'en', 'ja')
            source_language: Source language code (optional, auto-detected if None)

        Returns:
            Translated text

        Raises:
            AzureTranslatorError: If translation fails
        """
        if not text or not text.strip():
            return text

        # If source and target are the same, no translation needed
        if source_language and source_language == target_language:
            logger.debug(f"Source and target language are the same ({target_language}), skipping translation")
            return text

        try:
            path = "/translate"
            constructed_url = f"{self.endpoint}{path}"

            params = {
                "api-version": "3.0",
                "to": target_language,
            }

            if source_language:
                params["from"] = source_language

            headers = {
                "Ocp-Apim-Subscription-Key": self.key,
                "Ocp-Apim-Subscription-Region": self.region,
                "Content-type": "application/json",
                "X-ClientTraceId": str(uuid.uuid4()),
            }

            body = [{"text": text}]

            response = requests.post(
                constructed_url,
                params=params,
                headers=headers,
                json=body,
                timeout=10.0,
            )

            if response.status_code != 200:
                error_msg = f"Azure Translator API returned status {response.status_code}: {response.text}"
                logger.error(error_msg)
                raise AzureTranslatorError(error_msg)

            result = response.json()

            if not result or len(result) == 0:
                raise AzureTranslatorError("Empty response from Azure Translator")

            translations = result[0].get("translations", [])
            if not translations:
                raise AzureTranslatorError("No translations in response")

            translated_text = translations[0].get("text", "")

            logger.info(
                f"[TRANSLATOR] {source_language or 'auto'} → {target_language}: "
                f"'{text[:50]}...' → '{translated_text[:50]}...'"
            )

            return translated_text

        except requests.RequestException as e:
            error_msg = f"Network error during translation: {str(e)}"
            logger.error(error_msg)
            raise AzureTranslatorError(error_msg) from e
        except Exception as e:
            error_msg = f"Translation failed: {str(e)}"
            logger.error(error_msg)
            raise AzureTranslatorError(error_msg) from e

    def translate_batch(
        self,
        texts: List[str],
        target_language: str,
        source_language: Optional[str] = None,
    ) -> List[str]:
        """
        Translate multiple texts to target language in a single API call.

        Args:
            texts: List of texts to translate
            target_language: Target language code
            source_language: Source language code (optional)

        Returns:
            List of translated texts

        Raises:
            AzureTranslatorError: If translation fails
        """
        if not texts:
            return []

        # If source and target are the same, no translation needed
        if source_language and source_language == target_language:
            logger.debug(f"Source and target language are the same ({target_language}), skipping batch translation")
            return texts

        try:
            path = "/translate"
            constructed_url = f"{self.endpoint}{path}"

            params = {
                "api-version": "3.0",
                "to": target_language,
            }

            if source_language:
                params["from"] = source_language

            headers = {
                "Ocp-Apim-Subscription-Key": self.key,
                "Ocp-Apim-Subscription-Region": self.region,
                "Content-type": "application/json",
                "X-ClientTraceId": str(uuid.uuid4()),
            }

            body = [{"text": text} for text in texts]

            response = requests.post(
                constructed_url,
                params=params,
                headers=headers,
                json=body,
                timeout=15.0,
            )

            if response.status_code != 200:
                error_msg = f"Azure Translator API returned status {response.status_code}: {response.text}"
                logger.error(error_msg)
                raise AzureTranslatorError(error_msg)

            results = response.json()

            if len(results) != len(texts):
                raise AzureTranslatorError(
                    f"Expected {len(texts)} translations, got {len(results)}"
                )

            translated_texts = []
            for result in results:
                translations = result.get("translations", [])
                if not translations:
                    raise AzureTranslatorError("Missing translation in batch response")
                translated_texts.append(translations[0].get("text", ""))

            logger.info(
                f"[TRANSLATOR] Batch translated {len(texts)} texts from "
                f"{source_language or 'auto'} → {target_language}"
            )

            return translated_texts

        except requests.RequestException as e:
            error_msg = f"Network error during batch translation: {str(e)}"
            logger.error(error_msg)
            raise AzureTranslatorError(error_msg) from e
        except Exception as e:
            error_msg = f"Batch translation failed: {str(e)}"
            logger.error(error_msg)
            raise AzureTranslatorError(error_msg) from e


# Global translator instance
_translator: Optional[AzureTranslator] = None


def get_translator() -> AzureTranslator:
    """Get or create global Azure Translator instance."""
    global _translator
    if _translator is None:
        try:
            _translator = AzureTranslator()
        except AzureTranslatorError as e:
            logger.warning(f"Failed to initialize Azure Translator: {e}")
            raise
    return _translator


def translate_text(
    text: str,
    target_language: str,
    source_language: Optional[str] = None,
) -> str:
    """
    Convenience function to translate text.

    Args:
        text: Text to translate
        target_language: Target language code
        source_language: Source language code (optional)

    Returns:
        Translated text, or original text if translation fails
    """
    try:
        translator = get_translator()
        return translator.translate(text, target_language, source_language)
    except Exception as e:
        logger.warning(f"Translation failed, returning original text: {e}")
        return text


__all__ = [
    "AzureTranslator",
    "AzureTranslatorError",
    "get_translator",
    "translate_text",
]
