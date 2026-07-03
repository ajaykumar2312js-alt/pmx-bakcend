"""
Sprint module — CRUD + lifecycle tests (14 tests).

Route → Controller → Service chain (all under /api/v1):
  POST   /projects/{project_id}/sprints      → create_sprint
  GET    /projects/{project_id}/sprints      → list_sprints
  PATCH  /sprints/{sprint_id}                → update_sprint
  POST   /sprints/{sprint_id}/start          → start_sprint
  POST   /sprints/{sprint_id}/complete       → complete_sprint
  DELETE /sprints/{sprint_id}                → delete_sprint

Controller error-handling:
  start_sprint:    ValueError → error_response(msg, status_code=409)
  get_sprint_issues: ValueError → error_response(msg, status_code=404)
  complete_sprint: ValueError → error_response(msg, status_code=422)
  (delete has no try/except)

Key service mock patterns:
  create_sprint  → insert_one + find_one
  get_sprints    → find().sort().to_list()                 [make_cursor]
  update_sprint  → update_one + find_one
  start_sprint   → find_one (check) + update_one + find_one (via update_sprint)
                   → find_one.side_effect = [PLANNED_doc, ACTIVE_doc]
  complete_sprint (move_to_backlog)
                 → find_one (check ACTIVE)
                 → issues.find().to_list() (incomplete)
                 → issues.update_many (clear sprintId)
                 → sprints.update_one (set COMPLETED)
                 → sprints.find_one (return result)
                 → find_one.side_effect = [ACTIVE_doc, COMPLETED_doc]
  complete_sprint (move_to_next_sprint)
                 → find_one(current) + find_one(next) + … + find_one(return)
                 → find_one.side_effect = [ACTIVE_doc, NEXT_doc, COMPLETED_doc]
  delete_sprint  → update_one only (no find_one)
"""

import pytest
from bson import ObjectId
from unittest.mock import MagicMock

from tests.conftest import (
    PROJECT_ID, SPRINT_ID, SPRINT_OID, STORY_OID,
    fresh_sprint, fresh_story, make_cursor,
)

_LIST_URL   = f"/api/v1/projects/{PROJECT_ID}/sprints"
_DETAIL_URL = f"/api/v1/sprints/{SPRINT_ID}"


# ══════════════════════════════════════════════════════════════════════════
# CREATE
# ══════════════════════════════════════════════════════════════════════════

