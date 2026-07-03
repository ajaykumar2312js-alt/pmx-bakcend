"""
Kanban board module — GET /sprints/{sprint_id}/issues tests (10 tests).

The Kanban board view is served exclusively by:
  GET /api/v1/sprints/{sprint_id}/issues

Response shape:
  {
    "success": true,
    "data": {
      "issues": [...],
      "summary": {
        "total": N,
        "incomplete": N,
        "byType": {"STORY": N, "TASK": N, "BUG": N, "SUBTASK": N, "EPIC": N}
      }
    }
  }

Service logic:
  1. db.sprints.find_one — confirm sprint exists (404 if not)
  2. db.issues.find({sprintId: ..., isDeleted: false}).to_list(500)
  3. format_issue applied to each doc (pops _id → adds id)
  4. summary.incomplete = issues whose status NOT in {"Done", "Closed"}
  5. summary.byType counts each issue's type

Mock patterns:
  - db.sprints.find_one.return_value  = fresh_sprint()
  - db.issues.find.return_value       = make_cursor([...issue docs...])
  Each issue doc must contain "_id" (ObjectId) as format_issue pops it.
"""

import pytest
from bson import ObjectId
from unittest.mock import MagicMock

from tests.conftest import (
    PROJECT_ID, SPRINT_ID, SPRINT_OID,
    STORY_OID, TASK_OID, BUG_OID,
    fresh_sprint, fresh_story, fresh_task, fresh_bug,
    make_cursor,
)

_BOARD_URL = f"/api/v1/sprints/{SPRINT_ID}/issues"


# ══════════════════════════════════════════════════════════════════════════
# RESPONSE STRUCTURE
# ══════════════════════════════════════════════════════════════════════════

