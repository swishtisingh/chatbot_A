"""
Compare RAG Pipeline v1 vs v2

Run both pipelines side-by-side to compare:
- Search results
- Answer quality
- Response time
- Confidence scores
"""

import time
from typing import Dict, Any

print("\n" + "="*80)
print("RAG Pipeline Comparison: v1 vs v2")
print("="*80)

# Test queries
test_queries = [
    {
        "query": "通勤費の申請方法を教えてください",
        "language": "ja",
        "description": "Japanese - Commuting expense application"
    },
    {
        "query": "How do I apply for vacation leave?",
        "language": "en",
        "description": "English - Vacation leave process"
    },
    {
        "query": "健康診断はいつですか",
        "language": "ja",
        "description": "Japanese - Health checkup timing"
    },
]


def test_v1(query: str, language: str) -> Dict[str, Any]:
    """Test old RAG pipeline."""
    try:
        from rag_pipeline import get_answer_rag, load_vectorstore
        import os

        # Load vector store (v1 way)
        vector_store = load_vectorstore(
            index_name=os.getenv("AZURE_SEARCH_INDEX_NAME", "fuso-hr-documents-v2")
        )

        start_time = time.time()
        result = get_answer_rag(
            query=query,
            vector_store=vector_store,
            language=language,
            top_k_rag=5
        )
        elapsed_ms = int((time.time() - start_time) * 1000)

        return {
            "answer": result.get("answer", ""),
            "confidence": result.get("confidenceScore", 0.0),
            "time_ms": elapsed_ms,
            "source": result.get("source", ""),
            "metadata": result.get("metadata", {})
        }
    except Exception as e:
        return {
            "error": str(e),
            "answer": f"Error: {e}",
            "confidence": 0.0,
            "time_ms": 0
        }


def test_v2(query: str, language: str) -> Dict[str, Any]:
    """Test new RAG pipeline."""
    try:
        from rag_pipeline_v2 import get_answer_rag

        start_time = time.time()
        result = get_answer_rag(
            query=query,
            language=language,
            top_k=10,
            use_reranking=True,
            use_query_rewriting=False  # No context for standalone test
        )
        elapsed_ms = int((time.time() - start_time) * 1000)

        return {
            "answer": result.get("answer", ""),
            "confidence": result.get("confidenceScore", 0.0),
            "time_ms": elapsed_ms,
            "source": result.get("source", ""),
            "metadata": result.get("metadata", {})
        }
    except Exception as e:
        return {
            "error": str(e),
            "answer": f"Error: {e}",
            "confidence": 0.0,
            "time_ms": 0
        }


def print_result(version: str, result: Dict[str, Any]):
    """Pretty print result."""
    print(f"\n{version}:")
    print(f"{'─'*70}")

    if "error" in result:
        print(f"❌ Error: {result['error']}")
        return

    print(f"Answer: {result['answer'][:200]}...")
    print(f"\nConfidence: {result['confidence']:.2f}")
    print(f"Time: {result['time_ms']}ms")
    print(f"Source: {result['source']}")

    if result.get("metadata"):
        meta = result["metadata"]
        print(f"\nMetadata:")
        if "num_results" in meta:
            print(f"  Results: {meta['num_results']}")
        if "query_rewritten" in meta and meta["query_rewritten"]:
            print(f"  Query rewritten: {meta['query_rewritten']}")
        if "generation_time_ms" in meta:
            print(f"  Generation: {meta['generation_time_ms']}ms")
        if "retrieval_time_ms" in meta:
            print(f"  Retrieval: {meta['retrieval_time_ms']}ms")


