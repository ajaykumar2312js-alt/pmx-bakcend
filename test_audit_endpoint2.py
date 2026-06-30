from fastapi.testclient import TestClient
from app.main import app
from unittest.mock import patch, AsyncMock
import json

# Mock the database to return an empty list
mock_db = AsyncMock()
mock_db.audit_logs.aggregate = lambda pipeline: AsyncMock(to_list=AsyncMock(return_value=[]))
mock_db.audit_logs.count_documents = AsyncMock(return_value=0)

# Patch get_database
with patch('app.services.audit_log_service.get_database', return_value=mock_db):
    client = TestClient(app)
    
    print("Testing GET /api/v1/audit-logs")
    try:
        response = client.get('/api/v1/audit-logs')
        print(f"Status Code: {response.status_code}")
        print(f"Response Body: {response.text}")
    except Exception as e:
        import traceback
        print(f"Exception: {type(e).__name__}: {e}")
        traceback.print_exc()

