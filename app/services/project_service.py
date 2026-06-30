from bson import ObjectId
from datetime import datetime, timezone
from app.database import get_database
from app.services.audit_log_service import create_audit_log

async def create_project(payload: dict):
    db = get_database()
    
    # Check if key already exists
    existing = await db.projects.find_one({"key": payload.get("key"), "isDeleted": False})
    if existing:
        raise ValueError("Project with this key already exists")
    
    project_doc = payload.copy()
    
    if project_doc.get("poId"):
        project_doc["poId"] = ObjectId(project_doc["poId"])
    if project_doc.get("teamIds"):
        project_doc["teamIds"] = [ObjectId(t) for t in project_doc["teamIds"]]
        
    now = datetime.now(timezone.utc)
    project_doc["createdAt"] = now
    project_doc["updatedAt"] = now
    project_doc["isDeleted"] = False
    
    # Initialize issue and bug sequences
    project_doc["_seq"] = {"issue": 0, "bug": 0}
    
    result = await db.projects.insert_one(project_doc)
    doc = await _fetch_project_with_users(db, result.inserted_id)
    create_audit_log("CREATE", "Project", str(result.inserted_id), project_doc)
    return format_project(doc)

async def get_projects(status: str = None):
    db = get_database()
    match_query = {"isDeleted": False}
    if status:
        match_query["status"] = status
        
    pipeline = [
        {"$match": match_query},
        {"$lookup": {
            "from": "users",
            "localField": "poId",
            "foreignField": "_id",
            "as": "po"
        }},
        {"$unwind": {"path": "$po", "preserveNullAndEmptyArrays": True}},
        {"$lookup": {
            "from": "users",
            "localField": "teamIds",
            "foreignField": "_id",
            "as": "team"
        }},
        {"$sort": {"createdAt": -1}},
        {"$limit": 100}
    ]
    
    cursor = db.projects.aggregate(pipeline)
    projects = await cursor.to_list(length=100)
    return [format_project(p) for p in projects]

async def _fetch_project_with_users(db, project_id: ObjectId):
    """Shared aggregation pipeline that always returns po and team as hydrated objects."""
    pipeline = [
        {"$match": {"_id": project_id, "isDeleted": False}},
        {"$lookup": {
            "from": "users",
            "localField": "poId",
            "foreignField": "_id",
            "as": "po"
        }},
        {"$unwind": {"path": "$po", "preserveNullAndEmptyArrays": True}},
        {"$lookup": {
            "from": "users",
            "localField": "teamIds",
            "foreignField": "_id",
            "as": "team"
        }},
    ]
    cursor = db.projects.aggregate(pipeline)
    results = await cursor.to_list(length=1)
    return results[0] if results else None


async def get_project_by_id(project_id: str):
    db = get_database()
    doc = await _fetch_project_with_users(db, ObjectId(project_id))
    if not doc:
        raise ValueError("Project not found")
    return format_project(doc)

async def update_project(project_id: str, payload: dict):
    db = get_database()
    update_data = {k: v for k, v in payload.items() if v is not None}
    
    if update_data.get("poId"):
        update_data["poId"] = ObjectId(update_data["poId"])
    if update_data.get("teamIds"):
        update_data["teamIds"] = [ObjectId(t) for t in update_data["teamIds"]]
        
    update_data["updatedAt"] = datetime.now(timezone.utc)
    
    await db.projects.update_one({"_id": ObjectId(project_id)}, {"$set": update_data})
    doc = await _fetch_project_with_users(db, ObjectId(project_id))
    create_audit_log("UPDATE", "Project", project_id, update_data)
    return format_project(doc)

async def delete_project(project_id: str):
    db = get_database()
    # Soft delete
    await db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {"$set": {"isDeleted": True, "status": "Deleted", "updatedAt": datetime.now(timezone.utc)}}
    )
    create_audit_log("DELETE", "Project", project_id, {"status": "Deleted", "isDeleted": True})
    return True

async def archive_project(project_id: str):
    db = get_database()
    await db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {"$set": {"status": "Archived", "updatedAt": datetime.now(timezone.utc)}}
    )
    create_audit_log("UPDATE", "Project", project_id, {"status": "Archived"})
    return True

def format_project(doc):
    if not doc:
        return None
    doc["id"] = str(doc.pop("_id"))
    if doc.get("poId"):
        doc["poId"] = str(doc["poId"])
    if doc.get("teamIds"):
        doc["teamIds"] = [str(t) for t in doc["teamIds"]]
        
    if doc.get("po"):
        if isinstance(doc["po"], list):
            doc["po"] = doc["po"][0] if len(doc["po"]) > 0 else None
        if doc["po"]:
            doc["po"]["id"] = str(doc["po"].pop("_id", ""))
            
    if doc.get("team") and isinstance(doc["team"], list):
        for user in doc["team"]:
            if "_id" in user:
                user["id"] = str(user.pop("_id"))
                
    return doc
