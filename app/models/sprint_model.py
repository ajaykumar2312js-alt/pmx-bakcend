"""
Collection: sprints

A time-boxed iteration within a project. Work items (Stories, Tasks, Bugs)
reference a sprint via their `sprintId` field.

Required base fields (SoT §11) are present on every document.
"""

from pymongo import ASCENDING, DESCENDING

COLLECTION = "sprints"

SCHEMA = {
    "_id":          "ObjectId  — auto-generated",
    "projectId":    "ObjectId  — ref: projects._id",
    "name":         "str       — e.g. 'Sprint 1'",
    "goal":         "str|None  — sprint goal statement",
    "startDate":    "str|None  — ISO 8601 date-only (YYYY-MM-DD)",
    "endDate":      "str|None  — ISO 8601 date-only (YYYY-MM-DD)",
    "status":       "str       — PLANNED | ACTIVE | COMPLETED",
    "teamCapacity": "int|None  — total story points the team can deliver",
    "velocity":     "float|None — auto-calculated when sprint is closed",
    "assigneeId":   "ObjectId|None — Scrum Master / sprint lead (ref: users._id)",
    "priority":     "str|None  — LOW | MEDIUM | HIGH | CRITICAL",

    # --- SoT §11 required base fields ---
    "createdAt":  "datetime  — UTC, set on insert",
    "updatedAt":  "datetime  — UTC, updated on every modification",
    "createdBy":  "ObjectId|None — ref: users._id",
    "updatedBy":  "ObjectId|None — ref: users._id",
    "isDeleted":  "bool      — default False",
    "deletedAt":  "datetime|None",
    "deletedBy":  "ObjectId|None — ref: users._id",
}

INDEXES = [
    # List sprints for a project, sorted by start date
    {
        "keys":    [("projectId", ASCENDING), ("isDeleted", ASCENDING), ("startDate", DESCENDING)],
        "options": {"name": "idx_sprints_project_list"},
    },
    # Active sprint lookup
    {
        "keys":    [("projectId", ASCENDING), ("status", ASCENDING), ("isDeleted", ASCENDING)],
        "options": {"name": "idx_sprints_status"},
    },
]


class SprintModel:
    collection = COLLECTION
    schema     = SCHEMA
    indexes    = INDEXES

    @classmethod
    async def ensure_indexes(cls, db) -> None:
        col = db[cls.collection]
        for idx in cls.indexes:
            await col.create_index(idx["keys"], **idx["options"])
