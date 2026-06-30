from fastapi import APIRouter
from app.controllers import sprint_controller
from app.validation.schemas import SprintPayload, CompleteSprintPayload

router = APIRouter()

@router.post("/projects/{project_id}/sprints")
async def create_sprint(project_id: str, payload: SprintPayload):
    return await sprint_controller.create_sprint(project_id, payload)

@router.get("/projects/{project_id}/sprints")
async def list_sprints(project_id: str):
    return await sprint_controller.list_sprints(project_id)

@router.patch("/sprints/{sprint_id}")
async def update_sprint(sprint_id: str, payload: SprintPayload):
    return await sprint_controller.update_sprint(sprint_id, payload)

@router.post("/sprints/{sprint_id}/start")
async def start_sprint(sprint_id: str):
    return await sprint_controller.start_sprint(sprint_id)

@router.get("/sprints/{sprint_id}/issues")
async def get_sprint_issues(sprint_id: str):
    return await sprint_controller.get_sprint_issues(sprint_id)

@router.post("/sprints/{sprint_id}/complete")
async def complete_sprint(sprint_id: str, payload: CompleteSprintPayload):
    return await sprint_controller.complete_sprint(sprint_id, payload)

@router.delete("/sprints/{sprint_id}")
async def delete_sprint(sprint_id: str):
    return await sprint_controller.delete_sprint(sprint_id)
