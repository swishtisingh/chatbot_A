"""
Test script for adding QnA pairs to Azure Custom QnA using the add_qna function.
"""

import sys
import os
from pathlib import Path
from dotenv import load_dotenv

# Add parent directories to path
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

# Load environment variables
env_path = backend_dir / "app" / ".env"
load_dotenv(dotenv_path=env_path)

# Import the function
from app.services.azure_qna import add_qna

# Fix Windows console encoding for UTF-8
if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')


def main():
    """Test adding QnA pairs to Azure Custom QnA."""

    # Get project name from environment
    project_name = os.getenv("LANG_PROJECT_EN", "HRtest")

    print("="*80)
    print("Azure Custom QnA - Add QnA Test")
    print("="*80)
    print(f"Project: {project_name}")
    print("="*80)

    # Example 1: Simple QnA with one question
    print("\n[Test 1] Adding simple QnA with one question...")
    result1 = add_qna(
        project_name=project_name,
        questions=["What is the office address?"],
        answer="The office is located at 123 Main Street, Tokyo, Japan.",
        source="Office_Info"
    )

    if result1.get("ok"):
        print("✓ Successfully added QnA #1")
    else:
        print(f"✗ Failed to add QnA #1: {result1.get('error')}")
        if "details" in result1:
            print(f"  Details: {result1['details']}")

    # Example 2: QnA with multiple question variations
    print("\n[Test 2] Adding QnA with multiple question variations...")
    result2 = add_qna(
        project_name=project_name,
        questions=[
            "What is the leave policy?",
            "How many days of leave do I get?",
            "Annual leave allowance"
        ],
        answer="Employees are entitled to 20 days of annual leave per year. Leave must be approved by your manager at least 2 weeks in advance.",
        source="HR_Policy",
        metadata={"topic": "leave", "department": "HR"}
    )

    if result2.get("ok"):
        print("✓ Successfully added QnA #2 with multiple questions")
    else:
        print(f"✗ Failed to add QnA #2: {result2.get('error')}")
        if "details" in result2:
            print(f"  Details: {result2['details']}")

    # Example 3: QnA with markdown links (preserved)
    print("\n[Test 3] Adding QnA with markdown links...")
    result3 = add_qna(
        project_name=project_name,
        questions=["Where can I find the employee handbook?"],
        answer="You can download the employee handbook from [our intranet](https://intranet.company.com/handbook) or contact HR at [[hr@company.com]]",
        source="HR_Resources"
    )

    if result3.get("ok"):
        print("✓ Successfully added QnA #3 with markdown links")
    else:
        print(f"✗ Failed to add QnA #3: {result3.get('error')}")
        if "details" in result3:
            print(f"  Details: {result3['details']}")

    # Example 4: Long answer (will be truncated)
    print("\n[Test 4] Adding QnA with very long answer (will be truncated)...")
    long_answer = "This is a test answer. " * 2000  # ~50,000 chars (exceeds 25k limit)
    result4 = add_qna(
        project_name=project_name,
        questions=["Test long answer"],
        answer=long_answer,
        source="Test"
    )

    if result4.get("ok"):
        print("✓ Successfully added QnA #4 (answer was auto-truncated)")
    else:
        print(f"✗ Failed to add QnA #4: {result4.get('error')}")
        if "details" in result4:
            print(f"  Details: {result4['details']}")

    print("\n" + "="*80)
    print("Test completed!")
    print("="*80)
    print("\nNote: You can check the added QnAs in Azure Language Studio:")
    print("https://language.cognitive.azure.com/")


if __name__ == "__main__":
    main()
