from fastapi import APIRouter, Path, Body
from typing import List, Optional
from app.validation.schemas import SprintPayload, SprintResponse, CompleteSprintPayload
from app.services import sprint_service
from app.utils.response import success_response, error_response

async def create_sprint(project_id: str, payload: SprintPayload):
    data = await sprint_service.create_sprint(project_id, payload.model_dump(exclude_unset=True))
    return success_response("Sprint created successfully", data=data, status_code=201)

async def list_sprints(project_id: str):
    data = await sprint_service.get_sprints(project_id)
    return success_response("Sprints retrieved successfully", data=data)

async def update_sprint(sprint_id: str, payload: SprintPayload):
    data = await sprint_service.update_sprint(sprint_id, payload.model_dump(exclude_unset=True))
    return success_response("Sprint updated successfully", data=data)

async def start_sprint(sprint_id: str):
    try:
        data = await sprint_service.start_sprint(sprint_id)
        return success_response("Sprint started successfully", data=data)
    except ValueError as e:
        return error_response(str(e), status_code=409)

async def get_sprint_issues(sprint_id: str):
    try:
        data = await sprint_service.get_sprint_issues(sprint_id)
        return success_response("Sprint issues retrieved", data=data)
    except ValueError as e:
        return error_response(str(e), status_code=404)

async def complete_sprint(sprint_id: str, payload: CompleteSprintPayload):
    try:
        data = await sprint_service.complete_sprint(
            sprint_id,
            payload.action,
            payload.nextSprintId,
        )
        return success_response("Sprint completed successfully", data=data)
    except ValueError as e:
        return error_response(str(e), status_code=422)

async def delete_sprint(sprint_id: str):
    await sprint_service.delete_sprint(sprint_id)
    return success_response("Sprint deleted successfully")
