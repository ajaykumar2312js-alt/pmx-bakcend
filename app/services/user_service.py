from bson import ObjectId
from datetime import datetime, timezone
from app.database import get_database
from app.services.auth_service import hash_password


def format_user(doc):
    if not doc:
        return None
    doc["id"] = str(doc.pop("_id"))
    doc.pop("passwordHash", None)   # never expose the hash
    doc.pop("microsoftId",  None)   # internal SSO field
    return doc


async def list_users(search: str = None, role: str = None, status: str = None):
    db = get_database()
    query = {}
    if status:
        query["status"] = status
    if role:
        query["roles"] = role
    if search:
        query["$or"] = [
            {"firstName": {"$regex": search, "$options": "i"}},
            {"lastName":  {"$regex": search, "$options": "i"}},
            {"email":     {"$regex": search, "$options": "i"}},
        ]

    cursor = db.users.find(query).sort("createdAt", -1)
    docs = await cursor.to_list(length=200)
    return [format_user(d) for d in docs]


async def create_user(payload: dict):
    db = get_database()
    email = payload.get("email", "").lower().strip()

    existing = await db.users.find_one({"email": email})
    if existing:
        raise ValueError("A user with this email already exists")

    # Roles: role (singular) takes precedence over roles (list).
    # Default to ['admin'] until RBAC is wired up.
    roles = payload.get("roles") or []
    if payload.get("role"):
        roles = [payload["role"]]
    if not roles:
        roles = ["admin"]

    password_raw = payload.get("password")
    now = datetime.now(timezone.utc)
    doc = {
        "firstName":    payload.get("firstName", ""),
        "lastName":     payload.get("lastName", ""),
        "email":        email,
        "roles":        roles,
        "status":       "Active",
        "avatarUrl":    payload.get("avatarUrl"),
        "passwordHash": hash_password(password_raw) if password_raw else None,
        "microsoftId":  None,
        "lastActiveAt": now,
        "isDeleted":    False,
        "createdAt":    now,
        "updatedAt":    now,
    }

    result   = await db.users.insert_one(doc)
    inserted = await db.users.find_one({"_id": result.inserted_id})
    return format_user(inserted)


async def update_user_roles(user_id: str, roles: list):
    db = get_database()
    await db.users.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"roles": roles, "updatedAt": datetime.now(timezone.utc)}},
    )
    updated = await db.users.find_one({"_id": ObjectId(user_id)})
    return format_user(updated)


async def deactivate_user(user_id: str):
    db = get_database()
    await db.users.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"status": "Inactive", "updatedAt": datetime.now(timezone.utc)}},
    )
    updated = await db.users.find_one({"_id": ObjectId(user_id)})
    return format_user(updated)


async def get_user_by_id(user_id: str):
    db = get_database()
    doc = await db.users.find_one({"_id": ObjectId(user_id)})
    if not doc:
        raise ValueError("User not found")
    return format_user(doc)
