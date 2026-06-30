from bson import ObjectId
from datetime import datetime, timezone
from app.database import get_database


def _fmt(doc: dict) -> dict:
    if not doc:
        return None
    out = {
        "id": str(doc["_id"]),
        "title": doc.get("title", ""),
        "message": doc.get("message", ""),
        "read": bool(doc.get("read", False)),
        "timestamp": (doc.get("createdAt") or datetime.now(timezone.utc)).isoformat(),
        "type": doc.get("type", "COMMENT"),
    }
    if doc.get("relatedItemId"):
        out["relatedItemId"] = str(doc["relatedItemId"])
    if doc.get("relatedItemType"):
        out["relatedItemType"] = doc["relatedItemType"]
    return out


async def list_for_user(user_id: str | None = None, limit: int = 50) -> list[dict]:
    db = get_database()
    query = {} if not user_id else {"recipientId": ObjectId(user_id)}
    docs = await db.notifications.find(query).sort("createdAt", -1).limit(limit).to_list(length=limit)
    return [_fmt(d) for d in docs]


async def mark_read(notif_id: str, user_id: str | None = None) -> dict | None:
    db = get_database()
    query: dict = {"_id": ObjectId(notif_id)}
    if user_id:
        query["recipientId"] = ObjectId(user_id)
    await db.notifications.update_one(query, {"$set": {"read": True}})
    updated = await db.notifications.find_one({"_id": ObjectId(notif_id)})
    return _fmt(updated)


async def mark_all_read(user_id: str | None = None) -> int:
    db = get_database()
    query: dict = {"read": False}
    if user_id:
        query["recipientId"] = ObjectId(user_id)
    result = await db.notifications.update_many(query, {"$set": {"read": True}})
    return result.modified_count


async def create_notification(
    recipient_id: str,
    notif_type: str,
    title: str,
    message: str,
    actor_id: str | None = None,
    related_item_id: str | None = None,
    related_item_type: str | None = None,
) -> dict:
    db = get_database()
    now = datetime.now(timezone.utc)
    doc = {
        "recipientId": ObjectId(recipient_id),
        "actorId": ObjectId(actor_id) if actor_id else None,
        "type": notif_type,
        "title": title,
        "message": message,
        "read": False,
        "relatedItemId": ObjectId(related_item_id) if related_item_id else None,
        "relatedItemType": related_item_type,
        "createdAt": now,
    }
    result = await db.notifications.insert_one(doc)
    inserted = await db.notifications.find_one({"_id": result.inserted_id})
    return _fmt(inserted)
