"""
Full CRUD Test for Azure Custom QnA.
Tests: Create (Add), Read (List), Update, Delete operations.
"""
import sys
import os
from pathlib import Path

# Set UTF-8 encoding for Windows console
if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')

# Add parent directory to path to import azure_qna module
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

from services import azure_qna
import json


def print_separator(title=""):
    print("\n" + "="*80)
    if title:
        print(f"{title}")
        print("="*80)


def test_read_list_qnas(project_name: str):
    """Test 1: READ - List existing QnA pairs."""
    print_separator("TEST 1: READ - List QnA Pairs")

    result = azure_qna.list_qnas(project_name, top=5, skip=0)

    if "error" in result:
        print(f"❌ FAILED: {result['error']}")
        return None

    qnas = result.get('value', [])
    print(f"✓ SUCCESS: Retrieved {len(qnas)} QnA pairs")

    if qnas:
        print("\nSample QnA pairs:")
        for i, qna in enumerate(qnas[:3], 1):
            print(f"\n  {i}. ID: {qna.get('id')}")
            print(f"     Questions: {qna.get('questions', [])[:2]}")
            print(f"     Answer: {qna.get('answer', '')[:80]}...")
            print(f"     Source: {qna.get('source', 'N/A')}")

    return qnas


def test_create_add_qna(project_name: str):
    """Test 2: CREATE - Add a new QnA pair."""
    print_separator("TEST 2: CREATE - Add New QnA Pair")

    # Note: Azure Custom QnA doesn't have a direct "add single QnA" API endpoint
    # You need to use PATCH with "add" operation or import via TSV
    print("⚠ Note: Azure Custom QnA requires using PATCH /qnas with 'add' operation")
    print("   or importing via TSV file. There's no direct POST endpoint.")

    # Using PATCH with add operation
    new_qna = {
        "questions": ["Test question from API", "Another test question"],
        "answer": "This is a test answer created via API.",
        "source": "API_Test",
        "metadata": {"category": "test"}
    }

    url = azure_qna._get_authoring_url(project_name, "/qnas")
    headers = azure_qna._get_authoring_headers()
    params = {"api-version": "2021-10-01"}

    payload = [
        {
            "op": "add",
            "value": new_qna
        }
    ]

    print(f"Adding new QnA...")
    print(f"  Questions: {new_qna['questions']}")
    print(f"  Answer: {new_qna['answer']}")

    import requests
    resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=30.0)

    print(f"\nResponse status: {resp.status_code}")

    if resp.status_code in (200, 202):
        # Check for async operation
        operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

        if operation_location:
            print("Async operation started. Waiting for completion...")
            import time

            # Wait up to 60 seconds for operation to complete
            max_wait = 60
            start_time = time.time()
            last_status = None

            while time.time() - start_time < max_wait:
                op_resp = requests.get(operation_location, headers=headers, timeout=10.0)
                if op_resp.status_code == 200:
                    op_result = op_resp.json()
                    status = op_result.get('status', '').lower()

                    if status != last_status:
                        print(f"  Status: {status}")
                        last_status = status

                    if status == 'succeeded':
                        print("✓ SUCCESS: New QnA added")
                        return True
                    elif status in ('failed', 'cancelled'):
                        print(f"❌ Operation {status}")
                        if 'errors' in op_result:
                            print(f"Errors: {json.dumps(op_result['errors'], indent=2)}")
                        return False
                    elif status in ('notstarted', 'running'):
                        time.sleep(3)  # Wait 3 seconds before checking again
                    else:
                        time.sleep(3)
                else:
                    print(f"⚠ Failed to check operation status: {op_resp.status_code}")
                    return False

            print(f"⚠ Operation timeout after {max_wait} seconds")
            return False
        else:
            print("✓ SUCCESS: New QnA added (sync)")
            return True
    else:
        print(f"❌ FAILED: {resp.status_code}")
        print(f"Response: {resp.text[:500]}")
        return False


