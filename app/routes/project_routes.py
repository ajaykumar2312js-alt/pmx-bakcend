from fastapi import APIRouter, Query
from typing import Optional, Dict, Any
from app.controllers import project_controller
from app.validation.schemas import ProjectBase

router = APIRouter()

@router.post("/projects")
async def create_project(payload: ProjectBase):
    return await project_controller.create_project(payload)

@router.get("/projects")
async def list_projects(status: Optional[str] = Query(None)):
    return await project_controller.list_projects(status)

@router.get("/projects/{project_id}")
async def get_project(project_id: str):
    return await project_controller.get_project(project_id)

@router.patch("/projects/{project_id}")
async def update_project(project_id: str, payload: Dict[str, Any]):
    return await project_controller.update_project(project_id, payload)

@router.delete("/projects/{project_id}")
async def delete_project(project_id: str):
    return await project_controller.delete_project(project_id)

@router.post("/projects/{project_id}/archive")
async def archive_project(project_id: str):
    return await project_controller.archive_project(project_id)
