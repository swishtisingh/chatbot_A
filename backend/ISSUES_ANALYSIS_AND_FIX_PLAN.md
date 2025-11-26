# 🔍 HR Chatbot Issues Analysis & Fix Plan

**Date:** 2025-11-26
**Status:** Analysis Complete | Ready for Implementation

---

## 📋 **Issue Summary**

| # | Issue | Severity | Impact | Complexity |
|---|-------|----------|--------|------------|
| 1 | Misunderstood not tracked when bot fails | 🔴 HIGH | Analytics broken, can't measure failure rate | 🟢 LOW |
| 2 | "Salary" keywords not working in Azure CQA | 🟠 MEDIUM | Users can't find salary info via CQA | 🟡 MEDIUM |
| 3 | Language consistency EN/JA | 🟡 LOW | Already fixed with translation approach | 🟢 DONE |

---

## 🔎 **Issue 1: Misunderstood Not Tracked**

### **Problem Description:**
When the chatbot cannot answer a question (returns fallback message), it should mark the message as `is_failed=True` for analytics, but this is **inconsistent** across different failure scenarios.

### **Current Behavior:**

#### ✅ **Working Cases** (is_failed=True set correctly):
1. **Empty answer** (chat.py:318-332)
   ```python
   if not formatted_answer:
       # ... set fallback message
       is_failed=True  # ✅ Correctly set
   ```

2. **HTTP 404 raised** (chat.py:350)
   ```python
   raise HTTPException(status_code=404, detail="No answer found")
   # Frontend must interpret 404 as failed
   ```

#### ❌ **NOT Working Cases** (is_failed NOT set):
1. **Low confidence from RAG** (chat.py:364-374)
   ```python
   bot_mid = insert_message(
       ...
       is_failed=bool(is_pipeline_fallback),  # ⚠️ Depends on is_pipeline_fallback
       # But is_pipeline_fallback is only True when answer is EMPTY
       # NOT when confidence is low!
   )
   ```

2. **Fallback strings detected** (rag_pipeline_v2.py:355-357, 405-410)
   ```python
   # When LLM returns these:
   # "I apologize, but I couldn't find specific information..."
   # "申し訳ありませんが、この件に関する情報をドキュメントから確認できませんでした..."

   # Confidence is set to 0.0-0.3, but is_failed is NOT set!
   ```

### **Root Cause:**
The `is_failed` flag logic in `chat.py` only checks if answer is **empty**, not if it's a **fallback message** or has **low confidence**.

### **Evidence:**
```python
# chat.py:318-322
if not formatted_answer:  # ❌ Only checks empty
    is_pipeline_fallback = True
    is_failed=True

# chat.py:352
response_mode = "fallback" if is_pipeline_fallback else "answer"

# chat.py:364-374
bot_mid = insert_message(
    ...
    is_failed=bool(is_pipeline_fallback),  # ❌ Only True when empty
)
```

**Problem:** `is_pipeline_fallback` is only set to `True` when answer is empty (line 322), NOT when:
- Confidence < threshold
- LLM returns fallback strings
- No relevant documents found but LLM generates generic answer

### **Impact:**
- ❌ Analytics dashboards show **incorrect success rates**
- ❌ Can't identify which queries need better documentation
- ❌ No automated alerts for high failure rates
- ❌ Insights API (`/insights/summary`) underreports failures

---

## 🔎 **Issue 2: "Salary" Keywords Not Working in Azure CQA**

### **Problem Description:**
Queries containing "salary" (English) or "給与" (Japanese) return no results from Azure CQA, even though documents exist.

### **Current Status:**
**Note:** Your architecture currently uses **RAG-only** (no Azure CQA integration in the `/ask` endpoint).

```python
# chat.py:213-217
ans_result = get_answer_rag(  # ✅ Only RAG called
    query=req.question,
    language=final_lang,
    session_id=session_id,
)
# ❌ Azure CQA (azure_qna.py) is NOT called here!
```

### **Investigation Findings:**

