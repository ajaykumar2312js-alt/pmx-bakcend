"""
Collection: comments

Threaded comments attached to any Story, Task, or Bug (parent polymorphism).
The `parentId` always points to an issue document; `parentType` is a hint
so the application can render the correct link without a secondary lookup.

Required base fields (SoT §11) are present on every document.
"""

from pymongo import ASCENDING, DESCENDING

COLLECTION = "comments"

SCHEMA = {
    "_id":              "ObjectId  — auto-generated",
    "parentId":         "ObjectId  — ref: issues._id (Story | Task | Bug)",
    "parentType":       "str       — stories | tasks | bugs (plural, kebab)",
    "body":             "str       — comment text (markdown supported)",
    "authorId":         "ObjectId|None — ref: users._id",
    "mentionedUserIds": "[ObjectId] — users @mentioned in body (multikey index)",

    # --- SoT §11 required base fields ---
    "createdAt":  "datetime  — UTC, set on insert",
    "updatedAt":  "datetime  — UTC, updated on edit",
    "createdBy":  "ObjectId|None — ref: users._id (same as authorId in practice)",
    "updatedBy":  "ObjectId|None — ref: users._id",
    "isDeleted":  "bool      — default False",
    "deletedAt":  "datetime|None",
    "deletedBy":  "ObjectId|None — ref: users._id",
}

INDEXES = [
    # Primary thread query: all comments on a parent, chronological
    {
        "keys":    [("parentId", ASCENDING), ("isDeleted", ASCENDING), ("createdAt", ASCENDING)],
        "options": {"name": "idx_comments_parent_thread"},
    },
    # Mention lookup (multikey — one entry per mentioned user)
    {
        "keys":    [("mentionedUserIds", ASCENDING)],
        "options": {"name": "idx_comments_mentions", "sparse": True},
    },
    # Author's comment history
    {
        "keys":    [("authorId", ASCENDING), ("createdAt", DESCENDING)],
        "options": {"name": "idx_comments_author", "sparse": True},
    },
]


class CommentModel:
    collection = COLLECTION
    schema     = SCHEMA
    indexes    = INDEXES

    @classmethod
    async def ensure_indexes(cls, db) -> None:
        col = db[cls.collection]
        for idx in cls.indexes:
            await col.create_index(idx["keys"], **idx["options"])
