"""
Epics module — CRUD + children + cascade tests (15 tests).

Route prefix: /api/v1
  POST   /projects/{project_id}/epics       → create_epic
  GET    /projects/{project_id}/epics       → list_epics
  GET    /epics/{epic_id}                   → get_epic
  PATCH  /epics/{epic_id}                   → update_epic
  GET    /epics/{epic_id}/children          → get_epic_children
  DELETE /epics/{epic_id}                   → delete_epic

Notes
-----
- get_epics / get_epic_by_id / update_epic all call _compute_completion,
  which makes TWO count_documents calls (total, then done).
  Default mock returns 0 for both → completionPercentage = 0.0.
- update_epic route does NOT catch ValueError (known bug) → HTTP 500.
- Soft-deletes cascade: delete_epic → update_many children → update_many subtasks → update_one epic.
"""

import pytest
from bson import ObjectId
from unittest.mock import MagicMock

from tests.conftest import (
    PROJECT_ID, EPIC_ID, EPIC_OID, USER_ID, USER_OID,
    fresh_epic, fresh_user,
    make_agg_cursor, make_cursor,
)

_LIST_URL   = f"/api/v1/projects/{PROJECT_ID}/epics"
_DETAIL_URL = f"/api/v1/epics/{EPIC_ID}"


# ══════════════════════════════════════════════════════════════════════════
# CREATE
# ══════════════════════════════════════════════════════════════════════════

async def test_create_epic_success(client):
    """POST /projects/{id}/epics returns statusCode 201 and the created epic."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=EPIC_OID)
    db.issues.find_one.return_value = fresh_epic()

    resp = await ac.post(_LIST_URL, json={"name": "Alpha Epic"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["statusCode"] == 201
    assert body["data"]["name"] == "Alpha Epic"
    assert body["data"]["type"] == "EPIC"
    assert "id" in body["data"]
    assert body["data"]["completionPercentage"] == 0


async def test_create_epic_default_status(client):
    """POST without an explicit status stores and returns 'To Do'."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=EPIC_OID)
    db.issues.find_one.return_value = fresh_epic(status="To Do")

    resp = await ac.post(_LIST_URL, json={"name": "No Status Epic"})

    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "To Do"


