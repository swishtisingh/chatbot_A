import socket

endpoint = "https://amq-dev-jpeast-genai-hrchatbot-openai.openai.azure.com/"

try:
    ip = socket.gethostbyname(endpoint)
    print("✅ DNS resolved:", ip)
except Exception as e:
    print("❌ DNS resolution failed:", e)