async def test_kanban_response_structure(client):
    """Response has top-level 'issues' list and 'summary' dict."""
    ac, db = client

    db.sprints.find_one.return_value = fresh_sprint()
    db.issues.find.return_value = make_cursor([])

    resp = await ac.get(_BOARD_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    data = body["data"]
    assert "issues" in data
    assert "summary" in data
    assert "total" in data["summary"]
    assert "incomplete" in data["summary"]
    assert "byType" in data["summary"]


# ══════════════════════════════════════════════════════════════════════════
# EMPTY SPRINT
# ══════════════════════════════════════════════════════════════════════════

async def test_kanban_empty_sprint(client):
    """Sprint with no issues returns empty issues list and all-zero summary."""
    ac, db = client

    db.sprints.find_one.return_value = fresh_sprint()
    db.issues.find.return_value = make_cursor([])

    resp = await ac.get(_BOARD_URL)

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["issues"] == []
    assert data["summary"]["total"] == 0
    assert data["summary"]["incomplete"] == 0
    assert data["summary"]["byType"] == {
        "STORY": 0, "TASK": 0, "BUG": 0, "SUBTASK": 0, "EPIC": 0
    }


# ══════════════════════════════════════════════════════════════════════════
# TYPE COUNTS
# ══════════════════════════════════════════════════════════════════════════

async def test_kanban_type_counts(client):
    """summary.byType counts each issue type correctly."""
    ac, db = client

    issues = [
        fresh_story(status="To Do"),
        fresh_story(_id=ObjectId(), status="In Progress"),
        fresh_task(status="To Do"),
        fresh_bug(status="In Review"),
    ]
    db.sprints.find_one.return_value = fresh_sprint()
    db.issues.find.return_value = make_cursor(issues)

    resp = await ac.get(_BOARD_URL)

    summary = resp.json()["data"]["summary"]
    assert summary["total"] == 4
    assert summary["byType"]["STORY"] == 2
    assert summary["byType"]["TASK"] == 1
    assert summary["byType"]["BUG"] == 1
    assert summary["byType"]["SUBTASK"] == 0


# ══════════════════════════════════════════════════════════════════════════
# INCOMPLETE COUNT
# ══════════════════════════════════════════════════════════════════════════

async def test_kanban_incomplete_excludes_done(client):
    """summary.incomplete excludes issues whose status is 'Done' or 'Closed'."""
    ac, db = client

    issues = [
        fresh_story(status="To Do"),
        fresh_story(_id=ObjectId(), status="In Progress"),
        fresh_task(status="Done"),       # terminal — not incomplete
        fresh_bug(status="Closed"),      # terminal — not incomplete
    ]
    db.sprints.find_one.return_value = fresh_sprint()
    db.issues.find.return_value = make_cursor(issues)

    resp = await ac.get(_BOARD_URL)

    summary = resp.json()["data"]["summary"]
    assert summary["total"] == 4
    assert summary["incomplete"] == 2   # only To Do + In Progress


async def test_kanban_all_done_no_incomplete(client):
    """When every issue is Done, incomplete is 0 while total is non-zero."""
    ac, db = client

    issues = [
        fresh_story(status="Done"),
        fresh_task(_id=ObjectId(), status="Done"),
    ]
    db.sprints.find_one.return_value = fresh_sprint()
    db.issues.find.return_value = make_cursor(issues)

    resp = await ac.get(_BOARD_URL)

    summary = resp.json()["data"]["summary"]
    assert summary["total"] == 2
    assert summary["incomplete"] == 0


# ══════════════════════════════════════════════════════════════════════════
# ISSUE IDs FORMATTED
# ══════════════════════════════════════════════════════════════════════════

async def test_kanban_issues_have_string_ids(client):
    """format_issue is applied: each issue in the list has a string 'id', no '_id'."""
    ac, db = client

    db.sprints.find_one.return_value = fresh_sprint()
    db.issues.find.return_value = make_cursor([fresh_story()])

    resp = await ac.get(_BOARD_URL)

    issue = resp.json()["data"]["issues"][0]
    assert "id" in issue
    assert "_id" not in issue
    assert isinstance(issue["id"], str)


# ══════════════════════════════════════════════════════════════════════════
# MIXED STATUSES
# ══════════════════════════════════════════════════════════════════════════

async def test_kanban_mixed_statuses(client):
    """Issues across all four Kanban statuses are all present in the response."""
    ac, db = client

    issues = [
        fresh_story(status="To Do"),
        fresh_story(_id=ObjectId(), status="In Progress"),
        fresh_task(_id=ObjectId(), status="In Review"),
        fresh_bug(_id=ObjectId(), status="Done"),
    ]
    db.sprints.find_one.return_value = fresh_sprint()
    db.issues.find.return_value = make_cursor(issues)

    resp = await ac.get(_BOARD_URL)

    data = resp.json()["data"]
    statuses = {i["status"] for i in data["issues"]}
    assert statuses == {"To Do", "In Progress", "In Review", "Done"}
    assert data["summary"]["total"] == 4
    assert data["summary"]["incomplete"] == 3   # Done excluded


# ══════════════════════════════════════════════════════════════════════════
# SUBTASK IN BYTYPE
# ══════════════════════════════════════════════════════════════════════════

async def test_kanban_subtask_counted_in_bytype(client):
    """SUBTASK type is tracked separately in byType (not lumped with STORY/TASK)."""
    ac, db = client

    subtask_doc = {
        "_id": ObjectId(),
        "type": "SUBTASK",
        "status": "To Do",
        "projectId": None,
        "title": "Sub item",
        "isDeleted": False,
    }
    db.sprints.find_one.return_value = fresh_sprint()
    db.issues.find.return_value = make_cursor([fresh_story(), subtask_doc])

    resp = await ac.get(_BOARD_URL)

    summary = resp.json()["data"]["summary"]
    assert summary["byType"]["SUBTASK"] == 1
    assert summary["byType"]["STORY"] == 1


# ══════════════════════════════════════════════════════════════════════════
# SPRINT NOT FOUND
# ══════════════════════════════════════════════════════════════════════════

async def test_kanban_sprint_not_found(client):
    """GET /sprints/{id}/issues for a missing sprint returns success=False, statusCode 404."""
    ac, db = client

    db.sprints.find_one.return_value = None

    resp = await ac.get(f"/api/v1/sprints/{ObjectId()}/issues")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 404
    assert "not found" in body["message"].lower()


# ══════════════════════════════════════════════════════════════════════════
# TOTAL MATCHES ISSUE COUNT
# ══════════════════════════════════════════════════════════════════════════

async def test_kanban_total_matches_issue_list_length(client):
    """summary.total equals len(data.issues) — the two are always consistent."""
    ac, db = client

    issues = [
        fresh_story(status="To Do"),
        fresh_task(_id=ObjectId(), status="In Progress"),
        fresh_bug(_id=ObjectId(), status="Done"),
    ]
    db.sprints.find_one.return_value = fresh_sprint()
    db.issues.find.return_value = make_cursor(issues)

    resp = await ac.get(_BOARD_URL)

    data = resp.json()["data"]
    assert data["summary"]["total"] == len(data["issues"])
