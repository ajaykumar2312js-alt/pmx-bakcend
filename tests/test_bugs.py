"""
Bug module — CRUD + transitions + reporter + parent ref tests (14 tests).

Routes (all under /api/v1):
  POST   /projects/{project_id}/bugs
  GET    /projects/{project_id}/bugs
  GET    /bugs/{bug_id}
  PATCH  /bugs/{bug_id}
  POST   /bugs/{bug_id}/transition
  DELETE /bugs/{bug_id}

Key service facts:
  - create_bug route extracts reporterId from Bearer JWT via _extract_user_id();
    mock app.services.auth_service.decode_token to inject a known sub.
  - get_issue_by_id for BUG: if doc has parentId, makes a SECOND find_one call
    to hydrate the parent reference.  Use find_one.side_effect=[bug, parent].
  - transition_bug: find_one (current) → update_one → find_one (updated).
    Use find_one.side_effect=[current_bug, updated_bug].
  - update_issue: find_one (pre-update state) → update_one → find_one (post-update).
  - delete_issue: update_many (subtask cascade) → update_one → find_one (audit log).
  - BUG_TRANSITIONS: To Do→[In Progress], In Progress→[In Review, To Do],
    In Review→[Done, In Progress], Done→[In Progress].
  - Invalid transitions or invalid status in PATCH → route catches ValueError
    → error_response(422) → HTTP 200 with success=False, statusCode=422.
"""

import pytest
from bson import ObjectId
from unittest.mock import MagicMock, patch

from tests.conftest import (
    PROJECT_ID, EPIC_OID, EPIC_ID,
    BUG_ID, BUG_OID, USER_ID, USER_OID,
    fresh_bug, make_cursor,
)

_LIST_URL   = f"/api/v1/projects/{PROJECT_ID}/bugs"
_DETAIL_URL = f"/api/v1/bugs/{BUG_ID}"


# ══════════════════════════════════════════════════════════════════════════
# CREATE
# ══════════════════════════════════════════════════════════════════════════

