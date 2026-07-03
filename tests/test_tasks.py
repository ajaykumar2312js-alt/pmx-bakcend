"""
Task module — CRUD + status change + subtask cascade tests (12 tests).

Routes (all under /api/v1):
  POST   /projects/{project_id}/tasks
  GET    /projects/{project_id}/tasks
  GET    /tasks/{task_id}
  PATCH  /tasks/{task_id}
  POST   /tasks/{task_id}/status
  DELETE /tasks/{task_id}

Key service facts:
  - update_issue makes TWO find_one calls: pre-update (current state) and
    post-update (final doc).  Use find_one.side_effect=[pre, post].
  - delete_issue: update_many (subtask cascade) → update_one → find_one (audit log).
  - Invalid status in PATCH → route catches ValueError → error_response(422).
  - All HTTP responses are 200; logical status lives in body["statusCode"].
"""

import pytest
from bson import ObjectId
from unittest.mock import MagicMock

from tests.conftest import (
    PROJECT_ID, EPIC_OID, EPIC_ID, SPRINT_OID, SPRINT_ID,
    TASK_ID, TASK_OID, USER_ID, USER_OID,
    fresh_task, make_cursor,
)

_LIST_URL   = f"/api/v1/projects/{PROJECT_ID}/tasks"
_DETAIL_URL = f"/api/v1/tasks/{TASK_ID}"


# ══════════════════════════════════════════════════════════════════════════
# CREATE
# ══════════════════════════════════════════════════════════════════════════

async def test_create_task_success(client):
    """POST /projects/{id}/tasks returns statusCode 201 and type=TASK."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=TASK_OID)
    db.issues.find_one.return_value = fresh_task()

    resp = await ac.post(_LIST_URL, json={"title": "Alpha Task"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["statusCode"] == 201
    assert body["data"]["title"] == "Alpha Task"
    assert body["data"]["type"] == "TASK"
    assert "id" in body["data"]


async def test_create_task_default_status(client):
    """POST without a status stores and returns 'To Do' as default."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=TASK_OID)
    db.issues.find_one.return_value = fresh_task(status="To Do")

    resp = await ac.post(_LIST_URL, json={"title": "Unstarted Task"})

    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "To Do"


async def test_create_task_with_story_points(client):
    """POST with storyPoints stores and echoes back the value."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=TASK_OID)
    db.issues.find_one.return_value = fresh_task(storyPoints=5)

    resp = await ac.post(_LIST_URL, json={"title": "Estimated Task", "storyPoints": 5})

    assert resp.status_code == 200
    assert resp.json()["data"]["storyPoints"] == 5


# ══════════════════════════════════════════════════════════════════════════
# LIST
# ══════════════════════════════════════════════════════════════════════════

async def test_list_tasks_empty(client):
    """GET /projects/{id}/tasks returns an empty list when none exist."""
    ac, db = client

    db.issues.find.return_value = make_cursor([])

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"] == []


async def test_list_tasks_returns_data(client):
    """GET /projects/{id}/tasks returns all non-deleted tasks."""
    ac, db = client

    t1 = fresh_task(title="Task 1")
    t2 = fresh_task(_id=ObjectId(), title="Task 2")
    db.issues.find.return_value = make_cursor([t1, t2])

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 2


async def test_list_tasks_sprint_filter(client):
    """GET ?sprintId=... returns only tasks in that sprint."""
    ac, db = client

    db.issues.find.return_value = make_cursor([fresh_task(sprintId=SPRINT_OID)])

    resp = await ac.get(_LIST_URL, params={"sprintId": SPRINT_ID})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 1
    assert body["data"][0]["sprintId"] == SPRINT_ID


# ══════════════════════════════════════════════════════════════════════════
# GET BY ID
# ══════════════════════════════════════════════════════════════════════════

async def test_get_task_success(client):
    """GET /tasks/{id} returns the task with correct id and type."""
    ac, db = client

    db.issues.find_one.return_value = fresh_task()

    resp = await ac.get(_DETAIL_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["id"] == TASK_ID
    assert body["data"]["type"] == "TASK"


async def test_get_task_not_found(client):
    """GET /tasks/{id} for a missing task returns success=False, statusCode 404."""
    ac, db = client

    db.issues.find_one.return_value = None

    resp = await ac.get(f"/api/v1/tasks/{ObjectId()}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 404


# ══════════════════════════════════════════════════════════════════════════
# UPDATE
# ══════════════════════════════════════════════════════════════════════════

async def test_update_task_success(client):
    """PATCH /tasks/{id} updates fields and returns the new document."""
    ac, db = client

    db.issues.find_one.side_effect = [
        {"_id": TASK_OID, "assigneeId": None, "title": "Alpha Task", "type": "TASK"},
        fresh_task(title="Renamed Task", status="In Progress"),
    ]
    db.issues.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.patch(_DETAIL_URL, json={"title": "Renamed Task", "status": "In Progress"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["title"] == "Renamed Task"
    assert body["data"]["status"] == "In Progress"


async def test_update_task_invalid_status(client):
    """PATCH with an invalid status returns error_response with statusCode 422."""
    ac, db = client

    db.issues.find_one.return_value = {
        "_id": TASK_OID, "assigneeId": None, "title": "Alpha Task", "type": "TASK"
    }

    resp = await ac.patch(_DETAIL_URL, json={"status": "NOT_VALID"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 422
    assert "invalid status" in body["message"].lower()


# ══════════════════════════════════════════════════════════════════════════
# STATUS CHANGE
# ══════════════════════════════════════════════════════════════════════════

async def test_change_task_status(client):
    """POST /tasks/{id}/status with a valid status returns the updated task."""
    ac, db = client

    db.issues.find_one.side_effect = [
        {"_id": TASK_OID, "assigneeId": None, "title": "Alpha Task", "type": "TASK"},
        fresh_task(status="Done"),
    ]
    db.issues.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.post(f"{_DETAIL_URL}/status", json={"status": "Done"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["status"] == "Done"


# ══════════════════════════════════════════════════════════════════════════
# DELETE
# ══════════════════════════════════════════════════════════════════════════

async def test_delete_task_soft_deletes(client):
    """DELETE /tasks/{id} sets isDeleted=True on the task document."""
    ac, db = client

    db.issues.find_one.return_value = None  # audit-log lookup; None is safe

    resp = await ac.delete(_DETAIL_URL)

    assert resp.status_code == 200
    assert resp.json()["success"] is True

    call_args = db.issues.update_one.call_args
    update_op = call_args[0][1]
    assert update_op["$set"]["isDeleted"] is True


async def test_delete_task_cascades_subtasks(client):
    """DELETE /tasks/{id} calls update_many to soft-delete linked SUBTASK records first."""
    ac, db = client

    db.issues.find_one.return_value = None

    await ac.delete(_DETAIL_URL)

    assert db.issues.update_many.call_count >= 1
    cascade_filter = db.issues.update_many.call_args_list[0][0][0]
    assert cascade_filter["type"] == "SUBTASK"
    cascade_update = db.issues.update_many.call_args_list[0][0][1]
    assert cascade_update["$set"]["isDeleted"] is True
