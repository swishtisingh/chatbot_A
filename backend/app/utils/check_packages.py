'''
import importlib.util

packages = ["openai", "azure.search.documents", "langchain", "langdetect"]

for pkg in packages:
    if importlib.util.find_spec(pkg) is not None:
        print(f"✅ Package '{pkg}' is installed")
    else:
        print(f"❌ Package '{pkg}' is NOT installed")
'''