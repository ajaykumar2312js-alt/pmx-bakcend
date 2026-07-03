"""
Dashboard module — GET /projects/{project_id}/dashboard tests (10 tests).

The dashboard handler calls, in order:
  1. db.issues.aggregate  → grouped type/status/priority counts
  2. db.issues.find       → raw EPIC docs
  3. db.issues.aggregate  → per-epic completion (only when active epics exist)
  4. db.users.find        → owner docs (only when owner_ids non-empty)
  5. db.backlog_items.count_documents → unassigned count

All responses are HTTP 200 with a body-level statusCode.
"""

import pytest
from bson import ObjectId
from unittest.mock import AsyncMock

from tests.conftest import (
    PROJECT_ID, EPIC_OID, USER_OID,
    fresh_epic, fresh_user,
    make_agg_cursor, make_cursor,
)

_URL = f"/api/v1/projects/{PROJECT_ID}/dashboard"

# ── convenience: quickly assert all numeric keys are zero ──────────────────

def _assert_all_zeros(data: dict):
    for key in ("totalEpics", "activeEpics", "totalStories", "totalTasks",
                "totalBugs", "openBugs", "criticalBugs", "unassignedBacklog"):
        assert data[key] == 0, f"{key} expected 0, got {data[key]}"
    wd = data["workDistribution"]
    assert wd == {"todo": 0, "inProgress": 0, "done": 0}
    assert data["epicProgress"] == []


# ══════════════════════════════════════════════════════════════════════════
# 1. EMPTY PROJECT
# ══════════════════════════════════════════════════════════════════════════

