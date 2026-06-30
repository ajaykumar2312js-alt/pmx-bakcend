from fastapi import APIRouter, Path, Body
from typing import Dict, Any
from app.validation.schemas import CreateBacklogItemPayload, UpdateBacklogItemPayload
from app.services import backlog_service
from app.utils.response import success_response

async def create_backlog_item(project_id: str, payload: CreateBacklogItemPayload):
    data = await backlog_service.create_backlog_item(project_id, payload.model_dump(exclude_unset=True))
    return success_response("Backlog item created successfully", data=data, status_code=201)

async def list_backlog_items(project_id: str):
    data = await backlog_service.get_backlog_items(project_id)
    return success_response("Backlog items retrieved successfully", data=data)

async def refine_backlog_item(item_id: str, payload: Dict[str, Any]):
    data = await backlog_service.refine_backlog_item(item_id, payload)
    return success_response("Backlog item refined successfully", data=data)

async def update_backlog_item(item_id: str, payload: UpdateBacklogItemPayload):
    data = await backlog_service.update_backlog_item(item_id, payload.model_dump(exclude_unset=True))
    return success_response("Backlog item updated successfully", data=data)

async def bulk_update_backlog_items(project_id: str, payload: Dict[str, Any]):
    data = await backlog_service.bulk_update_backlog_items(project_id, payload)
    return success_response("Backlog items updated successfully", data=data)

async def bulk_delete_backlog_items(project_id: str, payload: Dict[str, Any]):
    data = await backlog_service.bulk_delete_backlog_items(project_id, payload)
    return success_response("Backlog items deleted successfully", data=data)

async def reorder_backlog_item(project_id: str, payload: Dict[str, Any]):
    await backlog_service.reorder_backlog_item(project_id, payload)
    return success_response("Backlog item reordered successfully")

async def delete_backlog_item(item_id: str):
    await backlog_service.delete_backlog_item(item_id)
    return success_response("Backlog item deleted successfully")