def compare_results(v1_result: Dict, v2_result: Dict):
    """Compare and highlight differences."""
    print(f"\n{'─'*70}")
    print("Comparison:")
    print(f"{'─'*70}")

    # Time comparison
    if v1_result["time_ms"] > 0 and v2_result["time_ms"] > 0:
        time_diff = v2_result["time_ms"] - v1_result["time_ms"]
        if time_diff < 0:
            print(f"⚡ v2 is {abs(time_diff)}ms FASTER")
        elif time_diff > 0:
            print(f"⚠️  v2 is {time_diff}ms slower")
        else:
            print(f"⏱️  Same response time")

    # Confidence comparison
    if v1_result["confidence"] > 0 and v2_result["confidence"] > 0:
        conf_diff = v2_result["confidence"] - v1_result["confidence"]
        if conf_diff > 0.05:
            print(f"✅ v2 has {conf_diff:.2f} HIGHER confidence")
        elif conf_diff < -0.05:
            print(f"⚠️  v2 has {abs(conf_diff):.2f} lower confidence")
        else:
            print(f"📊 Similar confidence scores")

    # Answer comparison
    if v1_result["answer"] != v2_result["answer"]:
        print(f"📝 Answers differ")
        v1_len = len(v1_result["answer"])
        v2_len = len(v2_result["answer"])
        print(f"   v1: {v1_len} chars")
        print(f"   v2: {v2_len} chars")


def main():
    """Run comparison tests."""
    print("\nTesting both pipelines...\n")

    results_summary = []

    for test_case in test_queries:
        print("\n" + "="*80)
        print(f"Test: {test_case['description']}")
        print(f"Query: {test_case['query']}")
        print(f"Language: {test_case['language']}")
        print("="*80)

        # Test v1
        print("\n🔷 Testing v1...")
        v1_result = test_v1(test_case['query'], test_case['language'])
        print_result("v1 (Old Pipeline)", v1_result)

        # Test v2
        print("\n🔶 Testing v2...")
        v2_result = test_v2(test_case['query'], test_case['language'])
        print_result("v2 (New Pipeline)", v2_result)

        # Compare
        compare_results(v1_result, v2_result)

        # Store for summary
        results_summary.append({
            "query": test_case['query'],
            "v1_time": v1_result["time_ms"],
            "v2_time": v2_result["time_ms"],
            "v1_conf": v1_result["confidence"],
            "v2_conf": v2_result["confidence"],
        })

    # Final summary
    print("\n\n" + "="*80)
    print("OVERALL SUMMARY")
    print("="*80)

    total_v1_time = sum(r["v1_time"] for r in results_summary if r["v1_time"] > 0)
    total_v2_time = sum(r["v2_time"] for r in results_summary if r["v2_time"] > 0)
    avg_v1_conf = sum(r["v1_conf"] for r in results_summary) / len(results_summary)
    avg_v2_conf = sum(r["v2_conf"] for r in results_summary) / len(results_summary)

    print(f"\nTotal Response Time:")
    print(f"  v1: {total_v1_time}ms")
    print(f"  v2: {total_v2_time}ms")
    if total_v2_time < total_v1_time:
        print(f"  ✅ v2 is {total_v1_time - total_v2_time}ms faster overall")
    else:
        print(f"  ⚠️  v2 is {total_v2_time - total_v1_time}ms slower overall")

    print(f"\nAverage Confidence:")
    print(f"  v1: {avg_v1_conf:.2f}")
    print(f"  v2: {avg_v2_conf:.2f}")
    if avg_v2_conf > avg_v1_conf:
        print(f"  ✅ v2 has {(avg_v2_conf - avg_v1_conf):.2f} higher confidence")
    else:
        print(f"  ⚠️  v2 has {(avg_v1_conf - avg_v2_conf):.2f} lower confidence")

    print(f"\nFeature Comparison:")
    print(f"  Hybrid Search: v1 ❌ | v2 ✅")
    print(f"  Semantic Ranking: v1 ❌ | v2 ✅")
    print(f"  Reranking: v1 ❌ | v2 ✅")
    print(f"  Query Rewriting: v1 ❌ | v2 ✅")
    print(f"  Clean Data Support: v1 ❌ | v2 ✅")
    print(f"  Detailed Metrics: v1 ❌ | v2 ✅")

    print("\n" + "="*80)
    print("✅ Comparison complete!")
    print("="*80 + "\n")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  Test interrupted by user")
    except Exception as e:
        print(f"\n\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
