"""
Collection: users

Platform users. Supports two authentication paths:
  1. Email + password  (passwordHash is set; microsoftId is null)
  2. Microsoft SSO     (microsoftId is set; passwordHash is null)

Roles are stored directly on the user document for fast reads.
The `status` field gates login: only Active users may authenticate.

Required base fields (SoT §11) are present on every document.
"""

from pymongo import ASCENDING, DESCENDING

COLLECTION = "users"

SCHEMA = {
    "_id":         "ObjectId  — auto-generated",
    "email":       "str       — lowercase, trimmed; unique across all users",
    "firstName":   "str",
    "lastName":    "str",
    "passwordHash":"str|None  — bcrypt hash; null for SSO-only users",
    "microsoftId": "str|None  — Azure AD object ID; null for password users",
    "roles":       "[str]     — VIEWER | DEVELOPER | TESTER | DEVOPS | SCRUM_MASTER | PO | ADMIN",
    "status":      "str       — Active | Invited | Inactive",
    "avatarUrl":   "str|None  — URL to profile photo",
    "lastActiveAt":"datetime|None — updated on each authenticated request",

    # --- SoT §11 required base fields ---
    "createdAt":  "datetime  — UTC, set on insert",
    "updatedAt":  "datetime  — UTC, updated on every modification",
    "createdBy":  "ObjectId|None — ref: users._id (null for self-registration)",
    "updatedBy":  "ObjectId|None — ref: users._id",
    "isDeleted":  "bool      — default False",
    "deletedAt":  "datetime|None",
    "deletedBy":  "ObjectId|None — ref: users._id",
}

INDEXES = [
    # Email must be globally unique (case-insensitive enforced at app layer)
    {
        "keys":    [("email", ASCENDING)],
        "options": {"unique": True, "name": "idx_users_email_unique"},
    },
    # Microsoft SSO lookup — partial index excludes null values so multiple
    # non-SSO users (microsoftId: null) do not violate uniqueness.
    {
        "keys":    [("microsoftId", ASCENDING)],
        "options": {
            "unique": True,
            "partialFilterExpression": {"microsoftId": {"$type": "string"}},
            "name": "idx_users_microsoftId_unique",
        },
    },
    # Role filter (multikey — one entry per role string)
    {
        "keys":    [("roles", ASCENDING)],
        "options": {"name": "idx_users_roles"},
    },
    # Status filter + list sort
    {
        "keys":    [("status", ASCENDING), ("isDeleted", ASCENDING), ("createdAt", DESCENDING)],
        "options": {"name": "idx_users_status_list"},
    },
    # Text search on name + email (used by GET /users?search=...)
    {
        "keys":    [("firstName", "text"), ("lastName", "text"), ("email", "text")],
        "options": {"name": "idx_users_text_search"},
    },
]


class UserModel:
    collection = COLLECTION
    schema     = SCHEMA
    indexes    = INDEXES

    @classmethod
    async def ensure_indexes(cls, db) -> None:
        col = db[cls.collection]
        for idx in cls.indexes:
            await col.create_index(idx["keys"], **idx["options"])
