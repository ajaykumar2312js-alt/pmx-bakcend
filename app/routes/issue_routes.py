from fastapi import APIRouter, Query, Body, Request
from typing import Optional, Dict, Any
from app.validation.schemas import (
    StoryPayload, TaskPayload, BugPayload, UpdateBugPayload, SubtaskPayload
)
from app.services import issue_service
from app.utils.response import success_response, error_response

router = APIRouter()


def _extract_user_id(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth[len("Bearer "):].strip()
    try:
        from app.services.auth_service import decode_token
        return decode_token(token).get("sub")
    except Exception:
        return None


# ─── SPRINT CANDIDATES ────────────────────────────────────────────────────────

@router.get("/projects/{project_id}/sprint-candidates")
async def list_sprint_candidates(project_id: str):
    data = await issue_service.get_sprint_candidates(project_id)
    return success_response("Sprint candidates retrieved", data=data)


@router.patch("/issues/{issue_id}/sprint")
async def assign_sprint(issue_id: str, payload: Dict[str, Any] = Body(...)):
    kwargs = {}
    if "sprintId" in payload:
        kwargs["sprint_id"] = payload["sprintId"]
    if "assigneeId" in payload:
        kwargs["assignee_id"] = payload["assigneeId"]
    data = await issue_service.assign_issue_to_sprint(issue_id, **kwargs)
    return success_response("Issue sprint updated", data=data)


# ─── STORIES ──────────────────────────────────────────────────────────────────

@router.post("/projects/{project_id}/stories")
async def create_story(project_id: str, payload: StoryPayload):
    data = await issue_service.create_issue(project_id, "STORY", payload.model_dump(exclude_unset=True))
    return success_response("Story created", data=data, status_code=201)


@router.get("/projects/{project_id}/stories")
async def list_stories(
    project_id: str,
    epicId: Optional[str] = Query(None),
    sprintId: Optional[str] = Query(None),
    assigneeId: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
    filters = {}
    if epicId: filters["epicId"] = epicId
    if sprintId: filters["sprintId"] = sprintId
    if assigneeId: filters["assigneeId"] = assigneeId
    if status: filters["status"] = status
    data = await issue_service.get_issues(project_id, "STORY", filters)
    return success_response("Stories retrieved", data=data)


@router.get("/stories/{story_id}")
async def get_story(story_id: str):
    try:
        data = await issue_service.get_issue_by_id(story_id)
        return success_response("Story retrieved", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "NOT_FOUND", "message": str(e)}], status_code=404)


@router.patch("/stories/{story_id}")
async def update_story(story_id: str, payload: StoryPayload, request: Request):
    try:
        data = await issue_service.update_issue(
            story_id, payload.model_dump(exclude_unset=True), actor_id=_extract_user_id(request)
        )
        return success_response("Story updated", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "INVALID_STATUS", "message": str(e)}], status_code=422)


@router.post("/stories/{story_id}/status")
async def change_story_status(story_id: str, payload: Dict[str, Any] = Body(...)):
    try:
        data = await issue_service.update_issue(story_id, {"status": payload.get("status")})
        return success_response("Story status updated", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "INVALID_STATUS", "message": str(e)}], status_code=422)


@router.delete("/stories/{story_id}")
async def delete_story(story_id: str):
    await issue_service.delete_issue(story_id)
    return success_response("Story deleted")


# ─── TASKS ────────────────────────────────────────────────────────────────────

@router.post("/projects/{project_id}/tasks")
async def create_task(project_id: str, payload: TaskPayload):
    data = await issue_service.create_issue(project_id, "TASK", payload.model_dump(exclude_unset=True))
    return success_response("Task created", data=data, status_code=201)


@router.get("/projects/{project_id}/tasks")
async def list_tasks(
    project_id: str,
    epicId: Optional[str] = Query(None),
    sprintId: Optional[str] = Query(None),
    assigneeId: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
    filters = {}
    if epicId: filters["epicId"] = epicId
    if sprintId: filters["sprintId"] = sprintId
    if assigneeId: filters["assigneeId"] = assigneeId
    if status: filters["status"] = status
    data = await issue_service.get_issues(project_id, "TASK", filters)
    return success_response("Tasks retrieved", data=data)


@router.get("/tasks/{task_id}")
async def get_task(task_id: str):
    try:
        data = await issue_service.get_issue_by_id(task_id)
        return success_response("Task retrieved", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "NOT_FOUND", "message": str(e)}], status_code=404)


