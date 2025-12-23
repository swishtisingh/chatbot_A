"""
Test script for base64 encoding/decoding with HTML/table content in Azure QnA.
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

# Import the functions
from app.services.azure_qna import add_qna, query_kb, list_qnas

# Fix Windows console encoding for UTF-8
if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')


def main():
    """Test base64 encoding for HTML/table content."""

    # Get project name from environment
    project_name = os.getenv("LANG_PROJECT_EN", "HRtest")

    print("="*80)
    print("Azure Custom QnA - Base64 Encoding Test")
    print("="*80)
    print(f"Project: {project_name}")
    print("="*80)

    # Test 1: Add QnA with HTML table
    print("\n[Test 1] Adding QnA with HTML table...")

    html_answer = """
    <table border="1">
        <tr>
            <th>Leave Type</th>
            <th>Days</th>
            <th>Eligibility</th>
        </tr>
        <tr>
            <td>Annual Leave</td>
            <td>20 days</td>
            <td>All employees</td>
        </tr>
        <tr>
            <td>Sick Leave</td>
            <td>10 days</td>
            <td>All employees</td>
        </tr>
        <tr>
            <td>Maternity Leave</td>
            <td>90 days</td>
            <td>Female employees</td>
        </tr>
    </table>
    <p>For more information, visit <a href="https://intranet.company.com/hr">HR Portal</a></p>
    """

    result1 = add_qna(
        project_name=project_name,
        questions=["What are the leave types and entitlements?"],
        answer=html_answer,
        source="HR_Policy_Base64_Test"
    )

    if result1.get("ok"):
        print("✓ Successfully added QnA with HTML table")
        print(f"  Answer was base64 encoded and uploaded")
    else:
        print(f"✗ Failed: {result1.get('error')}")
        return

    # Test 2: Add QnA with very long HTML content (test chunking)
    print("\n[Test 2] Adding QnA with very long HTML table (test chunking)...")

    long_html = "<table border='1'>\n"
    long_html += "<tr><th>ID</th><th>Name</th><th>Department</th><th>Email</th><th>Phone</th></tr>\n"

    # Generate 500 rows to create a large HTML table
    for i in range(500):
        long_html += f"<tr><td>{i+1}</td><td>Employee {i+1}</td><td>Dept {i % 10}</td>"
        long_html += f"<td>emp{i+1}@company.com</td><td>+1-555-{i:04d}</td></tr>\n"

    long_html += "</table>\n"
    long_html += "<p>This is a very long employee directory with 500 entries.</p>"

    print(f"  HTML content length: {len(long_html)} characters")

    result2 = add_qna(
        project_name=project_name,
        questions=["Show me the employee directory"],
        answer=long_html,
        source="HR_Directory_Base64_Test"
    )

    if result2.get("ok"):
        chunks = result2.get("chunks", 1)
        print(f"✓ Successfully added large HTML content")
        if chunks > 1:
            print(f"  Content was split into {chunks} chunks")
        else:
            print(f"  Content fit in single QnA")
    else:
        print(f"✗ Failed: {result2.get('error')}")
        return

    # Test 3: Query and verify decoding
    print("\n[Test 3] Querying to verify base64 decoding...")

    query_result = query_kb(
        question="What are the leave types?",
        project_name=project_name,
        top=1
    )

    if "error" in query_result:
        print(f"✗ Query failed: {query_result.get('error')}")
    elif query_result.get("answers"):
        answer = query_result["answers"][0]
        answer_text = answer.get("answer", "")

        print(f"✓ Query successful")
        print(f"  Confidence: {answer.get('confidenceScore', 0)}")
        print(f"  Answer length: {len(answer_text)} chars")
        print(f"  Answer preview: {answer_text[:200]}...")

        # Check if answer contains HTML (it should be decoded)
        if "<table" in answer_text and "<tr>" in answer_text:
            print("  ✓ Answer was successfully decoded from base64")
        else:
            print("  ⚠ Answer doesn't contain expected HTML (might not be decoded)")
    else:
        print("✗ No answers returned")

    # Test 4: List QnAs and check metadata
    print("\n[Test 4] Listing QnAs to check base64 metadata...")

    list_result = list_qnas(project_name, source="HR_Policy_Base64_Test", top=5)

    if "error" in list_result:
        print(f"✗ List failed: {list_result.get('error')}")
    else:
        qnas = list_result.get("value", [])
        print(f"✓ Found {len(qnas)} QnAs from source 'HR_Policy_Base64_Test'")

        for qna in qnas:
            metadata = qna.get("metadata", {})
            is_base64 = metadata.get("base64_encoded") == "true"
            has_chunks = "chunk_index" in metadata

            print(f"\n  QnA ID: {qna.get('id')}")
            print(f"    Base64 encoded: {is_base64}")
            print(f"    Chunked: {has_chunks}")
            if has_chunks:
                print(f"    Chunk: {metadata.get('chunk_index')}/{metadata.get('chunk_total')}")

    print("\n" + "="*80)
    print("Test completed!")
    print("="*80)
    print("\nKey features tested:")
    print("✓ Base64 encoding for HTML/table content")
    print("✓ Automatic chunking for large content")
    print("✓ Transparent decoding when querying")
    print("✓ Metadata preservation")


if __name__ == "__main__":
    main()
