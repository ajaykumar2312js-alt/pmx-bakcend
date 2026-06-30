from bson import ObjectId
from datetime import datetime, timezone
import asyncio
import logging
from app.database import get_database
from app.utils.current_user import get_current_user_id

logger = logging.getLogger(__name__)


def _make_serializable(obj):
    """Recursively convert BSON/datetime types to JSON-safe primitives."""
    if isinstance(obj, ObjectId):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: _make_serializable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_make_serializable(i) for i in obj]
    return obj


def create_audit_log(action: str, entity_type: str, entity_id: str, changes: dict = None):
    """
    Fire-and-forget audit log creation.
    `changes` should be a dict if applicable, e.g. {"status": {"old": "Open", "new": "Done"}}
    """
    user_id = get_current_user_id()
    safe_changes = _make_serializable(changes) if changes else None

    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_async_create_audit_log(action, entity_type, entity_id, safe_changes, user_id))
    except RuntimeError:
        logger.warning("create_audit_log called with no running event loop — log dropped for %s %s", action, entity_type)


async def _async_create_audit_log(action: str, entity_type: str, entity_id: str, changes, user_id: str):
    try:
        db = get_database()
        doc = {
            "action": action,
            "entityType": entity_type,
            "entityId": entity_id,
            "changes": changes,
            "userId": ObjectId(user_id) if user_id else None,
            "timestamp": datetime.now(timezone.utc),
        }
        await db.audit_logs.insert_one(doc)
    except Exception:
        logger.exception("Failed to write audit log: action=%s entity=%s id=%s", action, entity_type, entity_id)

async def get_audit_logs(skip: int = 0, limit: int = 50, filters: dict = None):
    db = get_database()
    match_query = {}
    if filters:
        if filters.get("entityType"):
            match_query["entityType"] = filters["entityType"]
        if filters.get("action"):
            match_query["action"] = filters["action"]
        if filters.get("userId"):
            try:
                match_query["userId"] = ObjectId(filters["userId"])
            except:
                pass
    
    pipeline = [
        {"$match": match_query},
        {"$sort": {"timestamp": -1}},
        {"$skip": skip},
        {"$limit": limit},
        {
            "$lookup": {
                "from": "users",
                "localField": "userId",
                "foreignField": "_id",
                "as": "user_info"
            }
        },
        {"$unwind": {"path": "$user_info", "preserveNullAndEmptyArrays": True}}
    ]
    
    cursor = db.audit_logs.aggregate(pipeline)
    logs = await cursor.to_list(length=limit)
    
    total_count = await db.audit_logs.count_documents(match_query)
    
    formatted_logs = []
    for log in logs:
        ts = log.get("timestamp")
        formatted = {
            "id": str(log["_id"]),
            "action": log.get("action"),
            "entityType": log.get("entityType"),
            "entityId": str(log.get("entityId")),
            "changes": _make_serializable(log.get("changes")) if log.get("changes") else None,
            "timestamp": ts.isoformat() if isinstance(ts, datetime) else ts,
            "user": None,
        }
        if log.get("user_info"):
            u = log["user_info"]
            formatted["user"] = {
                "id": str(u["_id"]),
                "firstName": u.get("firstName", ""),
                "lastName": u.get("lastName", ""),
                "avatarUrl": u.get("avatarUrl")
            }
        formatted_logs.append(formatted)
        
    return {
        "items": formatted_logs,
        "total": total_count,
        "skip": skip,
        "limit": limit
    }
