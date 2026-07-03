from bson import ObjectId
from datetime import datetime, timezone
from app.database import get_database, validate_priority_field
from app.services.audit_log_service import create_audit_log

# Hard-coded Kanban statuses — the only valid values for STORY / TASK / BUG.
KANBAN_STATUSES = {"To Do", "In Progress", "In Review", "Done"}

# Bug state machine aligned to the four Kanban statuses
BUG_TRANSITIONS = {
    "To Do":       ["In Progress"],
    "In Progress": ["In Review", "To Do"],
    "In Review":   ["Done", "In Progress"],
    "Done":        ["In Progress"],          # reopen path
}

# Map action name -> target status
BUG_ACTION_MAP = {
    "start":  "In Progress",
    "review": "In Review",
    "done":   "Done",
    "reopen": "In Progress",
    "reset":  "To Do",
}


def format_issue(doc):
    if not doc:
        return None
    doc["id"] = str(doc.pop("_id"))
    if doc.get("projectId"): doc["projectId"] = str(doc["projectId"])
    if doc.get("epicId"): doc["epicId"] = str(doc["epicId"])
    if doc.get("sprintId"): doc["sprintId"] = str(doc["sprintId"])
    if doc.get("assigneeId"): doc["assigneeId"] = str(doc["assigneeId"])
    if doc.get("parentId"): doc["parentId"] = str(doc["parentId"])
    if doc.get("reporterId"): doc["reporterId"] = str(doc["reporterId"])
    if doc.get("ownerId"): doc["ownerId"] = str(doc["ownerId"])
    return doc


async def create_issue(project_id, issue_type: str, payload: dict):
    validate_priority_field(payload)
    db = get_database()
    doc = payload.copy()
    if project_id:
        doc["projectId"] = ObjectId(project_id)
    doc["type"] = issue_type

    # Convert ObjectId fields
    for field in ("epicId", "sprintId", "assigneeId", "parentId", "reporterId"):
        if doc.get(field):
            doc[field] = ObjectId(doc[field])

    now = datetime.now(timezone.utc)
    doc["createdAt"] = now
    doc["updatedAt"] = now
    doc["isDeleted"] = False

    # Default status
    if not doc.get("status"):
        doc["status"] = "To Do"

    result = await db.issues.insert_one(doc)
    inserted = await db.issues.find_one({"_id": result.inserted_id})
    create_audit_log("CREATE", doc.get("type", "Issue").capitalize(), str(result.inserted_id), doc)
    return format_issue(inserted)


async def get_issue_by_id(issue_id: str):
    db = get_database()
    doc = await db.issues.find_one({"_id": ObjectId(issue_id), "isDeleted": False})
    if not doc:
        raise ValueError("Issue not found")

    issue_type = doc.get("type")
    parent_id_raw = doc.get("parentId")  # ObjectId before format_issue mutates the dict

    formatted = format_issue(doc)

    if issue_type == "BUG" and parent_id_raw:
        try:
            parent_doc = await db.issues.find_one(
                {"_id": parent_id_raw, "isDeleted": False},
                {"title": 1, "name": 1, "type": 1},
            )
            if parent_doc:
                formatted["parent"] = {
                    "id": str(parent_doc["_id"]),
                    "title": parent_doc.get("title") or parent_doc.get("name", ""),
                    "type": parent_doc.get("type", ""),
                }
        except Exception:
            pass

    return formatted


async def get_issues(project_id: str, issue_type: str, filters: dict = None):
    db = get_database()
    query = {"type": issue_type, "isDeleted": False}
    if project_id:
        query["projectId"] = ObjectId(project_id)

    if filters:
        for key, value in filters.items():
            if key in ("epicId", "sprintId", "assigneeId", "parentId") and value:
                try:
                    query[key] = ObjectId(value)
                except Exception:
                    pass
            elif value:
                query[key] = value

    cursor = db.issues.find(query).sort("createdAt", -1)
    issues = await cursor.to_list(length=200)
    return [format_issue(issue) for issue in issues]


