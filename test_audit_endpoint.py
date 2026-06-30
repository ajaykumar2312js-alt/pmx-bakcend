from fastapi.testclient import TestClient
from app.main import app
import json

client = TestClient(app)

print("Testing GET /api/v1/audit-logs")
try:
    response = client.get('/api/v1/audit-logs')
    print(f"Status Code: {response.status_code}")
    print(f"Response Body: {response.text}")
except Exception as e:
    print(f"Exception: {type(e).__name__}: {e}")

