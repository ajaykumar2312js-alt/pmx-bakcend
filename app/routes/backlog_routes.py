from fastapi import APIRouter, Body
from typing import Dict, Any
from app.controllers import backlog_controller
from app.validation.schemas import CreateBacklogItemPayload, UpdateBacklogItemPayload

router = APIRouter()

@router.post("/projects/{project_id}/backlog-items")
async def create_backlog_item(project_id: str, payload: CreateBacklogItemPayload):
    return await backlog_controller.create_backlog_item(project_id, payload)

@router.get("/projects/{project_id}/backlog-items")
async def list_backlog_items(project_id: str):
    return await backlog_controller.list_backlog_items(project_id)

@router.post("/backlog-items/{item_id}/refine")
async def refine_backlog_item(item_id: str, payload: Dict[str, Any]):
    return await backlog_controller.refine_backlog_item(item_id, payload)

@router.patch("/backlog-items/{item_id}")
async def update_backlog_item(item_id: str, payload: UpdateBacklogItemPayload):
    return await backlog_controller.update_backlog_item(item_id, payload)

@router.patch("/projects/{project_id}/backlog-items/bulk")
async def bulk_update_backlog_items(project_id: str, payload: Dict[str, Any] = Body(...)):
    return await backlog_controller.bulk_update_backlog_items(project_id, payload)

@router.delete("/projects/{project_id}/backlog-items/bulk")
async def bulk_delete_backlog_items(project_id: str, payload: Dict[str, Any] = Body(...)):
    return await backlog_controller.bulk_delete_backlog_items(project_id, payload)

@router.patch("/projects/{project_id}/backlog-items/reorder")
async def reorder_backlog_item(project_id: str, payload: Dict[str, Any]):
    return await backlog_controller.reorder_backlog_item(project_id, payload)

@router.delete("/backlog-items/{item_id}")
async def delete_backlog_item(item_id: str):
    return await backlog_controller.delete_backlog_item(item_id)