#### ✅ **Salary data EXISTS** in your index:
- Found 451 occurrences of "salary"/"Salary"/"給与" across data files
- Files: `jinji-san-en-clean.json`, `jinji-san-jp-clean.json`, `Jinji-san-en.json`, etc.

#### ❓ **But is it indexed?**
Need to verify:
1. Are salary documents in Azure Search index?
2. Are they properly tokenized?
3. Does vector search find them?

### **Potential Root Causes:**

#### **Option A: Not Using Azure CQA**
- Your `/ask` endpoint calls `get_answer_rag()` which uses **Azure Search + LLM**
- Azure CQA (`azure_qna.py`) is defined but **never called**
- Only used in `/diag/ping` endpoint (line 347)

#### **Option B: Search Tokenization Issue**
If using Azure Search (which you are):
- `standard.lucene` analyzer may not handle "salary" properly
- Need to check if salary documents are being retrieved

#### **Option C: Embedding/Vector Issue**
- "Salary" query embedding may not match document embeddings
- Need to test: `embeddings.embed_query("salary")` vs doc embeddings

### **Evidence:**
```bash
# Salary mentions in data:
jinji-san-jp-clean.json: 80 occurrences  ✅
jinji-san-en-clean.json: 64 occurrences  ✅
Jinji-san-en.json: Multiple             ✅

# But Azure CQA NOT used:
chat.py:213 -> get_answer_rag()          ✅ RAG only
azure_qna.py -> query_kb()               ❌ Not called in /ask
```

### **Impact:**
- Users asking "What is my salary?" get no/poor results
- Critical HR information not accessible
- Workaround: Users must use specific phrases that match

---

## 🔎 **Issue 3: Language Consistency**

### **Status:** ✅ **RESOLVED**

**Solution Implemented:** Translation-based RAG (see `rag_pipeline_v2.py`)

**How it works:**
```
Japanese Query → Translate to EN → Search (EN docs) → Generate (EN) → Translate to JA → Return
```

**Why this solves the problem:**
- ✅ Only need English documents (simpler)
- ✅ LLM translation better than Mic

rosoft Translator
- ✅ No language filtering complexity
- ✅ Works for any language (just translate in/out)

**Code location:** `rag_pipeline_v2.py:143-202` (translate methods added)

---

## 🎯 **FIX PLAN - Priority Order**

### **Phase 1: Critical Fixes** (Do First)

#### **Fix 1.1: Proper Misunderstood Tracking**
**Priority:** 🔴 CRITICAL
**Effort:** 30 minutes
**Files:** `chat.py`, `rag_pipeline_v2.py`

**Changes needed:**
1. Update `chat.py:318-374` to check confidence threshold
2. Add fallback string detection
3. Set `is_failed=True` when:
   - Answer is empty ✅ (already working)
   - Confidence < 0.5 ❌ (need to add)
   - Answer contains fallback phrases ❌ (need to add)

```python
# Proposed fix:
FALLBACK_PHRASES_EN = [
    "i apologize, but i couldn't find specific information",
    "i do not have information on this topic",
    "please contact the hr service desk",
]

FALLBACK_PHRASES_JA = [
    "申し訳ありませんが、この件に関する情報をドキュメントから確認できませんでした",
    "人事に関する別のキーワードでお試しください",
]

# In chat.py after line 290:
is_fallback_answer = (
    not formatted_answer  # Empty
    or conf < 0.5  # Low confidence
    or any(phrase in formatted_answer.lower() for phrase in FALLBACK_PHRASES_EN)
    or any(phrase in formatted_answer for phrase in FALLBACK_PHRASES_JA)
)

if is_fallback_answer:
    is_pipeline_fallback = True
    # ... rest of fallback handling
```

**Testing:**
```python
# Test cases:
1. Query: "asdfghjkl" → Should mark is_failed=True
2. Query: "Bonus date?" → If conf < 0.5, mark is_failed=True
3. Query: "Some obscure policy" → If returns "no information", mark is_failed=True
```

---

