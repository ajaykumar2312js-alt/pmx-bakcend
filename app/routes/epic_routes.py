from fastapi import APIRouter, Query
from typing import Optional
from app.validation.schemas import EpicPayload
from app.services import epic_service
from app.utils.response import success_response, error_response

router = APIRouter()


@router.post("/projects/{project_id}/epics")
async def create_epic(project_id: str, payload: EpicPayload):
    data = await epic_service.create_epic(project_id, payload.model_dump(exclude_unset=True))
    return success_response("Epic created", data=data, status_code=201)


@router.get("/projects/{project_id}/epics")
async def list_epics(project_id: str, status: Optional[str] = Query(None)):
    data = await epic_service.get_epics(project_id, status)
    return success_response("Epics retrieved", data=data)


@router.get("/epics/{epic_id}")
async def get_epic(epic_id: str):
    try:
        data = await epic_service.get_epic_by_id(epic_id)
        return success_response("Epic retrieved", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "NOT_FOUND", "message": str(e)}], status_code=404)


@router.patch("/epics/{epic_id}")
async def update_epic(epic_id: str, payload: EpicPayload):
    data = await epic_service.update_epic(epic_id, payload.model_dump(exclude_unset=True))
    return success_response("Epic updated", data=data)


@router.get("/epics/{epic_id}/children")
async def get_epic_children(epic_id: str):
    data = await epic_service.get_epic_children(epic_id)
    return success_response("Epic children retrieved", data=data)


@router.delete("/epics/{epic_id}")
async def delete_epic(epic_id: str):
    await epic_service.delete_epic(epic_id)
    return success_response("Epic deleted successfully")