async def test_dashboard_empty_project(client):
    """All metrics are zero when a project has no issues, epics, or backlog."""
    ac, db = client

    db.issues.aggregate.side_effect = [make_agg_cursor([])]
    db.issues.find.return_value = make_cursor([])
    db.backlog_items.count_documents.return_value = 0

    resp = await ac.get(_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    _assert_all_zeros(body["data"])


# ══════════════════════════════════════════════════════════════════════════
# 2. STORY COUNT
# ══════════════════════════════════════════════════════════════════════════

async def test_dashboard_story_count(client):
    """totalStories sums all STORY rows regardless of status."""
    ac, db = client

    groups = [
        {"_id": {"type": "STORY", "status": "To Do",     "priority": "MEDIUM"}, "count": 3},
        {"_id": {"type": "STORY", "status": "In Progress","priority": "HIGH"},   "count": 2},
    ]
    db.issues.aggregate.side_effect = [make_agg_cursor(groups)]
    db.issues.find.return_value = make_cursor([])
    db.backlog_items.count_documents.return_value = 0

    resp = await ac.get(_URL)

    data = resp.json()["data"]
    assert data["totalStories"] == 5
    assert data["totalTasks"] == 0
    assert data["totalBugs"] == 0


# ══════════════════════════════════════════════════════════════════════════
# 3. TASK COUNT
# ══════════════════════════════════════════════════════════════════════════

async def test_dashboard_task_count(client):
    """totalTasks accumulates all TASK rows."""
    ac, db = client

    groups = [
        {"_id": {"type": "TASK", "status": "Done",     "priority": "LOW"},    "count": 4},
        {"_id": {"type": "TASK", "status": "To Do",    "priority": "MEDIUM"}, "count": 6},
    ]
    db.issues.aggregate.side_effect = [make_agg_cursor(groups)]
    db.issues.find.return_value = make_cursor([])
    db.backlog_items.count_documents.return_value = 0

    resp = await ac.get(_URL)

    data = resp.json()["data"]
    assert data["totalTasks"] == 10
    assert data["totalStories"] == 0


# ══════════════════════════════════════════════════════════════════════════
# 4. BUG COUNTS (totalBugs + openBugs)
# ══════════════════════════════════════════════════════════════════════════

async def test_dashboard_bug_counts(client):
    """totalBugs counts all bugs; openBugs excludes Done bugs."""
    ac, db = client

    groups = [
        {"_id": {"type": "BUG", "status": "To Do",     "priority": "LOW"},    "count": 5},
        {"_id": {"type": "BUG", "status": "In Progress","priority": "MEDIUM"}, "count": 3},
        {"_id": {"type": "BUG", "status": "Done",       "priority": "HIGH"},   "count": 2},
    ]
    db.issues.aggregate.side_effect = [make_agg_cursor(groups)]
    db.issues.find.return_value = make_cursor([])
    db.backlog_items.count_documents.return_value = 0

    resp = await ac.get(_URL)

    data = resp.json()["data"]
    assert data["totalBugs"] == 10
    assert data["openBugs"] == 8    # 5 + 3 (not the 2 Done bugs)


# ══════════════════════════════════════════════════════════════════════════
# 5. CRITICAL BUGS
# ══════════════════════════════════════════════════════════════════════════

async def test_dashboard_critical_bugs(client):
    """criticalBugs counts only open BUGs with priority CRITICAL or HIGH."""
    ac, db = client

    groups = [
        {"_id": {"type": "BUG", "status": "To Do",     "priority": "CRITICAL"}, "count": 2},
        {"_id": {"type": "BUG", "status": "In Progress","priority": "HIGH"},     "count": 3},
        {"_id": {"type": "BUG", "status": "To Do",     "priority": "MEDIUM"},   "count": 4},  # not critical
        {"_id": {"type": "BUG", "status": "Done",       "priority": "CRITICAL"}, "count": 1},  # done; excluded
    ]
    db.issues.aggregate.side_effect = [make_agg_cursor(groups)]
    db.issues.find.return_value = make_cursor([])
    db.backlog_items.count_documents.return_value = 0

    resp = await ac.get(_URL)

    data = resp.json()["data"]
    assert data["criticalBugs"] == 5   # 2 CRITICAL + 3 HIGH (both open)


# ══════════════════════════════════════════════════════════════════════════
# 6. WORK DISTRIBUTION
# ══════════════════════════════════════════════════════════════════════════

async def test_dashboard_work_distribution(client):
    """workDistribution buckets issues into todo / inProgress / done across all types."""
    ac, db = client

    groups = [
        {"_id": {"type": "STORY", "status": "To Do",     "priority": None}, "count": 4},
        {"_id": {"type": "TASK",  "status": "In Progress","priority": None}, "count": 3},
        {"_id": {"type": "TASK",  "status": "In Review",  "priority": None}, "count": 2},
        {"_id": {"type": "BUG",   "status": "Done",        "priority": None}, "count": 5},
    ]
    db.issues.aggregate.side_effect = [make_agg_cursor(groups)]
    db.issues.find.return_value = make_cursor([])
    db.backlog_items.count_documents.return_value = 0

    resp = await ac.get(_URL)

    wd = resp.json()["data"]["workDistribution"]
    assert wd["todo"] == 4
    assert wd["inProgress"] == 5   # 3 In Progress + 2 In Review
    assert wd["done"] == 5


# ══════════════════════════════════════════════════════════════════════════
# 7. TOTAL AND ACTIVE EPICS
# ══════════════════════════════════════════════════════════════════════════

async def test_dashboard_total_and_active_epics(client):
    """totalEpics = all epics; activeEpics = those whose status != 'Done'."""
    ac, db = client

    epics = [
        fresh_epic(status="To Do"),
        fresh_epic(_id=ObjectId(), status="In Progress"),
        fresh_epic(_id=ObjectId(), status="Done"),
    ]
    db.issues.aggregate.side_effect = [
        make_agg_cursor([]),   # step 1: no stories/tasks/bugs
        make_agg_cursor([]),   # step 3: completion (active epics exist → called)
    ]
    db.issues.find.return_value = make_cursor(epics)
    db.backlog_items.count_documents.return_value = 0

    resp = await ac.get(_URL)

    data = resp.json()["data"]
    assert data["totalEpics"] == 3
    assert data["activeEpics"] == 2   # "To Do" + "In Progress"
    assert len(data["epicProgress"]) == 2


# ══════════════════════════════════════════════════════════════════════════
# 8. EPIC COMPLETION PERCENTAGE
# ══════════════════════════════════════════════════════════════════════════

async def test_dashboard_epic_completion(client):
    """epicProgress entries include a completionPercentage computed from children."""
    ac, db = client

    epic_doc = fresh_epic(status="In Progress")   # active → triggers completion pipeline

    db.issues.aggregate.side_effect = [
        make_agg_cursor([]),   # step 1
        make_agg_cursor([{"_id": EPIC_OID, "total": 10, "done_count": 4}]),  # step 3
    ]
    db.issues.find.return_value = make_cursor([epic_doc])
    db.backlog_items.count_documents.return_value = 0

    resp = await ac.get(_URL)

    progress = resp.json()["data"]["epicProgress"]
    assert len(progress) == 1
    assert progress[0]["completionPercentage"] == 40.0   # 4/10 * 100


# ══════════════════════════════════════════════════════════════════════════
# 9. EPIC OWNER POPULATED
# ══════════════════════════════════════════════════════════════════════════

async def test_dashboard_owner_populated(client):
    """epicProgress entries include an owner object when ownerId is set."""
    ac, db = client

    epic_doc = fresh_epic(status="To Do", ownerId=USER_OID)

    db.issues.aggregate.side_effect = [
        make_agg_cursor([]),
        make_agg_cursor([]),   # completion pipeline; empty → 0%
    ]
    db.issues.find.return_value = make_cursor([epic_doc])
    # Batch owner fetch for dashboard uses users.find().to_list()
    db.users.find.return_value = make_cursor([fresh_user()])
    db.backlog_items.count_documents.return_value = 0

    resp = await ac.get(_URL)

    progress = resp.json()["data"]["epicProgress"]
    assert len(progress) == 1
    owner = progress[0].get("owner")
    assert owner is not None
    assert owner["firstName"] == "Alice"
    assert owner["lastName"] == "Smith"


# ══════════════════════════════════════════════════════════════════════════
# 10. UNASSIGNED BACKLOG
# ══════════════════════════════════════════════════════════════════════════

async def test_dashboard_unassigned_backlog(client):
    """unassignedBacklog reflects the count from backlog_items.count_documents."""
    ac, db = client

    db.issues.aggregate.side_effect = [make_agg_cursor([])]
    db.issues.find.return_value = make_cursor([])
    db.backlog_items.count_documents.return_value = 7

    resp = await ac.get(_URL)

    assert resp.json()["data"]["unassignedBacklog"] == 7
