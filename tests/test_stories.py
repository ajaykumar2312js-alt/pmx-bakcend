"""
User Story module — CRUD + status change + subtask cascade tests (12 tests).

Routes (all under /api/v1):
  POST   /projects/{project_id}/stories
  GET    /projects/{project_id}/stories
  GET    /stories/{story_id}
  PATCH  /stories/{story_id}
  POST   /stories/{story_id}/status
  DELETE /stories/{story_id}

Key service facts:
  - update_issue makes TWO find_one calls: one BEFORE update (current state)
    and one AFTER (updated doc). Use side_effect=[pre_doc, post_doc].
  - delete_issue calls update_many (subtask cascade) → update_one → find_one
    (for audit log; returning None is safe since the call is guarded by `if doc:`).
  - Invalid status in PATCH → route catches ValueError → error_response(422).
  - All HTTP responses are 200; logical status lives in body["statusCode"].
"""

import pytest
from bson import ObjectId
from unittest.mock import MagicMock, patch

from tests.conftest import (
    PROJECT_ID, EPIC_OID, EPIC_ID,
    STORY_ID, STORY_OID, USER_ID, USER_OID,
    fresh_story, make_cursor,
)

_LIST_URL   = f"/api/v1/projects/{PROJECT_ID}/stories"
_DETAIL_URL = f"/api/v1/stories/{STORY_ID}"


# ══════════════════════════════════════════════════════════════════════════
# CREATE
# ══════════════════════════════════════════════════════════════════════════

async def test_create_story_success(client):
    """POST /projects/{id}/stories returns statusCode 201, type=STORY."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=STORY_OID)
    db.issues.find_one.return_value = fresh_story()

    resp = await ac.post(_LIST_URL, json={"title": "Alpha Story"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["statusCode"] == 201
    assert body["data"]["title"] == "Alpha Story"
    assert body["data"]["type"] == "STORY"
    assert "id" in body["data"]


async def test_create_story_default_status(client):
    """POST without a status field stores and returns 'To Do'."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=STORY_OID)
    db.issues.find_one.return_value = fresh_story(status="To Do")

    resp = await ac.post(_LIST_URL, json={"title": "Statusless Story"})

    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "To Do"


async def test_create_story_with_epic(client):
    """POST with epicId stores and echoes back the epic reference."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=STORY_OID)
    db.issues.find_one.return_value = fresh_story(epicId=EPIC_OID)

    resp = await ac.post(
        _LIST_URL,
        json={"title": "Epic Story", "epicId": EPIC_ID},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["epicId"] == EPIC_ID


# ══════════════════════════════════════════════════════════════════════════
# LIST
# ══════════════════════════════════════════════════════════════════════════

async def test_list_stories_empty(client):
    """GET /projects/{id}/stories returns an empty list when none exist."""
    ac, db = client

    db.issues.find.return_value = make_cursor([])

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"] == []


async def test_list_stories_returns_data(client):
    """GET /projects/{id}/stories returns all non-deleted stories."""
    ac, db = client

    s1 = fresh_story(title="Story 1")
    s2 = fresh_story(_id=ObjectId(), title="Story 2")
    db.issues.find.return_value = make_cursor([s1, s2])

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 2


async def test_list_stories_epic_filter(client):
    """GET ?epicId=... returns only stories linked to that epic."""
    ac, db = client

    db.issues.find.return_value = make_cursor([fresh_story(epicId=EPIC_OID)])

    resp = await ac.get(_LIST_URL, params={"epicId": EPIC_ID})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 1
    assert body["data"][0]["epicId"] == EPIC_ID


# ══════════════════════════════════════════════════════════════════════════
# GET BY ID
# ══════════════════════════════════════════════════════════════════════════

async def test_get_story_success(client):
    """GET /stories/{id} returns the story with correct id."""
    ac, db = client

    db.issues.find_one.return_value = fresh_story()

    resp = await ac.get(_DETAIL_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["id"] == STORY_ID
    assert body["data"]["type"] == "STORY"


async def test_get_story_not_found(client):
    """GET /stories/{id} for a missing story returns success=False, statusCode 404."""
    ac, db = client

    db.issues.find_one.return_value = None

    resp = await ac.get(f"/api/v1/stories/{ObjectId()}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 404


# ══════════════════════════════════════════════════════════════════════════
# UPDATE
# ══════════════════════════════════════════════════════════════════════════

async def test_update_story_title(client):
    """PATCH /stories/{id} updates the title and returns the new document."""
    ac, db = client

    # update_issue fetches current state first, then the updated state
    db.issues.find_one.side_effect = [
        {"_id": STORY_OID, "assigneeId": None, "title": "Alpha Story", "type": "STORY"},
        fresh_story(title="Updated Title"),
    ]
    db.issues.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.patch(_DETAIL_URL, json={"title": "Updated Title"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["title"] == "Updated Title"


async def test_update_story_invalid_status(client):
    """PATCH with a status outside KANBAN_STATUSES → error_response with statusCode 422."""
    ac, db = client

    db.issues.find_one.return_value = {
        "_id": STORY_OID, "assigneeId": None, "title": "Alpha Story", "type": "STORY"
    }

    resp = await ac.patch(_DETAIL_URL, json={"status": "BOGUS"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 422
    assert "invalid status" in body["message"].lower()


# ══════════════════════════════════════════════════════════════════════════
# STATUS CHANGE
# ══════════════════════════════════════════════════════════════════════════

async def test_change_story_status(client):
    """POST /stories/{id}/status with a valid status returns the updated story."""
    ac, db = client

    db.issues.find_one.side_effect = [
        {"_id": STORY_OID, "assigneeId": None, "title": "Alpha Story", "type": "STORY"},
        fresh_story(status="In Progress"),
    ]
    db.issues.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.post(f"{_DETAIL_URL}/status", json={"status": "In Progress"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["status"] == "In Progress"


# ══════════════════════════════════════════════════════════════════════════
# DELETE
# ══════════════════════════════════════════════════════════════════════════

async def test_delete_story_soft_deletes(client):
    """DELETE /stories/{id} sets isDeleted=True via update_one."""
    ac, db = client

    # find_one for audit log may return None — that is safe (guarded by `if doc:`)
    db.issues.find_one.return_value = None

    resp = await ac.delete(_DETAIL_URL)

    assert resp.status_code == 200
    assert resp.json()["success"] is True

    # The update_one call must set isDeleted=True
    call_args = db.issues.update_one.call_args
    assert call_args is not None
    update_op = call_args[0][1]
    assert update_op["$set"]["isDeleted"] is True


async def test_delete_story_cascades_subtasks(client):
    """DELETE /stories/{id} first soft-deletes linked SUBTASK records via update_many."""
    ac, db = client

    db.issues.find_one.return_value = None

    await ac.delete(_DETAIL_URL)

    # update_many is called for SUBTASK cascade before update_one
    assert db.issues.update_many.call_count >= 1
    cascade_call = db.issues.update_many.call_args_list[0]
    cascade_filter = cascade_call[0][0]
    assert cascade_filter["type"] == "SUBTASK"
    assert cascade_filter["isDeleted"] is False
    cascade_update = cascade_call[0][1]
    assert cascade_update["$set"]["isDeleted"] is True
