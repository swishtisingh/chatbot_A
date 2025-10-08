# test_azure_qna.py
import os
import json
from pathlib import Path
from dotenv import load_dotenv
from backend.app.utils.azure_qna_2 import query_kb, QnAError

# 🔹 Load .env file from backend directory
env_path = Path(__file__).resolve().parents[2] / ".env"   # go up 2 levels to backend/.env
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    print(f"⚠️ .env file not found at {env_path}, relying on system environment variables.")

def test_azure_qna():
    """
    Simple tester to verify azure_qna.py functionality.
    Make sure your .env or environment variables include:
      AZURE_QNA_ENDPOINT
      AZURE_QNA_KEY
      AZURE_QNA_DEPLOYMENT
    """

    project_name = "HRBotENdev"  # ✅ Replace with your Azure QnA project name
    question = "What is Azure Cognitive Search?"  # ✅ Replace with a sample KB question

    try:
        print("🔍 Sending test query to Azure QnA...")
        response = query_kb(question=question, project_name=project_name, top=3)

        print("\n✅ Response received from Azure QnA:")
        print(json.dumps(response, indent=2))

        answers = response.get("answers", [])
        if answers:
            print("\n💬 Top Answer:")
            print(answers[0].get("answer", "No answer text found"))
        else:
            print("\n⚠️ No answers returned from Azure QnA.")

    except QnAError as e:
        print(f"\n❌ QnAError: {e}")
    except Exception as e:
        print(f"\n⚠️ Unexpected error: {e}")

if __name__ == "__main__":
    test_azure_qna()