async def test_create_bug_success(client):
    """POST /projects/{id}/bugs returns statusCode 201 and type=BUG."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=BUG_OID)
    db.issues.find_one.return_value = fresh_bug()

    resp = await ac.post(_LIST_URL, json={"title": "Alpha Bug"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["statusCode"] == 201
    assert body["data"]["title"] == "Alpha Bug"
    assert body["data"]["type"] == "BUG"
    assert "id" in body["data"]


async def test_create_bug_missing_title(client):
    """POST without the required title field triggers Pydantic validation → HTTP 422."""
    ac, _ = client

    resp = await ac.post(_LIST_URL, json={"severity": "HIGH"})

    assert resp.status_code == 422


async def test_create_bug_captures_reporter(client):
    """POST with a valid Bearer token stores the decoded user sub as reporterId."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=BUG_OID)
    db.issues.find_one.return_value = fresh_bug(reporterId=USER_OID)

    with patch("app.services.auth_service.decode_token", return_value={"sub": USER_ID}):
        resp = await ac.post(
            _LIST_URL,
            json={"title": "Reported Bug"},
            headers={"Authorization": "Bearer fake-token"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["reporterId"] == USER_ID


async def test_create_bug_default_status(client):
    """POST without a status stores and returns 'To Do' as default."""
    ac, db = client

    db.issues.insert_one.return_value = MagicMock(inserted_id=BUG_OID)
    db.issues.find_one.return_value = fresh_bug(status="To Do")

    resp = await ac.post(_LIST_URL, json={"title": "Unstarted Bug"})

    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "To Do"


# ══════════════════════════════════════════════════════════════════════════
# LIST
# ══════════════════════════════════════════════════════════════════════════

async def test_list_bugs_empty(client):
    """GET /projects/{id}/bugs returns an empty list when none exist."""
    ac, db = client

    db.issues.find.return_value = make_cursor([])

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"] == []


async def test_list_bugs_returns_data(client):
    """GET /projects/{id}/bugs returns all non-deleted bugs."""
    ac, db = client

    b1 = fresh_bug(title="Bug 1")
    b2 = fresh_bug(_id=ObjectId(), title="Bug 2")
    db.issues.find.return_value = make_cursor([b1, b2])

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 2


async def test_list_bugs_severity_filter(client):
    """GET ?severity=HIGH forwards the filter; matching bugs are returned."""
    ac, db = client

    db.issues.find.return_value = make_cursor([fresh_bug(severity="HIGH")])

    resp = await ac.get(_LIST_URL, params={"severity": "HIGH"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 1
    assert body["data"][0]["severity"] == "HIGH"


# ══════════════════════════════════════════════════════════════════════════
# GET BY ID
# ══════════════════════════════════════════════════════════════════════════

async def test_get_bug_success(client):
    """GET /bugs/{id} returns the bug with correct id and type."""
    ac, db = client

    db.issues.find_one.return_value = fresh_bug()

    resp = await ac.get(_DETAIL_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["id"] == BUG_ID
    assert body["data"]["type"] == "BUG"


async def test_get_bug_not_found(client):
    """GET /bugs/{id} for a missing bug returns success=False, statusCode 404."""
    ac, db = client

    db.issues.find_one.return_value = None

    resp = await ac.get(f"/api/v1/bugs/{ObjectId()}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 404


async def test_get_bug_with_parent(client):
    """GET /bugs/{id} populates a parent object when parentId is set on the bug."""
    ac, db = client

    # Any ObjectId as parent — reusing BUG_OID for simplicity (different from BUG_OID context below)
    parent_oid = ObjectId()
    # The service captures parentId BEFORE calling format_issue, then makes a second find_one.
    db.issues.find_one.side_effect = [
        fresh_bug(parentId=parent_oid),                                             # 1st: the bug
        {"_id": parent_oid, "title": "Parent Story", "type": "STORY"},              # 2nd: parent lookup
    ]

    resp = await ac.get(_DETAIL_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    parent = body["data"].get("parent")
    assert parent is not None
    assert parent["title"] == "Parent Story"
    assert parent["type"] == "STORY"


# ══════════════════════════════════════════════════════════════════════════
# UPDATE
# ══════════════════════════════════════════════════════════════════════════

async def test_update_bug_success(client):
    """PATCH /bugs/{id} updates fields and returns the new document."""
    ac, db = client

    db.issues.find_one.side_effect = [
        {"_id": BUG_OID, "assigneeId": None, "title": "Alpha Bug", "type": "BUG"},
        fresh_bug(title="Fixed Bug", status="In Review"),
    ]
    db.issues.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.patch(_DETAIL_URL, json={"title": "Fixed Bug", "status": "In Review"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["title"] == "Fixed Bug"
    assert body["data"]["status"] == "In Review"


async def test_update_bug_invalid_status(client):
    """
    PATCH with only {"status": "INVALID"} (no title required on update)
    returns error_response with statusCode 422.
    UpdateBugPayload makes title Optional so partial updates work correctly.
    """
    ac, db = client

    db.issues.find_one.return_value = {
        "_id": BUG_OID, "assigneeId": None, "title": "Alpha Bug", "type": "BUG"
    }

    resp = await ac.patch(_DETAIL_URL, json={"status": "INVALID"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 422


# ══════════════════════════════════════════════════════════════════════════
# BUG TRANSITIONS
# ══════════════════════════════════════════════════════════════════════════

async def test_transition_bug_start(client):
    """POST /bugs/{id}/transition {action: 'start'} moves 'To Do' → 'In Progress'."""
    ac, db = client

    db.issues.find_one.side_effect = [
        fresh_bug(status="To Do"),          # 1st call: current state
        fresh_bug(status="In Progress"),    # 2nd call: after update
    ]
    db.issues.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.post(f"{_DETAIL_URL}/transition", json={"action": "start"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["status"] == "In Progress"


async def test_transition_bug_done(client):
    """POST {action: 'done'} from 'In Review' moves to 'Done'."""
    ac, db = client

    db.issues.find_one.side_effect = [
        fresh_bug(status="In Review"),
        fresh_bug(status="Done"),
    ]
    db.issues.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.post(f"{_DETAIL_URL}/transition", json={"action": "done"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["status"] == "Done"


async def test_transition_bug_invalid(client):
    """
    POST {action: 'done'} from 'To Do' (not allowed by BUG_TRANSITIONS) returns
    error_response with statusCode 422.
    BUG_TRANSITIONS['To Do'] = ['In Progress'], so 'Done' is invalid.
    """
    ac, db = client

    db.issues.find_one.return_value = fresh_bug(status="To Do")

    resp = await ac.post(f"{_DETAIL_URL}/transition", json={"action": "done"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 422
    assert "cannot transition" in body["message"].lower()


async def test_transition_bug_not_found(client):
    """POST /bugs/{id}/transition when bug is missing returns statusCode 422."""
    ac, db = client

    db.issues.find_one.return_value = None

    resp = await ac.post(f"/api/v1/bugs/{ObjectId()}/transition", json={"action": "start"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 422


# ══════════════════════════════════════════════════════════════════════════
# DELETE
# ══════════════════════════════════════════════════════════════════════════

async def test_delete_bug_soft_deletes(client):
    """DELETE /bugs/{id} sets isDeleted=True and cascades to linked subtasks."""
    ac, db = client

    db.issues.find_one.return_value = None  # audit-log fetch; None is safe

    resp = await ac.delete(_DETAIL_URL)

    assert resp.status_code == 200
    assert resp.json()["success"] is True

    # update_one must set isDeleted=True
    update_op = db.issues.update_one.call_args[0][1]
    assert update_op["$set"]["isDeleted"] is True

    # update_many must soft-delete SUBTASK children first
    assert db.issues.update_many.call_count >= 1
    cascade_filter = db.issues.update_many.call_args_list[0][0][0]
    assert cascade_filter["type"] == "SUBTASK"
