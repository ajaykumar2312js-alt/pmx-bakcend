from fastapi import APIRouter, Query
from typing import Optional
from app.validation.schemas import CreateUserPayload, UpdateRolesPayload
from app.services import user_service
from app.utils.response import success_response, error_response

router = APIRouter()


@router.get("/users")
async def list_users(
    search: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
    data = await user_service.list_users(search, role, status)
    return success_response("Users retrieved", data=data)


@router.post("/users")
async def create_user(payload: CreateUserPayload):
    try:
        data = await user_service.create_user(payload.model_dump(exclude_unset=True))
        return success_response("User created", data=data, status_code=201)
    except ValueError as e:
        return error_response(str(e), [{"code": "DUPLICATE_EMAIL", "message": str(e)}], status_code=409)


@router.get("/users/{user_id}")
async def get_user(user_id: str):
    try:
        data = await user_service.get_user_by_id(user_id)
        return success_response("User retrieved", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "NOT_FOUND", "message": str(e)}], status_code=404)


@router.patch("/users/{user_id}/roles")
async def update_user_roles(user_id: str, payload: UpdateRolesPayload):
    data = await user_service.update_user_roles(user_id, payload.roles)
    return success_response("User roles updated", data=data)


@router.post("/users/{user_id}/deactivate")
async def deactivate_user(user_id: str):
    data = await user_service.deactivate_user(user_id)
    return success_response("User deactivated", data=data)