#### **Fix 1.2: Investigate Salary Search**
**Priority:** 🟠 HIGH
**Effort:** 1-2 hours
**Files:** Multiple (investigation + fix)

**Investigation Steps:**

**Step 1:** Check if salary docs are in index
```python
# Run debug_index.py
from rag_pipeline_v2 import get_pipeline

pipeline = get_pipeline()
results = pipeline.hybrid_search(query="salary", top_k=10, language="en")

print(f"Found {len(results)} results for 'salary'")
for r in results[:3]:
    print(f"  - {r.intent_id}: {r.answer[:100]}")
```

**Step 2:** Check specific salary document
```python
# Search in Azure portal or via API
from azure.search.documents import SearchClient

client = SearchClient(...)
results = client.search(
    search_text="salary",
    select=["intent_id", "answer", "questions"],
    top=10
)

for r in results:
    if "salary" in str(r).lower():
        print(f"Found: {r['intent_id']}")
```

**Step 3:** Test query translation
```python
# If using Japanese
pipeline = get_pipeline()
ja_query = "給与について教えてください"
en_query = pipeline.translate_to_english(ja_query, "ja")
print(f"Translated: '{ja_query}' → '{en_query}'")

# Should output: "Please tell me about salary" or similar
# Then test if English query finds documents
```

**Possible Fixes:**

**Option A:** Salary docs not indexed
```bash
# Re-run ingestion with salary check
cd backend/app/services/rag
python reingest_clean_data.py

# Then verify:
python debug_index.py  # Check "salary" appears
```

**Option B:** Search not finding salary
```python
# Adjust search parameters in rag_pipeline_v2.py:237-242
params_base: Dict[str, Any] = {
    "search_text": query,
    "vector_queries": [vector_query],
    "top": top_k * 3,  # ← Increase to get more results
    "query_type": "semantic",
    "search_mode": "any",  # ← Add this (OR instead of AND)
}
```

**Option C:** Query translation issue
```python
# In rag_pipeline_v2.py:159-160, improve translation prompt:
{"role": "system", "content": "Translate to English. Use common HR terms like 'salary', 'bonus', 'leave'. Return ONLY the translation."},
```

---

### **Phase 2: Enhancements** (Do After Phase 1)

#### **Enhancement 2.1: Better Fallback Messages**
**Priority:** 🟡 MEDIUM
**Effort:** 20 minutes

**Improvement:** Context-aware fallback messages

```python
# Instead of generic "no information found"
# Return: "I couldn't find information about '{query_topic}'.
#          You can ask about: salary, leave, bonus, benefits, etc."

def generate_smart_fallback(query: str, language: str) -> str:
    common_topics_en = ["salary", "leave", "bonus", "benefits", "insurance"]
    common_topics_ja = ["給与", "休暇", "賞与", "福利厚生", "保険"]

    if language == "ja":
        topics = ", ".join(common_topics_ja)
        return f"「{query}」に関する情報が見つかりませんでした。以下のトピックについてお尋ねいただけます：{topics}"
    else:
        topics = ", ".join(common_topics_en)
        return f"I couldn't find information about '{query}'. You can ask about: {topics}"
```

---

#### **Enhancement 2.2: Confidence Threshold Tuning**
**Priority:** 🟡 MEDIUM
**Effort:** 1 hour (testing)

**Current:** `RAG_LOW_CONFIDENCE_THRESHOLD = 0.03` (too low!)

**Recommended:**
```python
# .env
RAG_LOW_CONFIDENCE_THRESHOLD=0.50  # Mark as failed if < 0.5
RAG_WARNING_THRESHOLD=0.70         # Show warning if 0.5-0.7
```

**Implementation:**
```python
# In chat.py, add confidence bands:
if conf < 0.5:
    is_failed = True
    mode = "failed"
elif conf < 0.7:
    is_failed = False
    mode = "low_confidence"  # New mode
else:
    is_failed = False
    mode = "answer"
```

---

## 📊 **Testing Plan**

### **Test Suite for Fix 1.1 (Misunderstood Tracking)**

