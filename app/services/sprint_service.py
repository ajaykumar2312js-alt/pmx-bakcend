from bson import ObjectId
from datetime import datetime, timezone
from app.database import get_database, validate_priority_field
from app.services.audit_log_service import create_audit_log

TERMINAL_STATUSES = {"Done", "Closed"}

def format_sprint(doc):
    if not doc:
        return None
    doc["id"] = str(doc.pop("_id"))
    doc["projectId"] = str(doc["projectId"])
    if doc.get("assigneeId"):
        doc["assigneeId"] = str(doc["assigneeId"])
    return doc

async def create_sprint(project_id: str, payload: dict):
    validate_priority_field(payload)
    db = get_database()
    sprint_doc = payload.copy()
    sprint_doc["projectId"] = ObjectId(project_id)
    sprint_doc["status"] = payload.get("status", "PLANNED")
    if sprint_doc.get("assigneeId"):
        sprint_doc["assigneeId"] = ObjectId(sprint_doc["assigneeId"])

    now = datetime.now(timezone.utc)
    sprint_doc["createdAt"] = now
    sprint_doc["updatedAt"] = now
    sprint_doc["isDeleted"] = False

    result = await db.sprints.insert_one(sprint_doc)
    inserted = await db.sprints.find_one({"_id": result.inserted_id})
    create_audit_log("CREATE", "Sprint", str(result.inserted_id), sprint_doc)
    return format_sprint(inserted)

async def get_sprints(project_id: str):
    db = get_database()
    cursor = db.sprints.find({"projectId": ObjectId(project_id), "isDeleted": False}).sort("startDate", -1)
    sprints = await cursor.to_list(length=100)
    return [format_sprint(s) for s in sprints]

async def update_sprint(sprint_id: str, payload: dict):
    validate_priority_field(payload)
    db = get_database()
    update_data = {k: v for k, v in payload.items() if v is not None}
    if update_data.get("assigneeId"):
        update_data["assigneeId"] = ObjectId(update_data["assigneeId"])
        
    update_data["updatedAt"] = datetime.now(timezone.utc)

    await db.sprints.update_one({"_id": ObjectId(sprint_id)}, {"$set": update_data})
    updated = await db.sprints.find_one({"_id": ObjectId(sprint_id)})
    create_audit_log("UPDATE", "Sprint", sprint_id, update_data)
    return format_sprint(updated)

async def start_sprint(sprint_id: str):
    db = get_database()
    sprint = await db.sprints.find_one({"_id": ObjectId(sprint_id), "isDeleted": False})
    if not sprint:
        raise ValueError("Sprint not found")
    if sprint.get("status") == "ACTIVE":
        raise ValueError("Sprint is already active")

    return await update_sprint(sprint_id, {"status": "ACTIVE"})


async def get_sprint_issues(sprint_id: str) -> dict:
    db = get_database()
    sprint = await db.sprints.find_one({"_id": ObjectId(sprint_id), "isDeleted": False})
    if not sprint:
        raise ValueError("Sprint not found")

    cursor = db.issues.find({"sprintId": ObjectId(sprint_id), "isDeleted": False})
    issues = await cursor.to_list(length=500)

    from app.services.issue_service import format_issue
    formatted = [format_issue(i) for i in issues]

    counts = {"STORY": 0, "TASK": 0, "BUG": 0, "SUBTASK": 0, "EPIC": 0}
    for issue in formatted:
        t = issue.get("type", "")
        if t in counts:
            counts[t] += 1

    incomplete = [i for i in formatted if i.get("status") not in TERMINAL_STATUSES]

    return {
        "issues": formatted,
        "summary": {
            "total": len(formatted),
            "incomplete": len(incomplete),
            "byType": counts,
        },
    }


async def complete_sprint(sprint_id: str, action: str, next_sprint_id: str = None) -> dict:
    db = get_database()
    sprint = await db.sprints.find_one({"_id": ObjectId(sprint_id), "isDeleted": False})
    if not sprint:
        raise ValueError("Sprint not found")
    if sprint.get("status") != "ACTIVE":
        raise ValueError("Only an ACTIVE sprint can be completed")

    # Collect incomplete issues
    cursor = db.issues.find({
        "sprintId": ObjectId(sprint_id),
        "isDeleted": False,
        "status": {"$nin": list(TERMINAL_STATUSES)},
    })
    incomplete_issues = await cursor.to_list(length=500)

    moved_count = len(incomplete_issues)
    if incomplete_issues:
        if action == "move_to_sprint":
            if not next_sprint_id:
                raise ValueError("nextSprintId is required when action is 'move_to_sprint'")
            next_sprint = await db.sprints.find_one({"_id": ObjectId(next_sprint_id), "isDeleted": False})
            if not next_sprint:
                raise ValueError("Target sprint not found")
            ids = [i["_id"] for i in incomplete_issues]
            await db.issues.update_many(
                {"_id": {"$in": ids}},
                {"$set": {"sprintId": ObjectId(next_sprint_id), "updatedAt": datetime.now(timezone.utc)}},
            )
        else:  # move_to_backlog (default)
            ids = [i["_id"] for i in incomplete_issues]
            await db.issues.update_many(
                {"_id": {"$in": ids}},
                {"$set": {"sprintId": None, "updatedAt": datetime.now(timezone.utc)}},
            )

    now = datetime.now(timezone.utc)
    await db.sprints.update_one(
        {"_id": ObjectId(sprint_id)},
        {"$set": {"status": "COMPLETED", "completedAt": now, "updatedAt": now}},
    )
    create_audit_log("UPDATE", "Sprint", sprint_id, {"status": "COMPLETED"})

    updated = await db.sprints.find_one({"_id": ObjectId(sprint_id)})
    return {
        "sprint": format_sprint(updated),
        "movedIssues": moved_count,
        "action": action,
    }

async def delete_sprint(sprint_id: str):
    db = get_database()
    await db.sprints.update_one(
        {"_id": ObjectId(sprint_id)},
        {"$set": {"isDeleted": True, "updatedAt": datetime.now(timezone.utc)}}
    )
    create_audit_log("DELETE", "Sprint", sprint_id, {"isDeleted": True})
    return True
