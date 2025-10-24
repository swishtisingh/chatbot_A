# # azure_qna.py
# import os, requests
# from typing import Dict, Any

class QnAError(RuntimeError): pass

# def query_kb(question: str, project_name: str, top: int = 3, timeout: float = 15.0) -> Dict[str, Any]:
#     try:
#         print("This is called .......")
#         endpoint   = (os.getenv("AZURE_QNA_ENDPOINT","").rstrip("/"))
#         key        = os.getenv("AZURE_QNA_KEY","")
#         deployment = os.getenv("AZURE_QNA_DEPLOYMENT","dev")

#         if not endpoint or not key:
#             return {"error": "Missing Azure QnA credentials"}
#         if not project_name:
#             return {"error": "Missing project_name"}

#         url = f"{endpoint}/language/:query-knowledgebases?projectName={project_name}&deploymentName={deployment}&api-version=2021-10-01"
#         headers = {"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/json"}
#         payload = {"question": question, "top": int(top)}
#         resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
#         if resp.status_code == 200:
#             print("****************")
#             print(resp.json())
#             print("****************")
#             return resp.json()
#         else:
#             return {"error": f"Azure QnA returned status {resp.status_code}", "details": resp.text}
#     except requests.Timeout:
#         return {"error": f"Request timed out after {timeout} seconds"}
#     except Exception as e:
#         return {"error": f"Azure QnA query failed: {str(e)}"}

# azure_qna.py
# azure_qna.py
import os, requests, json
from typing import Dict, Any, Optional, List

# class QnAError(RuntimeError): pass

# CACHE_FILE = "qna_cache.json"

# def query_kb(
#     question: str,
#     project_name: str,
#     top: int = 3,
#     timeout: float = 15.0,
#     topic: Optional[str] = None,                 # NEW: single-tag shortcut (e.g., "hours")
#     metadata: Optional[List[dict]] = None        # NEW: full metadata list [{"key":"k","value":"v"}, ...]
# ) -> Dict[str, Any]:
#     """
#     Calls Azure CQA. If `topic` or `metadata` is provided, attaches a metadata filter.
#     Keeps your 'progressive cut' behaviour and file cache.
#     """
#     try:
#         endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
#         key      = os.getenv("AZURE_QNA_KEY", "")
#         deployment = os.getenv("AZURE_QNA_DEPLOYMENT", "dev")

#         if not endpoint or not key:
#             return {"error": "Missing Azure QnA credentials"}
#         if not project_name:
#             return {"error": "Missing project_name"}

#         # ---- load cache file (as you had) ----
#         try:
#             with open(CACHE_FILE, 'r', encoding='utf-8') as f:
#                 cache = json.load(f)
#         except Exception:
#             cache = {}

#         # ---- build a stable "filters" block (if any) ----
#         meta_items: List[dict] = list(metadata or [])
#         if topic:
#             meta_items.append({"key": "topic", "value": str(topic)})

#         filters_block: Optional[Dict[str, Any]] = None
#         if meta_items:
#             filters_block = {
#                 "metadataFilter": {
#                     "logicalOperation": "AND",
#                     "metadata": meta_items
#                 }
#             }

#         # ---- cache key should include filters so we don't mix results ----
#         cache_key_parts = [project_name, question.lower().strip()]
#         if topic:
#             cache_key_parts.append(f"topic={topic}")
#         if meta_items and not topic:
#             # include opaque metadata fingerprint if caller passed custom metadata
#             try:
#                 cache_key_parts.append("meta=" + json.dumps(meta_items, sort_keys=True))
#             except Exception:
#                 cache_key_parts.append("meta=len"+str(len(meta_items)))
#         cache_key = "|".join(cache_key_parts)

#         if cache_key in cache:
#             return {**cache[cache_key], "from_cache": True}

#         # ---- request setup ----
#         url = (f"{endpoint}/language/:query-knowledgebases"
#                f"?projectName={project_name}&deploymentName={deployment}&api-version=2021-10-01")
#         headers = {
#             "Ocp-Apim-Subscription-Key": key,
#             "Content-Type": "application/json",
#             "Accept-Encoding": "gzip"  # helps when answers are big HTML64
#         }

#         # ---- Progressive cut (your existing strategy) ----
#         words = question.strip().split()
#         original_lower = question.lower().strip()

#         for i in range(len(words)):
#             query_text = ' '.join(words[i:])
#             if len(query_text) < 5:
#                 continue

#             try:
#                 payload: Dict[str, Any] = {"question": query_text, "top": int(top)}
#                 if filters_block:
#                     payload["filters"] = filters_block  # <-- carry the same filters on each attempt

#                 resp = requests.post(url, headers=headers, json=payload, timeout=timeout)

#                 if resp.status_code == 200:
#                     result = resp.json()

#                     if result.get("answers"):
#                         # exact-question match check (your logic)
#                         for answer in result["answers"]:
#                             answer_questions = answer.get("questions", []) or []
#                             for q in answer_questions:
#                                 if q.lower().strip() == original_lower:
#                                     # MATCH! promote to 1.0
#                                     answer["confidenceScore"] = 1.0
#                                     matched_result = {
#                                         "answers": [answer],
#                                         "from_cache": False,
#                                         "query_used": query_text
#                                     }
#                                     # save with the filter-aware key
#                                     cache[cache_key] = matched_result
#                                     try:
#                                         with open(CACHE_FILE, 'w', encoding='utf-8') as f:
#                                             json.dump(cache, f, ensure_ascii=False)
#                                     except Exception:
#                                         pass
#                                     return matched_result