@router.patch("/tasks/{task_id}")
async def update_task(task_id: str, payload: TaskPayload, request: Request):
    try:
        data = await issue_service.update_issue(
            task_id, payload.model_dump(exclude_unset=True), actor_id=_extract_user_id(request)
        )
        return success_response("Task updated", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "INVALID_STATUS", "message": str(e)}], status_code=422)


@router.post("/tasks/{task_id}/status")
async def change_task_status(task_id: str, payload: Dict[str, Any] = Body(...)):
    try:
        data = await issue_service.update_issue(task_id, {"status": payload.get("status")})
        return success_response("Task status updated", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "INVALID_STATUS", "message": str(e)}], status_code=422)


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: str):
    await issue_service.delete_issue(task_id)
    return success_response("Task deleted")


# ─── BUGS ─────────────────────────────────────────────────────────────────────

@router.post("/projects/{project_id}/bugs")
async def create_bug(project_id: str, payload: BugPayload, request: Request):
    bug_data = payload.model_dump(exclude_unset=True)
    reporter_id = _extract_user_id(request)
    if reporter_id:
        bug_data["reporterId"] = reporter_id
    data = await issue_service.create_issue(project_id, "BUG", bug_data)
    return success_response("Bug created", data=data, status_code=201)


@router.get("/projects/{project_id}/bugs")
async def list_bugs(
    project_id: str,
    severity: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    assigneeId: Optional[str] = Query(None),
    sprintId: Optional[str] = Query(None),
    epicId: Optional[str] = Query(None),
):
    filters = {}
    if severity: filters["severity"] = severity
    if status: filters["status"] = status
    if assigneeId: filters["assigneeId"] = assigneeId
    if sprintId: filters["sprintId"] = sprintId
    if epicId: filters["epicId"] = epicId
    data = await issue_service.get_issues(project_id, "BUG", filters)
    return success_response("Bugs retrieved", data=data)


@router.get("/bugs/{bug_id}")
async def get_bug(bug_id: str):
    try:
        data = await issue_service.get_issue_by_id(bug_id)
        return success_response("Bug retrieved", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "NOT_FOUND", "message": str(e)}], status_code=404)


@router.patch("/bugs/{bug_id}")
async def update_bug(bug_id: str, payload: UpdateBugPayload, request: Request):
    try:
        data = await issue_service.update_issue(
            bug_id, payload.model_dump(exclude_unset=True), actor_id=_extract_user_id(request)
        )
        return success_response("Bug updated", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "INVALID_STATUS", "message": str(e)}], status_code=422)


@router.post("/bugs/{bug_id}/transition")
async def transition_bug(bug_id: str, payload: Dict[str, Any] = Body(...)):
    try:
        data = await issue_service.transition_bug(bug_id, payload.get("action"), payload.get("reason"))
        return success_response("Bug transitioned", data=data)
    except ValueError as e:
        return error_response(str(e), [{"code": "INVALID_TRANSITION", "message": str(e)}], status_code=422)


@router.delete("/bugs/{bug_id}")
async def delete_bug(bug_id: str):
    await issue_service.delete_issue(bug_id)
    return success_response("Bug deleted")


# ─── SUBTASKS ─────────────────────────────────────────────────────────────────

@router.post("/subtasks")
async def create_subtask(payload: SubtaskPayload):
    data = await issue_service.create_issue(None, "SUBTASK", payload.model_dump(exclude_unset=True))
    return success_response("Subtask created", data=data, status_code=201)


@router.get("/{parent_type}/{parent_id}/subtasks")
async def list_subtasks(parent_type: str, parent_id: str):
    data = await issue_service.get_subtasks_by_parent(parent_id)
    return success_response("Subtasks retrieved", data=data)


@router.patch("/subtasks/{subtask_id}")
async def update_subtask(subtask_id: str, payload: Dict[str, Any] = Body(...)):
    data = await issue_service.update_issue(subtask_id, payload)
    return success_response("Subtask updated", data=data)


@router.delete("/subtasks/{subtask_id}")
async def delete_subtask(subtask_id: str):
    await issue_service.delete_issue(subtask_id)
    return success_response("Subtask deleted")

# ─── BULK OPERATIONS ─────────────────────────────────────────────────────────

@router.patch("/projects/{project_id}/issues/bulk")
async def bulk_update_issues(project_id: str, payload: Dict[str, Any] = Body(...)):
    data = await issue_service.bulk_update_issues(project_id, payload)
    return success_response("Issues updated successfully", data=data)

@router.delete("/projects/{project_id}/issues/bulk")
async def bulk_delete_issues(project_id: str, payload: Dict[str, Any] = Body(...)):
    data = await issue_service.bulk_delete_issues(project_id, payload)
    return success_response("Issues deleted successfully", data=data)
