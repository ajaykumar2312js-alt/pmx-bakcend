from fastapi import APIRouter
from typing import Optional
from app.services import audit_log_service
from app.utils.response import success_response

async def get_audit_logs(skip: int = 0, limit: int = 50, entityType: Optional[str] = None, action: Optional[str] = None, userId: Optional[str] = None):
    filters = {}
    if entityType:
        filters["entityType"] = entityType
    if action:
        filters["action"] = action
    if userId:
        filters["userId"] = userId
        
    data = await audit_log_service.get_audit_logs(skip, limit, filters)
    return success_response("Audit logs retrieved successfully", data=data)
