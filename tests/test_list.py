"""
List view module — sprint candidates, sprint assignment, bulk operations (12 tests).

The frontend "list" view is powered by these issue_routes endpoints (all /api/v1):
  GET    /projects/{project_id}/sprint-candidates   → unassigned STORY/TASK/BUG
  PATCH  /issues/{issue_id}/sprint                  → assign/unassign sprint
  PATCH  /projects/{project_id}/issues/bulk         → bulk update priority/status/sprint
  DELETE /projects/{project_id}/issues/bulk         → bulk soft-delete

Plus the filtered list endpoints already tested in test_stories/tasks/bugs:
  GET    /projects/{project_id}/stories?status=Done
  GET    /projects/{project_id}/tasks?assigneeId=...
  GET    /projects/{project_id}/bugs?sprintId=...

Service mock patterns:
  get_sprint_candidates → issues.find().sort().to_list()          [make_cursor]
  assign_issue_to_sprint → issues.update_one + issues.find_one
  bulk_update_issues    → issues.update_many; returns {updatedCount}
  bulk_delete_issues    → issues.update_many; returns {deletedCount}
"""

import pytest
from bson import ObjectId
from unittest.mock import MagicMock

from tests.conftest import (
    PROJECT_ID, SPRINT_ID, SPRINT_OID,
    STORY_ID, STORY_OID, TASK_OID, BUG_OID, USER_ID, USER_OID,
    fresh_story, fresh_task, fresh_bug, make_cursor,
)

_CANDIDATES_URL  = f"/api/v1/projects/{PROJECT_ID}/sprint-candidates"
_ASSIGN_URL      = f"/api/v1/issues/{STORY_ID}/sprint"
_BULK_UPDATE_URL = f"/api/v1/projects/{PROJECT_ID}/issues/bulk"
_BULK_DELETE_URL = f"/api/v1/projects/{PROJECT_ID}/issues/bulk"
_STORIES_URL     = f"/api/v1/projects/{PROJECT_ID}/stories"
_TASKS_URL       = f"/api/v1/projects/{PROJECT_ID}/tasks"
_BUGS_URL        = f"/api/v1/projects/{PROJECT_ID}/bugs"


# ══════════════════════════════════════════════════════════════════════════
# SPRINT CANDIDATES
# ══════════════════════════════════════════════════════════════════════════

