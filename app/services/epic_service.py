from bson import ObjectId
from datetime import datetime, timezone
from app.database import get_database
from app.services.issue_service import format_issue
from app.services.audit_log_service import create_audit_log


async def create_epic(project_id: str, payload: dict):
    db = get_database()
    doc = payload.copy()
    doc["projectId"] = ObjectId(project_id)
    doc["type"] = "EPIC"
    doc["status"] = doc.get("status", "To Do")

    if doc.get("ownerId"):
        doc["ownerId"] = ObjectId(doc["ownerId"])

    now = datetime.now(timezone.utc)
    doc["createdAt"] = now
    doc["updatedAt"] = now
    doc["isDeleted"] = False

    result = await db.issues.insert_one(doc)
    inserted = await db.issues.find_one({"_id": result.inserted_id})
    epic = format_issue(inserted)
    epic["completionPercentage"] = 0
    create_audit_log("CREATE", "Epic", str(result.inserted_id), doc)
    return epic


async def get_epics(project_id: str, status: str = None):
    db = get_database()
    query = {"type": "EPIC", "projectId": ObjectId(project_id), "isDeleted": False}
    if status:
        query["status"] = status

    cursor = db.issues.find(query).sort("createdAt", -1)
    epics = await cursor.to_list(length=200)

    # Batch-fetch all owners in one query to avoid N+1
    owner_ids = list({e["ownerId"] for e in epics if e.get("ownerId")})
    owner_map: dict = {}
    if owner_ids:
        user_cursor = db.users.find({"_id": {"$in": owner_ids}}, {"firstName": 1, "lastName": 1})
        for u in await user_cursor.to_list(length=len(owner_ids)):
            owner_map[u["_id"]] = {"id": str(u["_id"]), "firstName": u["firstName"], "lastName": u["lastName"]}

    result = []
    for epic in epics:
        raw_owner_id = epic.get("ownerId")
        formatted = format_issue(epic)
        formatted["completionPercentage"] = await _compute_completion(db, formatted["id"])
        if raw_owner_id and raw_owner_id in owner_map:
            formatted["owner"] = owner_map[raw_owner_id]
        result.append(formatted)
    return result


async def get_epic_by_id(epic_id: str):
    db = get_database()
    doc = await db.issues.find_one({"_id": ObjectId(epic_id), "type": "EPIC", "isDeleted": False})
    if not doc:
        raise ValueError("Epic not found")

    raw_owner_id = doc.get("ownerId")
    formatted = format_issue(doc)
    formatted["completionPercentage"] = await _compute_completion(db, epic_id)

    if raw_owner_id:
        user_doc = await db.users.find_one({"_id": raw_owner_id}, {"firstName": 1, "lastName": 1})
        if user_doc:
            formatted["owner"] = {
                "id": str(user_doc["_id"]),
                "firstName": user_doc["firstName"],
                "lastName": user_doc["lastName"],
            }

    return formatted


async def update_epic(epic_id: str, payload: dict):
    from app.services.issue_service import KANBAN_STATUSES
    db = get_database()
    update_data = {k: v for k, v in payload.items() if v is not None}
    if "status" in update_data and update_data["status"] not in KANBAN_STATUSES:
        raise ValueError(
            f"Invalid status '{update_data['status']}'. "
            f"Must be one of: {', '.join(sorted(KANBAN_STATUSES))}"
        )
    if update_data.get("ownerId"):
        update_data["ownerId"] = ObjectId(update_data["ownerId"])
    update_data["updatedAt"] = datetime.now(timezone.utc)

    await db.issues.update_one({"_id": ObjectId(epic_id), "type": "EPIC"}, {"$set": update_data})
    updated = await db.issues.find_one({"_id": ObjectId(epic_id)})
    formatted = format_issue(updated)
    formatted["completionPercentage"] = await _compute_completion(db, epic_id)
    create_audit_log("UPDATE", "Epic", epic_id, update_data)
    return formatted


async def get_epic_children(epic_id: str):
    db = get_database()
    cursor = db.issues.find({
        "epicId": ObjectId(epic_id),
        "type": {"$in": ["STORY", "TASK", "BUG"]},
        "isDeleted": False
    }).sort("createdAt", -1)
    children = await cursor.to_list(length=200)
    return [format_issue(c) for c in children]


async def _compute_completion(db, epic_id: str) -> float:
    try:
        total = await db.issues.count_documents({
            "epicId": ObjectId(epic_id),
            "type": {"$in": ["STORY", "TASK", "BUG"]},
            "isDeleted": False,
        })
        if total == 0:
            return 0.0
        done = await db.issues.count_documents({
            "epicId": ObjectId(epic_id),
            "type": {"$in": ["STORY", "TASK", "BUG"]},
            "isDeleted": False,
            "status": "Done",
        })
        return round((done / total) * 100, 1)
    except Exception:
        return 0.0


async def delete_epic(epic_id: str):
    db = get_database()
    now = datetime.now(timezone.utc)
    epic_oid = ObjectId(epic_id)

    # Collect direct children (Stories, Tasks, Bugs linked via epicId)
    child_cursor = db.issues.find(
        {"epicId": epic_oid, "type": {"$in": ["STORY", "TASK", "BUG"]}, "isDeleted": False},
        {"_id": 1},
    )
    child_oids = [c["_id"] for c in await child_cursor.to_list(length=5000)]

    if child_oids:
        # Cascade: soft-delete all subtasks whose parent is one of those children
        await db.issues.update_many(
            {"type": "SUBTASK", "parentId": {"$in": child_oids}, "isDeleted": False},
            {"$set": {"isDeleted": True, "updatedAt": now}},
        )
        # Soft-delete the children themselves
        await db.issues.update_many(
            {"_id": {"$in": child_oids}},
            {"$set": {"isDeleted": True, "updatedAt": now}},
        )

    # Soft-delete the epic
    await db.issues.update_one(
        {"_id": epic_oid, "type": "EPIC"},
        {"$set": {"isDeleted": True, "updatedAt": now}},
    )

    create_audit_log("DELETE", "Epic", epic_id, {
        "isDeleted": True,
        "cascadedChildren": len(child_oids),
    })
    return True
