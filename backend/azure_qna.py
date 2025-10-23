# # azure_qna.py
# import os, requests
# from typing import Dict, Any

# class QnAError(RuntimeError): pass

# def query_kb(question: str, project_name: str, top: int = 3, timeout: float = 15.0) -> Dict[str, Any]:
#     try:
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
from typing import Dict, Any

class QnAError(RuntimeError): pass

CACHE_FILE = "qna_cache.json"

def query_kb(question: str, project_name: str, top: int = 3, timeout: float = 5.0) -> Dict[str, Any]:
    try:
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key = os.getenv("AZURE_QNA_KEY", "")
        deployment = os.getenv("AZURE_QNA_DEPLOYMENT", "dev")

        if not endpoint or not key:
            return {"error": "Missing Azure QnA credentials"}
        if not project_name:
            return {"error": "Missing project_name"}

        # Load cache from file
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                cache = json.load(f)
        except:
            cache = {}

        # Check cache
        cache_key = f"{project_name}:{question.lower().strip()}"
        if cache_key in cache:
            return {**cache[cache_key], "from_cache": True}

        url = f"{endpoint}/language/:query-knowledgebases?projectName={project_name}&deploymentName={deployment}&api-version=2021-10-01"
        headers = {"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/json"}

        # Progressive cut: try removing words from beginning
        words = question.strip().split()
        original_lower = question.lower().strip()
        
        for i in range(len(words)):
            query_text = ' '.join(words[i:])
            if len(query_text) < 5:
                continue
                
            try:
                payload = {"question": query_text, "top": int(top)}
                resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
                
                if resp.status_code == 200:
                    result = resp.json()
                    
                    if result.get("answers"):
                        # Check each answer for match
                        for answer in result["answers"]:
                            answer_questions = answer.get("questions", [])
                            
                            for q in answer_questions:
                                if q.lower().strip() == original_lower:
                                    # MATCH! Set confidence to 1.0 and return only this answer
                                    answer["confidenceScore"] = 1.0
                                    matched_result = {
                                        "answers": [answer],  # Only the matched answer
                                        "from_cache": False,
                                        "query_used": query_text
                                    }
                                    # Save to file cache forever
                                    cache[cache_key] = matched_result
                                    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
                                        json.dump(cache, f, ensure_ascii=False)
                                    return matched_result
                        
                        # No match - return all answers with warning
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