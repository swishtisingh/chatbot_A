import importlib, json
from fastapi.testclient import TestClient

main = importlib.import_module('main')
client = TestClient(main.app)
id = '22b4896d9894'
resp = client.get('/admin/get_all_messages', params={'chat_id': id, 'page':1, 'page_size':50}, headers={'X-Admin-Email':'admin1@example.com'})
print(resp.status_code)
print(json.dumps(resp.json(), indent=2)[:500])