async def test_sprint_candidates_empty(client):
    """GET /sprint-candidates returns an empty list when all issues are assigned."""
    ac, db = client

    db.issues.find.return_value = make_cursor([])

    resp = await ac.get(_CANDIDATES_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"] == []


async def test_sprint_candidates_returns_unassigned(client):
    """GET /sprint-candidates returns only issues without a sprintId."""
    ac, db = client

    # Both stories have no sprintId (default in fresh_story)
    s1 = fresh_story(title="Unassigned Story 1")
    s2 = fresh_story(_id=ObjectId(), title="Unassigned Story 2")
    db.issues.find.return_value = make_cursor([s1, s2])

    resp = await ac.get(_CANDIDATES_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 2
    # All returned items must have no sprintId (None or absent)
    for item in body["data"]:
        assert item.get("sprintId") is None


async def test_sprint_candidates_mixed_types(client):
    """GET /sprint-candidates includes STORY, TASK, and BUG issues."""
    ac, db = client

    db.issues.find.return_value = make_cursor([
        fresh_story(), fresh_task(), fresh_bug(),
    ])

    resp = await ac.get(_CANDIDATES_URL)

    body = resp.json()
    types = {i["type"] for i in body["data"]}
    assert types == {"STORY", "TASK", "BUG"}


# ══════════════════════════════════════════════════════════════════════════
# ASSIGN ISSUE TO SPRINT
# ══════════════════════════════════════════════════════════════════════════

async def test_assign_issue_to_sprint(client):
    """PATCH /issues/{id}/sprint with sprintId stores and returns the new sprintId."""
    ac, db = client

    db.issues.update_one.return_value = MagicMock(matched_count=1)
    db.issues.find_one.return_value = fresh_story(sprintId=SPRINT_OID)

    resp = await ac.patch(_ASSIGN_URL, json={"sprintId": SPRINT_ID})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["sprintId"] == SPRINT_ID


async def test_unassign_issue_from_sprint(client):
    """PATCH /issues/{id}/sprint with sprintId=null clears the sprint assignment."""
    ac, db = client

    db.issues.update_one.return_value = MagicMock(matched_count=1)
    db.issues.find_one.return_value = fresh_story(sprintId=None)

    resp = await ac.patch(_ASSIGN_URL, json={"sprintId": None})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"].get("sprintId") is None

    # Verify sprintId was set to None in the DB call
    update_op = db.issues.update_one.call_args[0][1]
    assert update_op["$set"]["sprintId"] is None


async def test_assign_sprint_with_assignee(client):
    """PATCH /issues/{id}/sprint can set both sprintId and assigneeId atomically."""
    ac, db = client

    db.issues.update_one.return_value = MagicMock(matched_count=1)
    db.issues.find_one.return_value = fresh_story(sprintId=SPRINT_OID, assigneeId=USER_OID)

    resp = await ac.patch(_ASSIGN_URL, json={"sprintId": SPRINT_ID, "assigneeId": USER_ID})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["sprintId"] == SPRINT_ID
    assert body["data"]["assigneeId"] == USER_ID


# ══════════════════════════════════════════════════════════════════════════
# BULK UPDATE
# ══════════════════════════════════════════════════════════════════════════

async def test_bulk_update_priority(client):
    """PATCH /issues/bulk with priority updates all matched issues."""
    ac, db = client

    db.issues.update_many.return_value = MagicMock(modified_count=3)

    resp = await ac.patch(
        _BULK_UPDATE_URL,
        json={"itemIds": [str(STORY_OID), str(TASK_OID), str(BUG_OID)], "priority": "HIGH"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["updatedCount"] == 3


async def test_bulk_update_status(client):
    """PATCH /issues/bulk with status updates all matched issues."""
    ac, db = client

    db.issues.update_many.return_value = MagicMock(modified_count=2)

    resp = await ac.patch(
        _BULK_UPDATE_URL,
        json={"itemIds": [str(STORY_OID), str(TASK_OID)], "status": "Done"},
    )

    assert resp.status_code == 200
    assert resp.json()["data"]["updatedCount"] == 2


async def test_bulk_update_empty_update_fields_returns_zero(client):
    """PATCH /issues/bulk with no priority/status/sprintId/assigneeId → updatedCount=0."""
    ac, db = client

    resp = await ac.patch(
        _BULK_UPDATE_URL,
        json={"itemIds": [str(STORY_OID)]},   # no update fields
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["updatedCount"] == 0
    # update_many must NOT be called when there is nothing to update
    db.issues.update_many.assert_not_called()


async def test_bulk_update_sprint_assignment(client):
    """PATCH /issues/bulk with sprintId reassigns all listed issues to that sprint."""
    ac, db = client

    db.issues.update_many.return_value = MagicMock(modified_count=2)

    resp = await ac.patch(
        _BULK_UPDATE_URL,
        json={"itemIds": [str(STORY_OID), str(TASK_OID)], "sprintId": SPRINT_ID},
    )

    assert resp.status_code == 200
    assert resp.json()["data"]["updatedCount"] == 2

    # Confirm DB update contained the sprintId as ObjectId
    update_op = db.issues.update_many.call_args[0][1]
    assert "sprintId" in update_op["$set"]


# ══════════════════════════════════════════════════════════════════════════
# BULK DELETE
# ══════════════════════════════════════════════════════════════════════════

async def test_bulk_delete_issues(client):
    """DELETE /issues/bulk soft-deletes all matched issues and returns deletedCount."""
    ac, db = client

    db.issues.update_many.return_value = MagicMock(modified_count=2)

    resp = await ac.request(
        "DELETE",
        _BULK_DELETE_URL,
        json={"itemIds": [str(STORY_OID), str(BUG_OID)]},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["deletedCount"] == 2

    # Confirm isDeleted=True was set
    update_op = db.issues.update_many.call_args[0][1]
    assert update_op["$set"]["isDeleted"] is True


# ══════════════════════════════════════════════════════════════════════════
# FILTERED LIST ENDPOINTS (list view filters)
# ══════════════════════════════════════════════════════════════════════════

async def test_list_view_stories_by_status(client):
    """GET /stories?status=Done returns only Done stories for the list view."""
    ac, db = client

    db.issues.find.return_value = make_cursor([fresh_story(status="Done")])

    resp = await ac.get(_STORIES_URL, params={"status": "Done"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert all(i["status"] == "Done" for i in body["data"])


async def test_list_view_tasks_by_assignee(client):
    """GET /tasks?assigneeId=... returns only tasks assigned to that user."""
    ac, db = client

    db.issues.find.return_value = make_cursor([fresh_task(assigneeId=USER_OID)])

    resp = await ac.get(_TASKS_URL, params={"assigneeId": USER_ID})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"][0]["assigneeId"] == USER_ID


async def test_list_view_bugs_by_sprint(client):
    """GET /bugs?sprintId=... returns only bugs in that sprint."""
    ac, db = client

    db.issues.find.return_value = make_cursor([fresh_bug(sprintId=SPRINT_OID)])

    resp = await ac.get(_BUGS_URL, params={"sprintId": SPRINT_ID})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"][0]["sprintId"] == SPRINT_ID
