from bson import ObjectId
from datetime import datetime, timezone
from app.database import get_database


def format_comment(doc: dict) -> dict | None:
    if not doc:
        return None
    doc["id"] = str(doc.pop("_id"))
    if doc.get("parentId"):
        doc["parentId"] = str(doc["parentId"])
    if doc.get("authorId"):
        doc["authorId"] = str(doc["authorId"])
    mentioned = doc.get("mentionedUserIds")
    if mentioned:
        doc["mentionedUserIds"] = [str(m) for m in mentioned]
    return doc


async def _fetch_author_map(db, author_ids: list) -> dict:
    """Batch-fetch user display info keyed by stringified ObjectId."""
    if not author_ids:
        return {}
    docs = await db.users.find(
        {"_id": {"$in": author_ids}},
        {"_id": 1, "firstName": 1, "lastName": 1},
    ).to_list(length=len(author_ids))
    return {
        str(d["_id"]): {
            "id": str(d["_id"]),
            "firstName": d.get("firstName", ""),
            "lastName": d.get("lastName", ""),
        }
        for d in docs
    }


async def get_comments(parent_id: str, limit: int = 50) -> list[dict]:
    db = get_database()
    docs = await db.comments.find(
        {"parentId": ObjectId(parent_id)}
    ).sort("createdAt", 1).to_list(length=limit)

    raw_author_ids = [d["authorId"] for d in docs if d.get("authorId")]
    author_map = await _fetch_author_map(db, raw_author_ids)

    result = []
    for d in docs:
        c = format_comment(d)
        if c and c.get("authorId"):
            c["author"] = author_map.get(c["authorId"])
        result.append(c)
    return result


async def _resolve_mentions(db, mentions_raw: list) -> list:
    """
    Convert mention strings from the frontend to ObjectIds.
    Strings that look like 24-char hex ObjectIds are used directly.
    Everything else is treated as a firstName for a case-insensitive user lookup.
    """
    resolved = []
    name_terms = []
    for m in mentions_raw:
        if m and len(m) == 24 and all(c in "0123456789abcdefABCDEF" for c in m):
            try:
                resolved.append(ObjectId(m))
            except Exception:
                name_terms.append(m)
        elif m:
            name_terms.append(m)

    if name_terms:
        # Case-insensitive firstName match — one query for all names
        regex_list = [{"firstName": {"$regex": f"^{n}$", "$options": "i"}} for n in name_terms]
        cursor = db.users.find({"$or": regex_list}, {"_id": 1})
        async for user in cursor:
            resolved.append(user["_id"])

    # Deduplicate while preserving order
    seen = set()
    deduped = []
    for oid in resolved:
        key = str(oid)
        if key not in seen:
            seen.add(key)
            deduped.append(oid)
    return deduped


async def add_comment(parent_id: str, payload: dict, author_id: str | None = None) -> dict:
    db = get_database()
    mentions_raw = payload.get("mentions") or []
    resolved_mention_ids = await _resolve_mentions(db, mentions_raw)
    now = datetime.now(timezone.utc)
    doc = {
        "parentId": ObjectId(parent_id),
        "body": payload.get("body", ""),
        "authorId": ObjectId(author_id) if author_id else None,
        "mentionedUserIds": resolved_mention_ids,
        "createdAt": now,
        "updatedAt": now,
    }
    result = await db.comments.insert_one(doc)
    inserted = await db.comments.find_one({"_id": result.inserted_id})
    c = format_comment(inserted)

    if c and author_id and c.get("authorId"):
        author_doc = await db.users.find_one(
            {"_id": ObjectId(author_id)}, {"firstName": 1, "lastName": 1}
        )
        if author_doc:
            c["author"] = {
                "id": author_id,
                "firstName": author_doc.get("firstName", ""),
                "lastName": author_doc.get("lastName", ""),
            }
    return c
