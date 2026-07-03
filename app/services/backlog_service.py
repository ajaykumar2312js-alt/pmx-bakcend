from bson import ObjectId
from datetime import datetime, timezone
from app.database import get_database, validate_priority_field

def format_backlog_item(doc, users_by_id: dict = None):
    if not doc:
        return None
    doc["id"] = str(doc.pop("_id"))
    doc["projectId"] = str(doc["projectId"])
    if doc.get("sprintId"): doc["sprintId"] = str(doc["sprintId"])
    if doc.get("refinedItemId"): doc["refinedItemId"] = str(doc["refinedItemId"])
    if doc.get("assigneeId"):
        assignee_oid = doc["assigneeId"]
        doc["assigneeId"] = str(assignee_oid)
        if users_by_id and str(assignee_oid) in users_by_id:
            u = users_by_id[str(assignee_oid)]
            doc["assignee"] = {
                "id": str(assignee_oid),
                "firstName": u.get("firstName", ""),
                "lastName": u.get("lastName", ""),
                "avatarUrl": u.get("avatarUrl"),
            }
    return doc

async def create_backlog_item(project_id: str, payload: dict):
    validate_priority_field(payload)
    db = get_database()
    item_doc = payload.copy()
    item_doc["projectId"] = ObjectId(project_id)

    if item_doc.get("sprintId"):
        item_doc["sprintId"] = ObjectId(item_doc["sprintId"])
    if item_doc.get("assigneeId"):
        item_doc["assigneeId"] = ObjectId(item_doc["assigneeId"])

    now = datetime.now(timezone.utc)
    item_doc["createdAt"] = now
    item_doc["updatedAt"] = now
    item_doc["isDeleted"] = False

    # Generate a rank based on current count for simple ordering
    count = await db.backlog_items.count_documents({"projectId": ObjectId(project_id), "isDeleted": False})
    item_doc["rank"] = item_doc.get("rank", f"0|i{count:05d}:")

    result = await db.backlog_items.insert_one(item_doc)
    inserted = await db.backlog_items.find_one({"_id": result.inserted_id})
    return format_backlog_item(inserted)

async def get_backlog_items(project_id: str):
    db = get_database()
    cursor = db.backlog_items.find({"projectId": ObjectId(project_id), "isDeleted": False}).sort("rank", 1)
    items = await cursor.to_list(length=200)

    assignee_ids = list({item["assigneeId"] for item in items if item.get("assigneeId")})
    users_by_id = {}
    if assignee_ids:
        user_docs = await db.users.find({"_id": {"$in": assignee_ids}}).to_list(length=len(assignee_ids))
        users_by_id = {str(u["_id"]): u for u in user_docs}

    return [format_backlog_item(item, users_by_id) for item in items]

async def refine_backlog_item(item_id: str, payload: dict):
    # This would create an issue of payload['type'] and update the backlog item status
    db = get_database()
    
    backlog_item = await db.backlog_items.find_one({"_id": ObjectId(item_id)})
    if not backlog_item:
        raise Exception("Backlog item not found")
        
    issue_doc = payload.copy()
    issue_doc["projectId"] = backlog_item["projectId"]
    issue_doc["createdAt"] = datetime.now(timezone.utc)
    issue_doc["updatedAt"] = datetime.now(timezone.utc)
    issue_doc["isDeleted"] = False
    
    result = await db.issues.insert_one(issue_doc)
    
    # Update backlog item
    await db.backlog_items.update_one(
        {"_id": ObjectId(item_id)},
        {"$set": {
            "status": "Closed", 
            "type": payload.get("type"),
            "refinedItemId": result.inserted_id,
            "refinedItemType": payload.get("type"),
            "updatedAt": datetime.now(timezone.utc)
        }}
    )
    
    return {"message": "Item refined successfully", "newId": str(result.inserted_id)}

async def update_backlog_item(item_id: str, payload: dict):
    validate_priority_field(payload)
    db = get_database()
    update_data = payload.copy()
    update_data["updatedAt"] = datetime.now(timezone.utc)
    
    result = await db.backlog_items.update_one(
        {"_id": ObjectId(item_id)},
        {"$set": update_data}
    )
    if result.matched_count == 0:
        raise Exception("Backlog item not found")
        
    updated = await db.backlog_items.find_one({"_id": ObjectId(item_id)})
    users_by_id = {}
    if updated and updated.get("assigneeId"):
        user_doc = await db.users.find_one({"_id": updated["assigneeId"]})
        if user_doc:
            users_by_id[str(updated["assigneeId"])] = user_doc
    return format_backlog_item(updated, users_by_id)

async def bulk_update_backlog_items(project_id: str, payload: dict):
    db = get_database()
    item_ids = [ObjectId(uid) for uid in payload.get("itemIds", [])]
    update_data = {}
    
    if "priority" in payload: update_data["priority"] = payload["priority"]
    if "status" in payload: update_data["status"] = payload["status"]
    if "sprintId" in payload: update_data["sprintId"] = ObjectId(payload["sprintId"]) if payload["sprintId"] else None
    if "assigneeId" in payload: update_data["assigneeId"] = ObjectId(payload["assigneeId"]) if payload["assigneeId"] else None
        
    update_data["updatedAt"] = datetime.now(timezone.utc)
    
    result = await db.backlog_items.update_many(
        {"_id": {"$in": item_ids}, "projectId": ObjectId(project_id)},
        {"$set": update_data}
    )
    return {"updatedCount": result.modified_count}

async def bulk_delete_backlog_items(project_id: str, payload: dict):
    db = get_database()
    item_ids = [ObjectId(uid) for uid in payload.get("itemIds", [])]
    result = await db.backlog_items.delete_many(
        {"_id": {"$in": item_ids}, "projectId": ObjectId(project_id)}
    )
    return {"deletedCount": result.deleted_count}

async def reorder_backlog_item(project_id: str, payload: dict):
    db = get_database()
    source_id = payload.get("sourceId")
    new_rank = payload.get("newRank")
    
    await db.backlog_items.update_one(
        {"_id": ObjectId(source_id), "projectId": ObjectId(project_id)},
        {"$set": {"rank": new_rank, "updatedAt": datetime.now(timezone.utc)}}
    )
    return None

async def delete_backlog_item(item_id: str):
    db = get_database()
    await db.backlog_items.update_one(
        {"_id": ObjectId(item_id)},
        {"$set": {"isDeleted": True, "updatedAt": datetime.now(timezone.utc)}}
    )
    return True
