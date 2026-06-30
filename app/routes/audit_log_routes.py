from fastapi import APIRouter, Query, Depends
from typing import Optional
from app.controllers import audit_log_controller

router = APIRouter()

@router.get("/audit-logs")
async def get_audit_logs(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    entityType: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    userId: Optional[str] = Query(None)
):
    return await audit_log_controller.get_audit_logs(skip, limit, entityType, action, userId)