| Test Case | Query | Expected Behavior |
|-----------|-------|-------------------|
| T1 | "asdfghjkl" | is_failed=True, conf~0.0 |
| T2 | "冬季賞与について" (bonus) | is_failed=False (if found), conf>0.5 |
| T3 | "Some very obscure policy XYZ" | is_failed=True (if not found), conf<0.5 |
| T4 | Empty string "" | is_failed=True |

**Verification:**
```sql
-- Check is_failed in database
SELECT
    m.id,
    m.message_text,
    m.is_failed,
    m.confidence,
    m.answer_source
FROM messages m
WHERE m.role = 'bot'
AND m.created_utc > NOW() - INTERVAL 1 HOUR
ORDER BY m.created_utc DESC
LIMIT 20;

-- Should see is_failed=1 for low-confidence responses
```

---

### **Test Suite for Fix 1.2 (Salary Search)**

| Test Case | Query (EN) | Query (JA) | Expected |
|-----------|------------|------------|----------|
| S1 | "What is my salary?" | "給与はいくらですか?" | Find salary docs, conf>0.5 |
| S2 | "Salary structure" | "給与体系" | Find relevant docs |
| S3 | "Pay scale" | "給与レンジ" | Find related docs |

**Verification:**
```python
# Test script: test_salary_search.py
from rag_pipeline_v2 import get_answer_rag

queries = [
    ("What is my salary?", "en"),
    ("給与はいくらですか?", "ja"),
    ("Salary structure", "en"),
]

for query, lang in queries:
    result = get_answer_rag(query=query, language=lang, top_k=5)
    print(f"\nQuery: {query} ({lang})")
    print(f"Confidence: {result['confidenceScore']:.2f}")
    print(f"Answer: {result['answer'][:200]}...")

    # Should NOT be fallback message
    assert result['confidenceScore'] > 0.5, f"Low confidence for '{query}'"
```

---

## 🔧 **Implementation Order**

### **Step 1:** Fix Misunderstood Tracking (30 min)
```
1. Edit chat.py
2. Add fallback phrase detection
3. Update is_failed logic
4. Test with test cases T1-T4
5. Deploy & monitor
```

### **Step 2:** Investigate Salary Issue (1-2 hours)
```
1. Run debug_index.py → Check if salary docs exist
2. Test search with "salary" → See what's retrieved
3. Test translation → Verify JA→EN works
4. If issue found, apply appropriate fix (Option A/B/C)
5. Test with test cases S1-S3
```

### **Step 3:** Optional Enhancements (if time permits)
```
1. Smart fallback messages
2. Confidence threshold tuning
3. Better analytics tracking
```

---

## 📈 **Success Metrics**

### **After Fix 1.1:**
- ✅ `is_failed=True` rate should be 10-20% (currently underreported)
- ✅ Admin dashboard shows realistic failure rate
- ✅ Can identify problematic queries in insights

### **After Fix 1.2:**
- ✅ "Salary" queries return confidence > 0.5
- ✅ Japanese salary queries work (translation → search → translate back)
- ✅ No more "no information found" for salary topics

---

## 🚀 **Ready to Implement?**

**Recommended order:**
1. ✅ **Fix 1.1 first** - Critical for analytics (30 min)
2. ✅ **Fix 1.2 next** - High user impact (1-2 hrs)
3. ⚪ **Enhancements optional** - If time permits

**Total estimated time:** 2-3 hours for critical fixes

---

## ❓ **Questions Before Implementation**

1. **Issue 1 (Misunderstood Tracking):**
   - What confidence threshold should we use? (Recommended: 0.5)
   - Should we add a "low_confidence" mode or just mark as failed?

2. **Issue 2 (Salary Search):**
   - Do you want to keep RAG-only, or integrate Azure CQA as well?
   - Should we re-index or just fix search parameters?

3. **Deployment:**
   - Can we deploy immediately or need approval?
   - Should we test in dev environment first?

**Please review this plan and let me know if you want to proceed with implementation!**