#                         # no exact match — return all answers (as you did)
#                         return {
#                             "answers": result["answers"],
#                             "from_cache": False,
#                             "query_used": query_text,
#                             "warning": "Not exact match"
#                         }

#                 elif resp.status_code == 408:
#                     # try next progressive cut
#                     continue
#                 else:
#                     return {"error": f"Status {resp.status_code}: {resp.text}"}

#             except requests.Timeout:
#                 # try next progressive cut
#                 continue
#             except Exception as e:
#                 # swallow and try next cut (keeps current behaviour)
#                 continue

#         return {"error": "All attempts failed"}

#     except Exception as e:
#         return {"error": f"Azure QnA query failed: {str(e)}"}

CACHE_FILE = "qna_cache.json"
def query_kb(
    question: str,
    project_name: str,
    top: int = 3,
    timeout: float = 15.0,
    topic: Optional[str] = None,
    metadata: Optional[List[dict]] = None
) -> Dict[str, Any]:
    """
    Calls Azure CQA. If `topic` or `metadata` is provided, attaches a metadata filter.
    Keeps your 'progressive cut' behaviour and file cache.
    Enhanced with flexible question matching.
    """
    try:
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key      = os.getenv("AZURE_QNA_KEY", "")
        deployment = os.getenv("AZURE_QNA_DEPLOYMENT", "dev")
 
        if not endpoint or not key:
            return {"error": "Missing Azure QnA credentials"}
        if not project_name:
            return {"error": "Missing project_name"}
 
        # ---- load cache file ----
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                cache = json.load(f)
        except Exception:
            cache = {}
 
        # ---- build filters ----
        meta_items: List[dict] = list(metadata or [])
        if topic:
            meta_items.append({"key": "topic", "value": str(topic)})
 
        filters_block: Optional[Dict[str, Any]] = None
        if meta_items:
            filters_block = {
                "metadataFilter": {
                    "logicalOperation": "AND",
                    "metadata": meta_items
                }
            }
 
        # ---- cache key ----
        cache_key_parts = [project_name, question.lower().strip()]
        if topic:
            cache_key_parts.append(f"topic={topic}")
        if meta_items and not topic:
            try:
                cache_key_parts.append("meta=" + json.dumps(meta_items, sort_keys=True))
            except Exception:
                cache_key_parts.append("meta=len"+str(len(meta_items)))
        cache_key = "|".join(cache_key_parts)
 
        if cache_key in cache:
            return {**cache[cache_key], "from_cache": True}
 
        # ---- request setup ----
        url = (f"{endpoint}/language/:query-knowledgebases"
               f"?projectName={project_name}&deploymentName={deployment}&api-version=2021-10-01")
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
            "Accept-Encoding": "gzip"
        }
 
        # ---- Progressive cut ----
        words = question.strip().split()
        original_lower = question.lower().strip()
 
        for i in range(len(words)):
            query_text = ' '.join(words[i:])
            if len(query_text) < 5:
                continue
 
            try:
                payload: Dict[str, Any] = {"question": query_text, "top": int(top)}
                if filters_block:
                    payload["filters"] = filters_block
 
                resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
 
                if resp.status_code == 200:
                    result = resp.json()
 
                    if result.get("answers"):
                        # ===== IMPROVED MATCHING LOGIC =====
                        for answer in result["answers"]:
                            answer_questions = answer.get("questions", []) or []
                            match_found = False
                            
                            for q in answer_questions:
                                q_lower = q.lower().strip()
                                
                                # 1. Exact match
                                if q_lower == original_lower:
                                    match_found = True
                                    break
                                
                                # 2. Original question is contained in stored question
                                if original_lower in q_lower:
                                    match_found = True
                                    break
                                
                                # 3. Stored question is contained in original question
                                if q_lower in original_lower:
                                    match_found = True
                                    break
                                
                                # 4. Fuzzy match: same keywords (optional, more aggressive)
                                original_words = set(original_lower.split())
                                q_words = set(q_lower.split())
                                # If 80% or more words overlap
                                if len(original_words) > 0 and len(q_words) > 0:
                                    overlap = len(original_words & q_words)
                                    similarity = overlap / min(len(original_words), len(q_words))
                                    if similarity >= 0.8:
                                        match_found = True
                                        break
                            
                            if match_found:
                                # MATCH! Set confidence to 100%
                                answer["confidenceScore"] = 1.0
                                matched_result = {
                                    "answers": [answer],
                                    "from_cache": False,
                                    "query_used": query_text,
                                    "match_type": "enhanced"
                                }
                                # save to cache
                                cache[cache_key] = matched_result
                                try:
                                    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
                                        json.dump(cache, f, ensure_ascii=False)
                                except Exception:
                                    pass
                                return matched_result
 
                        # No match — return all answers
                        return {
                            "answers": result["answers"],
                            "from_cache": False,
                            "query_used": query_text,
                            "warning": "Not exact match"
                        }
 
                elif resp.status_code == 408:
                    continue
                else:
                    return {"error": f"Status {resp.status_code}: {resp.text}"}
 
            except requests.Timeout:
                continue
            except Exception as e:
                continue
 
        return {"error": "All attempts failed"}
 
    except Exception as e:
        return {"error": f"Azure QnA query failed: {str(e)}"}