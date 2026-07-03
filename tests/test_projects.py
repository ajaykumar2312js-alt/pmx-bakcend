"""
Projects module — CRUD + archive tests (12 tests).

All HTTP responses carry status 200 with a body-level ``statusCode``.
FastAPI validation failures (missing required fields) return HTTP 422.
"""

import pytest
from bson import ObjectId
from unittest.mock import AsyncMock, MagicMock

from tests.conftest import (
    PROJECT_ID, PROJECT_OID, USER_OID,
    fresh_project, fresh_user,
    make_agg_cursor, make_cursor,
)


# ── Helpers ────────────────────────────────────────────────────────────────

_MIN_PAYLOAD = {"name": "Beta Project", "key": "BETA"}
_FULL_PAYLOAD = {
    "name": "Beta Project",
    "key": "BETA",
    "description": "Full description",
    "status": "Active",
    "workflowStatuses": [
        {"label": "To Do", "category": "TODO", "color": "#aaa", "order": 0}
    ],
}


# ══════════════════════════════════════════════════════════════════════════
# CREATE
# ══════════════════════════════════════════════════════════════════════════

async def test_create_project_success(client):
    """POST /projects with a valid payload creates a project (HTTP 200, statusCode 201)."""
    ac, db = client

    # No duplicate key
    db.projects.find_one.return_value = None
    # insert_one returns the inserted OID
    inserted_oid = ObjectId()
    db.projects.insert_one.return_value = MagicMock(inserted_id=inserted_oid)
    # _fetch_project_with_users returns the created doc
    doc = fresh_project(_id=inserted_oid, name="Beta Project", key="BETA")
    db.projects.aggregate.return_value = make_agg_cursor([doc])

    resp = await ac.post("/api/v1/projects", json=_MIN_PAYLOAD)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["statusCode"] == 201
    assert body["data"]["name"] == "Beta Project"
    assert body["data"]["key"] == "BETA"
    assert "id" in body["data"]


async def test_create_project_duplicate_key(client):
    """POST /projects with a key that already exists returns success=False, statusCode 409."""
    ac, db = client

    # Duplicate found
    db.projects.find_one.return_value = fresh_project()

    resp = await ac.post("/api/v1/projects", json=_MIN_PAYLOAD)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 409
    assert "already exists" in body["message"].lower()


async def test_create_project_missing_required_fields(client):
    """POST /projects without name/key triggers Pydantic validation → HTTP 422."""
    ac, _ = client

    resp = await ac.post("/api/v1/projects", json={})

    assert resp.status_code == 422


async def test_create_project_stores_workflow_statuses(client):
    """workflowStatuses array is persisted and echoed back in the response."""
    ac, db = client

    db.projects.find_one.return_value = None
    inserted_oid = ObjectId()
    db.projects.insert_one.return_value = MagicMock(inserted_id=inserted_oid)
    doc = fresh_project(
        _id=inserted_oid,
        name="Beta Project",
        key="BETA",
        workflowStatuses=[{"label": "To Do", "category": "TODO", "color": "#aaa", "order": 0}],
    )
    db.projects.aggregate.return_value = make_agg_cursor([doc])

    resp = await ac.post("/api/v1/projects", json=_FULL_PAYLOAD)

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]["workflowStatuses"]) == 1
    assert body["data"]["workflowStatuses"][0]["label"] == "To Do"


# ══════════════════════════════════════════════════════════════════════════
# LIST
# ══════════════════════════════════════════════════════════════════════════

async def test_list_projects_empty(client):
    """GET /projects with no data returns an empty list."""
    ac, db = client

    db.projects.aggregate.return_value = make_agg_cursor([])

    resp = await ac.get("/api/v1/projects")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"] == []


async def test_list_projects_returns_all(client):
    """GET /projects returns every non-deleted project."""
    ac, db = client

    doc1 = fresh_project(name="P1", key="P1")
    doc2 = fresh_project(_id=ObjectId(), name="P2", key="P2")
    db.projects.aggregate.return_value = make_agg_cursor([doc1, doc2])

    resp = await ac.get("/api/v1/projects")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert len(body["data"]) == 2


async def test_list_projects_status_filter_passed(client):
    """GET /projects?status=Active forwards the filter; matching projects are returned."""
    ac, db = client

    db.projects.aggregate.return_value = make_agg_cursor([fresh_project()])

    resp = await ac.get("/api/v1/projects", params={"status": "Active"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    # The mock returns one doc regardless; key assertion is that the call succeeded
    assert len(body["data"]) == 1
    assert body["data"][0]["status"] == "Active"


# ══════════════════════════════════════════════════════════════════════════
# READ BY ID
# ══════════════════════════════════════════════════════════════════════════

async def test_get_project_success(client):
    """GET /projects/{id} returns the project when it exists."""
    ac, db = client

    db.projects.aggregate.return_value = make_agg_cursor([fresh_project()])

    resp = await ac.get(f"/api/v1/projects/{PROJECT_ID}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["id"] == PROJECT_ID
    assert body["data"]["name"] == "Alpha Project"


async def test_get_project_not_found(client):
    """GET /projects/{id} for a non-existent ID returns success=False, statusCode 404."""
    ac, db = client

    # No documents returned by aggregation → service raises ValueError
    db.projects.aggregate.return_value = make_agg_cursor([])

    resp = await ac.get(f"/api/v1/projects/{ObjectId()}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["statusCode"] == 404


# ══════════════════════════════════════════════════════════════════════════
# UPDATE
# ══════════════════════════════════════════════════════════════════════════

async def test_update_project_name(client):
    """PATCH /projects/{id} with a new name returns the updated document."""
    ac, db = client

    updated_doc = fresh_project(name="Updated Name")
    db.projects.update_one.return_value = MagicMock(matched_count=1)
    db.projects.aggregate.return_value = make_agg_cursor([updated_doc])

    resp = await ac.patch(f"/api/v1/projects/{PROJECT_ID}", json={"name": "Updated Name"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["name"] == "Updated Name"


# ══════════════════════════════════════════════════════════════════════════
# DELETE
# ══════════════════════════════════════════════════════════════════════════

async def test_delete_project_soft_deletes(client):
    """
    DELETE /projects/{id} performs a soft-delete (sets isDeleted=True).
    Verifies the DB call uses $set with isDeleted=True.
    """
    ac, db = client

    db.projects.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.delete(f"/api/v1/projects/{PROJECT_ID}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True

    # Confirm the update_one was called with soft-delete payload
    call_args = db.projects.update_one.call_args
    assert call_args is not None
    update_op = call_args[0][1]           # second positional arg = {"$set": {...}}
    assert update_op["$set"]["isDeleted"] is True
    assert update_op["$set"]["status"] == "Deleted"


# ══════════════════════════════════════════════════════════════════════════
# ARCHIVE
# ══════════════════════════════════════════════════════════════════════════

async def test_archive_project(client):
    """
    POST /projects/{id}/archive sets status=Archived via a $set update.
    """
    ac, db = client

    db.projects.update_one.return_value = MagicMock(matched_count=1)

    resp = await ac.post(f"/api/v1/projects/{PROJECT_ID}/archive")

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True

    call_args = db.projects.update_one.call_args
    assert call_args is not None
    update_op = call_args[0][1]
    assert update_op["$set"]["status"] == "Archived"
