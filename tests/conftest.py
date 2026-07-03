"""
Shared fixtures for PMX backend tests.

Strategy
--------
All MongoDB I/O is intercepted by setting ``app.database.db_config.db``
to an in-memory MagicMock before each test, so no real MongoDB instance
is required.  The FastAPI lifespan hooks (connect / index creation) are
patched to no-ops.  Every test receives a fresh ``mock_db`` and an
``AsyncClient`` bound to the ASGI app.

Response format
---------------
All route handlers return plain dicts via ``success_response`` /
``error_response`` helpers.  FastAPI serialises these as HTTP 200 JSON
regardless of the ``statusCode`` inside the body.  Tests therefore check:
  • ``resp.status_code == 200``  (or 422 for Pydantic validation errors)
  • ``resp.json()["success"]``   (True / False)
  • ``resp.json()["statusCode"]`` when asserting logical status codes
"""

import os

# Must be set BEFORE any app module is imported so pydantic-settings
# can initialise Settings() without a real .env file.
os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017/pmx_test")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key")

import copy
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient

from app.database import db_config
from app.main import app

# ── Stable test IDs ────────────────────────────────────────────────────────

PROJECT_OID = ObjectId()
PROJECT_ID  = str(PROJECT_OID)
EPIC_OID    = ObjectId()
EPIC_ID     = str(EPIC_OID)
USER_OID    = ObjectId()
USER_ID     = str(USER_OID)
STORY_OID   = ObjectId()
STORY_ID    = str(STORY_OID)
TASK_OID    = ObjectId()
TASK_ID     = str(TASK_OID)
BUG_OID     = ObjectId()
BUG_ID      = str(BUG_OID)
SPRINT_OID  = ObjectId()
SPRINT_ID   = str(SPRINT_OID)
NOW         = datetime(2025, 6, 1, 10, 0, 0, tzinfo=timezone.utc)

# ── Cursor helpers ─────────────────────────────────────────────────────────


def make_cursor(data: list):
    """Motor ``find()`` cursor: supports ``.sort(...).to_list(...)``."""
    cur = MagicMock()
    cur.sort.return_value = cur
    cur.to_list = AsyncMock(return_value=data)
    return cur


def make_agg_cursor(data: list):
    """Motor ``aggregate()`` cursor: supports ``.to_list(...)``."""
    cur = MagicMock()
    cur.to_list = AsyncMock(return_value=data)
    return cur


# ── Document factories (return a fresh dict every call) ───────────────────


def fresh_project(**overrides):
    """Post-aggregation project document (po/team already joined)."""
    return {
        "_id": PROJECT_OID,
        "name": "Alpha Project",
        "key": "ALPHA",
        "description": "Test desc",
        "status": "Active",
        "workflowStatuses": [],
        "poId": None,
        "teamIds": [],
        "po": None,
        "team": [],
        "createdAt": NOW,
        "updatedAt": NOW,
        "isDeleted": False,
        "_seq": {"issue": 0, "bug": 0},
        **overrides,
    }


def fresh_epic(**overrides):
    """Raw epic document as stored in ``issues`` collection."""
    return {
        "_id": EPIC_OID,
        "type": "EPIC",
        "projectId": PROJECT_OID,
        "name": "Alpha Epic",
        "description": None,
        "ownerId": None,
        "status": "To Do",
        "targetRelease": None,
        "createdAt": NOW,
        "updatedAt": NOW,
        "isDeleted": False,
        **overrides,
    }


def fresh_user(**overrides):
    return {
        "_id": USER_OID,
        "firstName": "Alice",
        "lastName": "Smith",
        "email": "alice@example.com",
        "avatarUrl": None,
        **overrides,
    }