def test_update_qna(project_name: str, qna_id: int):
    """Test 3: UPDATE - Modify an existing QnA pair."""
    print_separator(f"TEST 3: UPDATE - Modify QnA ID {qna_id}")

    new_questions = ["Updated test question via API", "Modified question"]
    new_answer = "This answer was updated via API testing."

    print(f"Updating QnA {qna_id}...")
    print(f"  New questions: {new_questions}")
    print(f"  New answer: {new_answer}")

    result = azure_qna.update_qna(
        project_name=project_name,
        qna_id=str(qna_id),
        questions=new_questions,
        answer=new_answer
    )

    if "error" in result:
        print(f"❌ FAILED: {result['error']}")
        if "details" in result:
            print(f"Details: {result['details']}")
        return False

    print(f"✓ SUCCESS: QnA {qna_id} updated")
    return True


def test_delete_qna(project_name: str, qna_id: int):
    """Test 4: DELETE - Remove a QnA pair."""
    print_separator(f"TEST 4: DELETE - Remove QnA ID {qna_id}")

    print(f"Deleting QnA {qna_id}...")

    result = azure_qna.delete_qna(
        project_name=project_name,
        qna_id=str(qna_id)
    )

    if "error" in result:
        print(f"❌ FAILED: {result['error']}")
        if "details" in result:
            print(f"Details: {result['details']}")
        return False

    print(f"✓ SUCCESS: QnA {qna_id} deleted")
    return True


def main():
    """Run full CRUD test suite."""
    from dotenv import load_dotenv

    # Load environment variables
    env_path = Path(__file__).parent.parent / "app" / ".env"
    load_dotenv(dotenv_path=env_path)

    # Get project name
    project_name = os.getenv("AZURE_QNA_PROJECT_EN") or os.getenv("LANG_PROJECT_EN")

    if not project_name:
        print("❌ ERROR: Could not find project name in environment variables")
        return

    print("="*80)
    print("Azure Custom QnA - Full CRUD Test Suite")
    print("="*80)
    print(f"Project: {project_name}")
    print("Tests: CREATE, READ, UPDATE, DELETE")

    results = {
        "read": False,
        "create": False,
        "update": False,
        "delete": False
    }

    # Test 1: READ (List)
    qnas = test_read_list_qnas(project_name)
    if qnas is not None:
        results["read"] = True

    if not qnas:
        print("\n⚠ No existing QnAs found. Skipping UPDATE and DELETE tests.")
        test_qna_id = None
    else:
        test_qna_id = qnas[0].get('id')

    # Test 2: CREATE (Add)
    print("\n" + "-"*80)
    response = input("\nDo you want to test CREATE (Add new QnA)? (yes/no): ").strip().lower()
    if response == 'yes':
        results["create"] = test_create_add_qna(project_name)
    else:
        print("⏭ Skipped CREATE test")

    # Test 3: UPDATE
    if test_qna_id:
        print("\n" + "-"*80)
        print(f"\nTest QnA selected for UPDATE:")
        print(f"  ID: {test_qna_id}")
        print(f"  Questions: {qnas[0].get('questions', [])}")

        response = input("\nDo you want to test UPDATE? (yes/no): ").strip().lower()
        if response == 'yes':
            results["update"] = test_update_qna(project_name, test_qna_id)
        else:
            print("⏭ Skipped UPDATE test")

    # Test 4: DELETE
    if test_qna_id:
        print("\n" + "-"*80)
        response = input(f"\nDo you want to test DELETE on QnA {test_qna_id}? This is permanent! (yes/no): ").strip().lower()
        if response == 'yes':
            results["delete"] = test_delete_qna(project_name, test_qna_id)
        else:
            print("⏭ Skipped DELETE test")

    # Summary
    print_separator("TEST SUMMARY")
    print(f"READ (List):   {'✓ PASSED' if results['read'] else '❌ FAILED'}")
    print(f"CREATE (Add):  {'✓ PASSED' if results['create'] else '⏭ SKIPPED' if not results['create'] and results['create'] is not False else '❌ FAILED'}")
    print(f"UPDATE:        {'✓ PASSED' if results['update'] else '⏭ SKIPPED' if not results['update'] and results['update'] is not False else '❌ FAILED'}")
    print(f"DELETE:        {'✓ PASSED' if results['delete'] else '⏭ SKIPPED' if not results['delete'] and results['delete'] is not False else '❌ FAILED'}")
    print("="*80)


if __name__ == "__main__":
    main()
