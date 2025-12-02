"""
Quick Python smoke test (no external deps besides 'requests')
"""

import sys, json, requests


BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8010"


def p(title, data):
    print("\n---", title, "---")
    try:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    except Exception:
        print(data)


def get(path):
    r = requests.get(BASE + path, timeout=15)
    r.raise_for_status()
    return r.json()


def post(path, payload):
    r = requests.post(BASE + path, json=payload, timeout=20)
    r.raise_for_status()
    return r.json()


p("health", get("/health"))
p("config", get("/config"))
p("suggest/reload", post("/suggest/reload", {}))
p("suggest EN", get("/suggest?q=How%20do%20I&lang=en&k=5"))
p("suggest JP", get("/suggest?q=通勤&lang=jp&k=5"))
p("diag EN", get("/diag/ping?q=How%20do%20I%20apply%20for%20leave%3F&lang=en&top=1"))
p("diag JP", get("/diag/ping?q=通勤費%20申請&lang=jp&top=1"))
p("ask EN", post("/ask", {"question":"How do I apply for leave?","lang":"en","top":3}))
p("ask JP", post("/ask", {"question":"通勤費 申請 方法","lang":"jp","top":3}))

print("\nOK. If JP suggests populated and JP diag returns ok:true (or a QnA answer/fallback), JP path is connected.")