def fresh_sprint(**overrides):
    """Raw sprint document as stored in the ``sprints`` collection."""
    return {
        "_id": SPRINT_OID,
        "projectId": PROJECT_OID,
        "name": "Sprint 1",
        "goal": None,
        "status": "PLANNED",
        "startDate": None,
        "endDate": None,
        "assigneeId": None,
        "priority": None,
        "teamCapacity": None,
        "createdAt": NOW,
        "updatedAt": NOW,
        "isDeleted": False,
        **overrides,
    }


def fresh_story(**overrides):
    """Raw STORY document as stored in the ``issues`` collection."""
    return {
        "_id": STORY_OID,
        "type": "STORY",
        "projectId": PROJECT_OID,
        "title": "Alpha Story",
        "description": None,
        "epicId": None,
        "sprintId": None,
        "status": "To Do",
        "priority": "MEDIUM",
        "assigneeId": None,
        "storyPoints": None,
        "asA": None,
        "iWant": None,
        "soThat": None,
        "acceptanceCriteria": [],
        "createdAt": NOW,
        "updatedAt": NOW,
        "isDeleted": False,
        **overrides,
    }


def fresh_task(**overrides):
    """Raw TASK document as stored in the ``issues`` collection."""
    return {
        "_id": TASK_OID,
        "type": "TASK",
        "projectId": PROJECT_OID,
        "title": "Alpha Task",
        "description": None,
        "epicId": None,
        "sprintId": None,
        "status": "To Do",
        "priority": "MEDIUM",
        "assigneeId": None,
        "storyPoints": None,
        "estimatedHours": None,
        "actualHours": None,
        "dueDate": None,
        "createdAt": NOW,
        "updatedAt": NOW,
        "isDeleted": False,
        **overrides,
    }


def fresh_bug(**overrides):
    """Raw BUG document as stored in the ``issues`` collection."""
    return {
        "_id": BUG_OID,
        "type": "BUG",
        "projectId": PROJECT_OID,
        "title": "Alpha Bug",
        "description": None,
        "severity": "MEDIUM",
        "priority": "HIGH",
        "status": "To Do",
        "assigneeId": None,
        "reporterId": None,
        "parentId": None,
        "stepsToReproduce": None,
        "expectedResult": None,
        "actualResult": None,
        "environment": None,
        "browserOs": None,
        "sprintId": None,
        "epicId": None,
        "createdAt": NOW,
        "updatedAt": NOW,
        "isDeleted": False,
        **overrides,
    }


# ── Core fixtures ──────────────────────────────────────────────────────────


@pytest.fixture
def mock_db():
    """
    Returns a fully mocked async MongoDB database.

    Every collection exposes the standard Motor async methods as
    ``AsyncMock`` / ``MagicMock`` objects so service code can call
    them without touching a real database.
    """
    db = MagicMock(name="db")

    for col_name in ("projects", "issues", "users", "backlog_items", "audit_logs", "sprints", "notifications"):
        col = MagicMock(name=col_name)
        col.find_one     = AsyncMock(return_value=None)
        col.insert_one   = AsyncMock(return_value=MagicMock(inserted_id=ObjectId()))
        col.update_one   = AsyncMock(return_value=MagicMock(matched_count=1, modified_count=1))
        col.update_many  = AsyncMock(return_value=MagicMock(modified_count=0))
        col.delete_many  = AsyncMock(return_value=MagicMock(deleted_count=0))
        col.count_documents = AsyncMock(return_value=0)
        col.find      = MagicMock(return_value=make_cursor([]))
        col.aggregate = MagicMock(return_value=make_agg_cursor([]))
        setattr(db, col_name, col)

    return db


@pytest.fixture
async def client(mock_db):
    """
    Yields ``(AsyncClient, mock_db)`` with the FastAPI app wired to the
    mock database and all real-I/O hooks disabled.
    """
    with (
        patch("app.main.connect_to_mongo"),
        patch("app.main.close_mongo_connection"),
        patch("app.models.ensure_all_indexes", new=AsyncMock()),
    ):
        db_config.db = mock_db
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac, mock_db
        db_config.db = None