async def test_create_sprint_success(client):
    """POST /projects/{id}/sprints returns statusCode 201 with sprint data."""
    ac, db = client

    db.sprints.insert_one.return_value = MagicMock(inserted_id=SPRINT_OID)
    db.sprints.find_one.return_value = fresh_sprint()

    resp = await ac.post(_LIST_URL, json={"name": "Sprint 1"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["statusCode"] == 201
    assert body["data"]["name"] == "Sprint 1"
    assert "id" in body["data"]


async def test_create_sprint_default_status_planned(client):
    """POST without a status stores PLANNED as the default."""
    ac, db = client

    db.sprints.insert_one.return_value = MagicMock(inserted_id=SPRINT_OID)
    db.sprints.find_one.return_value = fresh_sprint(status="PLANNED")

    resp = await ac.post(_LIST_URL, json={"name": "New Sprint"})

    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "PLANNED"


async def test_create_sprint_stores_goal_and_dates(client):
    """POST with goal, startDate, endDate echoes them back."""
    ac, db = client

    db.sprints.insert_one.return_value = MagicMock(inserted_id=SPRINT_OID)
    db.sprints.find_one.return_value = fresh_sprint(
        goal="Ship login", startDate="2025-07-01", endDate="2025-07-14"
    )

    resp = await ac.post(
        _LIST_URL,
        json={"name": "Sprint 1", "goal": "Ship login",
              "startDate": "2025-07-01", "endDate": "2025-07-14"},
    )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["goal"] == "Ship login"
    assert data["startDate"] == "2025-07-01"
    assert data["endDate"] == "2025-07-14"


# ══════════════════════════════════════════════════════════════════════════
# LIST
# ══════════════════════════════════════════════════════════════════════════

async def test_list_sprints_empty(client):
    """GET /projects/{id}/sprints returns an empty list when none exist."""
    ac, db = client

    db.sprints.find.return_value = make_cursor([])

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"] == []


async def test_list_sprints_returns_data(client):
    """GET /projects/{id}/sprints returns all non-deleted sprints."""
    ac, db = client

    s1 = fresh_sprint(name="Sprint 1")
    s2 = fresh_sprint(_id=ObjectId(), name="Sprint 2", status="ACTIVE")
    db.sprints.find.return_value = make_cursor([s1, s2])

    resp = await ac.get(_LIST_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 2


# ══════════════════════════════════════════════════════════════════════════
# UPDATE
# ══════════════════════════════════════════════════════════════════════════

async def test_update_sprint_name(client):
    """PATCH /sprints/{id} with a new name returns the updated document."""
    ac, db = client

    db.sprints.update_one.return_value = MagicMock(matched_count=1)
    db.sprints.find_one.return_value = fresh_sprint(name="Renamed Sprint")

    resp = await ac.patch(_DETAIL_URL, json={"name": "Renamed Sprint"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["name"] == "Renamed Sprint"


# ══════════════════════════════════════════════════════════════════════════
# START
# ══════════════════════════════════════════════════════════════════════════

async def test_start_sprint_success(client):
    """POST /sprints/{id}/start transitions status from PLANNED → ACTIVE."""
    ac, db = client

    # start_sprint: find_one (check) → update_one → find_one (via update_sprint)
    db.sprints.find_one.side_effect = [
        fresh_sprint(status="PLANNED"),   # guard check
        fresh_sprint(status="ACTIVE"),    # returned after update
    ]
    db.sprints.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.post(f"{_DETAIL_URL}/start")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ACTIVE"


async def test_start_sprint_already_active(client):
    """POST /start on an already-ACTIVE sprint returns success=False, statusCode 409."""
    ac, db = client

    db.sprints.find_one.return_value = fresh_sprint(status="ACTIVE")

    resp = await ac.post(f"{_DETAIL_URL}/start")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 409
    assert "already active" in body["message"].lower()


async def test_start_sprint_not_found(client):
    """POST /start for a missing sprint returns success=False, statusCode 409."""
    ac, db = client

    db.sprints.find_one.return_value = None

    resp = await ac.post(f"/api/v1/sprints/{ObjectId()}/start")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 409
    assert "not found" in body["message"].lower()


# ══════════════════════════════════════════════════════════════════════════
# COMPLETE
# ══════════════════════════════════════════════════════════════════════════

async def test_complete_sprint_move_to_backlog(client):
    """POST /complete with action=move_to_backlog clears sprintId on incomplete issues."""
    ac, db = client

    incomplete = fresh_story(status="In Progress", sprintId=SPRINT_OID)
    db.sprints.find_one.side_effect = [
        fresh_sprint(status="ACTIVE"),      # guard check
        fresh_sprint(status="COMPLETED"),   # returned after update
    ]
    db.issues.find.return_value = make_cursor([incomplete])
    db.issues.update_many.return_value = MagicMock(modified_count=1)
    db.sprints.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.post(
        f"{_DETAIL_URL}/complete",
        json={"action": "move_to_backlog"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["sprint"]["status"] == "COMPLETED"
    assert body["data"]["movedIssues"] == 1
    assert body["data"]["action"] == "move_to_backlog"

    # Verify incomplete issues had sprintId cleared (set to None)
    update_call = db.issues.update_many.call_args[0][1]
    assert update_call["$set"]["sprintId"] is None


async def test_complete_sprint_move_to_next_sprint(client):
    """POST /complete with action=move_to_sprint reassigns issues to the target sprint."""
    ac, db = client

    next_oid = ObjectId()
    next_id  = str(next_oid)

    incomplete = fresh_story(status="To Do", sprintId=SPRINT_OID)
    db.sprints.find_one.side_effect = [
        fresh_sprint(status="ACTIVE"),                        # 1st: current sprint check
        fresh_sprint(_id=next_oid, name="Sprint 2"),          # 2nd: next sprint exists
        fresh_sprint(status="COMPLETED"),                     # 3rd: return completed sprint
    ]
    db.issues.find.return_value = make_cursor([incomplete])
    db.issues.update_many.return_value = MagicMock(modified_count=1)
    db.sprints.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.post(
        f"{_DETAIL_URL}/complete",
        json={"action": "move_to_sprint", "nextSprintId": next_id},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["movedIssues"] == 1
    assert body["data"]["action"] == "move_to_sprint"


async def test_complete_sprint_not_active(client):
    """POST /complete on a non-ACTIVE sprint returns success=False, statusCode 422."""
    ac, db = client

    db.sprints.find_one.return_value = fresh_sprint(status="PLANNED")

    resp = await ac.post(
        f"{_DETAIL_URL}/complete",
        json={"action": "move_to_backlog"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 422
    assert "active" in body["message"].lower()


async def test_complete_sprint_not_found(client):
    """POST /complete for a missing sprint returns success=False, statusCode 422."""
    ac, db = client

    db.sprints.find_one.return_value = None

    resp = await ac.post(
        f"/api/v1/sprints/{ObjectId()}/complete",
        json={"action": "move_to_backlog"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 422


# ══════════════════════════════════════════════════════════════════════════
# DELETE
# ══════════════════════════════════════════════════════════════════════════

async def test_delete_sprint_soft_deletes(client):
    """DELETE /sprints/{id} sets isDeleted=True via a $set update."""
    ac, db = client

    db.sprints.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.delete(_DETAIL_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True

    call_args = db.sprints.update_one.call_args
    update_op = call_args[0][1]
    assert update_op["$set"]["isDeleted"] is True


# ══════════════════════════════════════════════════════════════════════════
# STATUS-AGNOSTIC EDIT & DELETE + AUDIT LOG VERIFICATION
# ══════════════════════════════════════════════════════════════════════════

async def test_update_active_sprint(client):
    """PATCH /sprints/{id} allows updating details of an ACTIVE sprint and creates audit log."""
    ac, db = client

    db.sprints.update_one.return_value = MagicMock(matched_count=1)
    db.sprints.find_one.return_value = fresh_sprint(status="ACTIVE", name="Updated Active Sprint")

    resp = await ac.patch(_DETAIL_URL, json={"name": "Updated Active Sprint"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ACTIVE"
    assert body["data"]["name"] == "Updated Active Sprint"

    # Verify audit log write was called for UPDATE
    db.audit_logs.insert_one.assert_called_once()
    audit_call = db.audit_logs.insert_one.call_args[0][0]
    assert audit_call["action"] == "UPDATE"
    assert audit_call["entityType"] == "Sprint"
    assert audit_call["entityId"] == SPRINT_ID
    assert audit_call["changes"]["name"] == "Updated Active Sprint"


async def test_update_completed_sprint(client):
    """PATCH /sprints/{id} allows updating details of a COMPLETED sprint and creates audit log."""
    ac, db = client

    db.sprints.update_one.return_value = MagicMock(matched_count=1)
    db.sprints.find_one.return_value = fresh_sprint(status="COMPLETED", name="Updated Completed Sprint")

    resp = await ac.patch(_DETAIL_URL, json={"name": "Updated Completed Sprint"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["status"] == "COMPLETED"
    assert body["data"]["name"] == "Updated Completed Sprint"

    # Verify audit log write was called for UPDATE
    db.audit_logs.insert_one.assert_called_once()
    audit_call = db.audit_logs.insert_one.call_args[0][0]
    assert audit_call["action"] == "UPDATE"
    assert audit_call["entityType"] == "Sprint"
    assert audit_call["entityId"] == SPRINT_ID


async def test_delete_active_sprint(client):
    """DELETE /sprints/{id} allows soft-deleting an ACTIVE sprint and creates audit log."""
    ac, db = client

    db.sprints.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.delete(_DETAIL_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True

    call_args = db.sprints.update_one.call_args
    update_op = call_args[0][1]
    assert update_op["$set"]["isDeleted"] is True

    # Verify audit log write was called for DELETE
    db.audit_logs.insert_one.assert_called_once()
    audit_call = db.audit_logs.insert_one.call_args[0][0]
    assert audit_call["action"] == "DELETE"
    assert audit_call["entityType"] == "Sprint"
    assert audit_call["entityId"] == SPRINT_ID
    assert audit_call["changes"]["isDeleted"] is True


async def test_delete_completed_sprint(client):
    """DELETE /sprints/{id} allows soft-deleting a COMPLETED sprint and creates audit log."""
    ac, db = client

    db.sprints.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.delete(_DETAIL_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True

    call_args = db.sprints.update_one.call_args
    update_op = call_args[0][1]
    assert update_op["$set"]["isDeleted"] is True

    # Verify audit log write was called for DELETE
    db.audit_logs.insert_one.assert_called_once()
    audit_call = db.audit_logs.insert_one.call_args[0][0]
    assert audit_call["action"] == "DELETE"
    assert audit_call["entityType"] == "Sprint"
    assert audit_call["entityId"] == SPRINT_ID


async def test_complete_sprint_writes_audit_log(client):
    """POST /sprints/{id}/complete writes an audit log when sprint is completed."""
    ac, db = client

    db.sprints.find_one.side_effect = [
        fresh_sprint(status="ACTIVE"),
        fresh_sprint(status="COMPLETED"),
    ]
    db.issues.find.return_value = make_cursor([])
    db.sprints.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.post(
        f"{_DETAIL_URL}/complete",
        json={"action": "move_to_backlog"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["sprint"]["status"] == "COMPLETED"

    # Verify audit log write was called for UPDATE with {"status": "COMPLETED"}
    db.audit_logs.insert_one.assert_called_once()
    audit_call = db.audit_logs.insert_one.call_args[0][0]
    assert audit_call["action"] == "UPDATE"
    assert audit_call["entityType"] == "Sprint"
    assert audit_call["entityId"] == SPRINT_ID
    assert audit_call["changes"]["status"] == "COMPLETED"