async def get_subtasks_by_parent(parent_id: str) -> list:
    """List SUBTASK-type child items for a parent, with assignee hydration."""
    db = get_database()
    cursor = db.issues.find(
        {"type": "SUBTASK", "parentId": ObjectId(parent_id), "isDeleted": False}
    ).sort("createdAt", 1)
    docs = await cursor.to_list(length=500)

    assignee_ids = list({d["assigneeId"] for d in docs if d.get("assigneeId")})
    assignee_map: dict = {}
    if assignee_ids:
        user_cursor = db.users.find(
            {"_id": {"$in": assignee_ids}}, {"firstName": 1, "lastName": 1}
        )
        for u in await user_cursor.to_list(length=len(assignee_ids)):
            assignee_map[u["_id"]] = {
                "id": str(u["_id"]),
                "firstName": u["firstName"],
                "lastName": u["lastName"],
            }

    result = []
    for doc in docs:
        raw_assignee_id = doc.get("assigneeId")
        formatted = format_issue(doc)
        if raw_assignee_id and raw_assignee_id in assignee_map:
            formatted["assignee"] = assignee_map[raw_assignee_id]
        result.append(formatted)
    return result


async def get_sprint_candidates(project_id: str) -> list:
    """Return all STORY/TASK/BUG issues for a project that are not yet assigned to a sprint."""
    db = get_database()
    query = {
        "type": {"$in": ["STORY", "TASK", "BUG"]},
        "projectId": ObjectId(project_id),
        "isDeleted": False,
        "$or": [{"sprintId": {"$exists": False}}, {"sprintId": None}],
    }
    cursor = db.issues.find(query).sort("createdAt", -1)
    issues = await cursor.to_list(length=500)
    return [format_issue(i) for i in issues]


async def assign_issue_to_sprint(issue_id: str, sprint_id: str | None = ..., assignee_id: str | None = ...) -> dict:
    """Set or clear sprintId (and optionally assigneeId) on any issue document."""
    db = get_database()
    update: dict = {"updatedAt": datetime.now(timezone.utc)}
    if sprint_id is not ...:
        update["sprintId"] = ObjectId(sprint_id) if sprint_id else None
    if assignee_id is not ...:
        update["assigneeId"] = ObjectId(assignee_id) if assignee_id else None
    await db.issues.update_one({"_id": ObjectId(issue_id)}, {"$set": update})
    updated = await db.issues.find_one({"_id": ObjectId(issue_id)})
    create_audit_log("UPDATE", updated.get("type", "Issue").capitalize(), issue_id, update)
    return format_issue(updated)


_ISSUE_TYPE_TO_ROUTE = {"STORY": "stories", "TASK": "tasks", "BUG": "bugs", "EPIC": "epics"}


async def update_issue(issue_id: str, payload: dict, actor_id: str | None = None):
    validate_priority_field(payload)
    db = get_database()
    update_data = {k: v for k, v in payload.items() if v is not None}

    # Fetch current state before mutating (needed for assignee-change detection)
    current = await db.issues.find_one(
        {"_id": ObjectId(issue_id)},
        {"assigneeId": 1, "title": 1, "type": 1},
    )
    old_assignee_id = str(current["assigneeId"]) if current and current.get("assigneeId") else None

    if "status" in update_data:
        if current and current.get("type") in ("STORY", "TASK", "BUG", "SUBTASK"):
            if update_data["status"] not in KANBAN_STATUSES:
                raise ValueError(
                    f"Invalid status '{update_data['status']}'. "
                    f"Must be one of: {', '.join(sorted(KANBAN_STATUSES))}"
                )

    for field in ("assigneeId", "epicId", "sprintId", "parentId", "reporterId"):
        if update_data.get(field):
            update_data[field] = ObjectId(update_data[field])

    update_data["updatedAt"] = datetime.now(timezone.utc)

    await db.issues.update_one({"_id": ObjectId(issue_id)}, {"$set": update_data})
    updated = await db.issues.find_one({"_id": ObjectId(issue_id)})

    # Fire ASSIGNMENT notification when assignee changes (non-blocking)
    new_assignee_oid = update_data.get("assigneeId")
    if new_assignee_oid:
        new_assignee_id = str(new_assignee_oid)
        if new_assignee_id != old_assignee_id and new_assignee_id != actor_id:
            try:
                from app.services.notification_service import create_notification

                actor_name = "Someone"
                if actor_id:
                    actor = await db.users.find_one(
                        {"_id": ObjectId(actor_id)}, {"firstName": 1, "lastName": 1}
                    )
                    if actor:
                        actor_name = f"{actor.get('firstName', '')} {actor.get('lastName', '')}".strip()

                issue_title = current.get("title", "an issue") if current else "an issue"
                related_type = _ISSUE_TYPE_TO_ROUTE.get(
                    current.get("type", "TASK") if current else "TASK", "tasks"
                )

                await create_notification(
                    recipient_id=new_assignee_id,
                    notif_type="ASSIGNMENT",
                    title=f'You were assigned "{issue_title}"',
                    message=f"{actor_name} assigned you to this issue.",
                    actor_id=actor_id,
                    related_item_id=issue_id,
                    related_item_type=related_type,
                )
            except Exception:
                pass  # Never fail the update because of a notification error

    create_audit_log("UPDATE", updated.get("type", "Issue").capitalize(), issue_id, update_data)
    return format_issue(updated)