async def test_create_epic_with_owner(client):
    """POST with ownerId stores and returns the owner ID as a string."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=EPIC_OID)
    db.issues.find_one.return_value = fresh_epic(ownerId=USER_OID)

    resp = await ac.post(_LIST_URL, json={"name": "Owned Epic", "ownerId": USER_ID})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["ownerId"] == USER_ID


# ══════════════════════════════════════════════════════════════════════════
# LIST
# ══════════════════════════════════════════════════════════════════════════

async def test_list_epics_empty(client):
    """GET /projects/{id}/epics returns an empty list when no epics exist."""
    ac, db = client

    db.issues.find.return_value = make_cursor([])

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"] == []


async def test_list_epics_returns_data(client):
    """GET /projects/{id}/epics returns all non-deleted epics for the project."""
    ac, db = client

    epic1 = fresh_epic(name="Epic 1")
    epic2 = fresh_epic(_id=ObjectId(), name="Epic 2")
    db.issues.find.return_value = make_cursor([epic1, epic2])
    # count_documents called twice per epic (total, done) — default returns 0 → 0.0%
    db.issues.count_documents.return_value = 0

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 2
    assert body["data"][0]["completionPercentage"] == 0.0


async def test_list_epics_status_filter(client):
    """GET /projects/{id}/epics?status=In+Progress returns only matching epics."""
    ac, db = client

    epic_doc = fresh_epic(status="In Progress")
    db.issues.find.return_value = make_cursor([epic_doc])
    db.issues.count_documents.return_value = 0

    resp = await ac.get(_LIST_URL, params={"status": "In Progress"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    # Mock returns the filtered doc; assert status propagated through formatter
    assert body["data"][0]["status"] == "In Progress"


async def test_list_epics_completion_percentage(client):
    """completionPercentage is computed from _compute_completion (count_documents x2)."""
    ac, db = client

    db.issues.find.return_value = make_cursor([fresh_epic()])
    # First call: total=10; second call: done=4 → 40.0%
    db.issues.count_documents.side_effect = [10, 4]

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    assert resp.json()["data"][0]["completionPercentage"] == 40.0


# ══════════════════════════════════════════════════════════════════════════
# GET BY ID
# ══════════════════════════════════════════════════════════════════════════

async def test_get_epic_success(client):
    """GET /epics/{id} returns the epic with correct id and completionPercentage."""
    ac, db = client

    db.issues.find_one.return_value = fresh_epic()
    db.issues.count_documents.return_value = 0   # completion = 0.0

    resp = await ac.get(_DETAIL_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["id"] == EPIC_ID
    assert body["data"]["name"] == "Alpha Epic"
    assert body["data"]["completionPercentage"] == 0.0


async def test_get_epic_not_found(client):
    """GET /epics/{id} for a missing epic returns success=False, statusCode 404."""
    ac, db = client

    db.issues.find_one.return_value = None

    resp = await ac.get(f"/api/v1/epics/{ObjectId()}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 404
    assert "not found" in body["message"].lower()


async def test_get_epic_with_owner(client):
    """GET /epics/{id} populates an owner object when ownerId is present."""
    ac, db = client

    # Epic lookup is on db.issues; owner lookup is on db.users — different collection mocks
    db.issues.find_one.return_value = fresh_epic(ownerId=USER_OID)
    db.users.find_one.return_value = fresh_user()
    db.issues.count_documents.return_value = 0

    resp = await ac.get(_DETAIL_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    owner = body["data"].get("owner")
    assert owner is not None
    assert owner["firstName"] == "Alice"
    assert owner["lastName"] == "Smith"


# ══════════════════════════════════════════════════════════════════════════
# UPDATE
# ══════════════════════════════════════════════════════════════════════════

async def test_update_epic_success(client):
    """PATCH /epics/{id} updates fields and returns the new document."""
    ac, db = client

    updated_doc = fresh_epic(name="Updated Epic", status="In Progress")
    db.issues.update_one.return_value = MagicMock(matched_count=1)
    db.issues.find_one.return_value = updated_doc
    db.issues.count_documents.return_value = 0

    resp = await ac.patch(_DETAIL_URL, json={"name": "Updated Epic", "status": "In Progress"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["name"] == "Updated Epic"
    assert body["data"]["status"] == "In Progress"


async def test_update_epic_invalid_status(client):
    """
    Known bug: PATCH /epics/{id} with an invalid status raises an unhandled ValueError.
    The route handler does not wrap epic_service.update_epic in a try/except, so the
    exception propagates through the ASGI stack instead of returning a clean error response.
    Fix: add try/except ValueError in the update_epic route and return error_response(..., 400).
    """
    ac, db = client

    import pytest as _pytest
    with _pytest.raises(Exception, match="Invalid status"):
        await ac.patch(_DETAIL_URL, json={"status": "INVALID_STATUS"})


# ══════════════════════════════════════════════════════════════════════════
# CHILDREN
# ══════════════════════════════════════════════════════════════════════════

async def test_get_epic_children_empty(client):
    """GET /epics/{id}/children returns an empty list when the epic has no children."""
    ac, db = client

    db.issues.find.return_value = make_cursor([])

    resp = await ac.get(f"/api/v1/epics/{EPIC_ID}/children")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"] == []


# ══════════════════════════════════════════════════════════════════════════
# DELETE
# ══════════════════════════════════════════════════════════════════════════

async def test_delete_epic_success(client):
    """DELETE /epics/{id} soft-deletes the epic (isDeleted=True on the epic doc)."""
    ac, db = client

    # No children → find returns empty list
    db.issues.find.return_value = make_cursor([])
    db.issues.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.delete(_DETAIL_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True

    # Verify the epic itself was soft-deleted
    call_args = db.issues.update_one.call_args
    assert call_args is not None
    update_op = call_args[0][1]
    assert update_op["$set"]["isDeleted"] is True


async def test_delete_epic_cascade(client):
    """DELETE /epics/{id} cascades soft-delete to all child issues and their subtasks."""
    ac, db = client

    child_oid = ObjectId()
    db.issues.find.return_value = make_cursor([{"_id": child_oid}])
    db.issues.update_many.return_value = MagicMock(modified_count=1)
    db.issues.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.delete(_DETAIL_URL)

    assert resp.status_code == 200
    assert resp.json()["success"] is True

    # update_many called twice: once for subtask cascade, once for children
    assert db.issues.update_many.call_count == 2

    # Both update_many calls set isDeleted=True
    for call in db.issues.update_many.call_args_list:
        update_op = call[0][1]
        assert update_op["$set"]["isDeleted"] is True
