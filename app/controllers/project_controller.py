from fastapi import APIRouter
from typing import Optional, Dict, Any
from app.validation.schemas import ProjectBase
from app.services import project_service
from app.utils.response import success_response, error_response

async def create_project(payload: ProjectBase):
    try:
        data = await project_service.create_project(payload.model_dump(exclude_unset=True))
        return success_response("Project created successfully", data=data, status_code=201)
    except ValueError as e:
        return error_response(str(e), [{"code": "DUPLICATE_KEY", "message": str(e)}], status_code=409)

async def list_projects(status: Optional[str] = None):
    data = await project_service.get_projects(status)
    return success_response("Projects retrieved successfully", data=data)

async def get_project(project_id: str):
    try:
        data = await project_service.get_project_by_id(project_id)
        return success_response("Project retrieved successfully", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "NOT_FOUND", "message": str(e)}], status_code=404)

async def update_project(project_id: str, payload: Dict[str, Any]):
    data = await project_service.update_project(project_id, payload)
    return success_response("Project updated successfully", data=data)

async def delete_project(project_id: str):
    await project_service.delete_project(project_id)
    return success_response("Project deleted successfully")

async def archive_project(project_id: str):
    await project_service.archive_project(project_id)
    return success_response("Project archived successfully")