async def delete_issue(issue_id: str):
    db = get_database()
    now = datetime.now(timezone.utc)
    issue_oid = ObjectId(issue_id)

    # Cascade: soft-delete all subtasks whose parentId points to this issue
    await db.issues.update_many(
        {"type": "SUBTASK", "parentId": issue_oid, "isDeleted": False},
        {"$set": {"isDeleted": True, "updatedAt": now}},
    )

    await db.issues.update_one(
        {"_id": issue_oid},
        {"$set": {"isDeleted": True, "updatedAt": now}},
    )
    doc = await db.issues.find_one({"_id": issue_oid})
    if doc:
        create_audit_log("DELETE", doc.get("type", "Issue").capitalize(), issue_id, {"isDeleted": True})


async def transition_bug(bug_id: str, action: str, reason: str = None):
    db = get_database()
    bug = await db.issues.find_one({"_id": ObjectId(bug_id), "type": "BUG", "isDeleted": False})
    if not bug:
        raise ValueError("Bug not found")

    current_status = bug.get("status", "Open")

    # Resolve target status: action can be an action name OR a direct status string
    target_status = BUG_ACTION_MAP.get(action, action)

    allowed = BUG_TRANSITIONS.get(current_status, [])
    if target_status not in allowed:
        raise ValueError(
            f"Cannot transition bug from '{current_status}' to '{target_status}'. "
            f"Allowed: {allowed}"
        )

    update = {"status": target_status, "updatedAt": datetime.now(timezone.utc)}
    if target_status == "Closed":
        update["closedAt"] = datetime.now(timezone.utc)
    if reason:
        update["transitionReason"] = reason

    await db.issues.update_one({"_id": ObjectId(bug_id)}, {"$set": update})
    updated = await db.issues.find_one({"_id": ObjectId(bug_id)})
    create_audit_log("UPDATE", "Bug", bug_id, update)
    return format_issue(updated)


async def bulk_update_issues(project_id: str, payload: dict):
    validate_priority_field(payload)
    db = get_database()
    issue_ids = [ObjectId(uid) for uid in payload.get("itemIds", [])]
    update_data = {}
    
    if "priority" in payload: update_data["priority"] = payload["priority"]
    if "status" in payload: update_data["status"] = payload["status"]
    if "sprintId" in payload: update_data["sprintId"] = ObjectId(payload["sprintId"]) if payload["sprintId"] else None
    if "assigneeId" in payload: update_data["assigneeId"] = ObjectId(payload["assigneeId"]) if payload["assigneeId"] else None
        
    if not update_data:
        return {"updatedCount": 0}
        
    update_data["updatedAt"] = datetime.now(timezone.utc)
    
    result = await db.issues.update_many(
        {"_id": {"$in": issue_ids}, "projectId": ObjectId(project_id)},
        {"$set": update_data}
    )
    return {"updatedCount": result.modified_count}

async def bulk_delete_issues(project_id: str, payload: dict):
    db = get_database()
    issue_ids = [ObjectId(uid) for uid in payload.get("itemIds", [])]
    result = await db.issues.update_many(
        {"_id": {"$in": issue_ids}, "projectId": ObjectId(project_id), "isDeleted": False},
        {"$set": {"isDeleted": True, "updatedAt": datetime.now(timezone.utc)}}
    )
    return {"deletedCount": result.modified_count}

