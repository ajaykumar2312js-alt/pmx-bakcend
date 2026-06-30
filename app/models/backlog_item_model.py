"""
Collection: backlog_items

Raw product backlog entries before they are refined into typed issues.
Ordering uses LexoRank (string sort) to allow O(1) drag-drop reordering
without renumbering the entire list.

Once refined, the item's `status` becomes "Closed" and `refinedItemId`
and `refinedItemType` are set to link to the new issue. The backlog item itself is never deleted —
it serves as the audit trail for the refinement.

Required base fields (SoT §11) are present on every document.
"""

from pymongo import ASCENDING, DESCENDING

COLLECTION = "backlog_items"

SCHEMA = {
    "_id":         "ObjectId  — auto-generated",
    "projectId":   "ObjectId  — ref: projects._id",
    "title":       "str       — short description of the backlog item",
    "description": "str|None  — optional detail",
    "type":        "str|None  — hint: EPIC | STORY | TASK | BUG (set during refinement)",
    "priority":    "str       — LOW | MEDIUM | HIGH | CRITICAL",
    "businessValue":"int|None — 1–100; used to prioritise backlog ordering",
    "status":      "str       — New | Ready | Closed",

    # Ordering
    "rank":        "str       — LexoRank string; items sorted ascending by this field",

    # Optional pre-refinement links
    "sprintId":    "ObjectId|None — ref: sprints._id (planned sprint)",
    "assigneeId":  "ObjectId|None — ref: users._id",

    # Set after refine()
    "refinedItemId":   "ObjectId|None — ref: issues._id created from this item",
    "refinedItemType": "str|None      — EPIC | STORY | TASK | BUG",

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
    # Primary list query — rank ascending gives drag-drop order
    {
        "keys":    [("projectId", ASCENDING), ("isDeleted", ASCENDING), ("rank", ASCENDING)],
        "options": {"name": "idx_backlog_project_rank"},
    },
    # Status filter (e.g. show only New + Ready in backlog view)
    {
        "keys":    [("projectId", ASCENDING), ("status", ASCENDING), ("isDeleted", ASCENDING)],
        "options": {"name": "idx_backlog_status"},
    },
    # Sprint filter (items planned for a sprint)
    {
        "keys":    [("sprintId", ASCENDING), ("isDeleted", ASCENDING)],
        "options": {"name": "idx_backlog_sprint", "sparse": True},
    },
]


class BacklogItemModel:
    collection = COLLECTION
    schema     = SCHEMA
    indexes    = INDEXES

    @classmethod
    async def ensure_indexes(cls, db) -> None:
        col = db[cls.collection]
        for idx in cls.indexes:
            await col.create_index(idx["keys"], **idx["options"])
