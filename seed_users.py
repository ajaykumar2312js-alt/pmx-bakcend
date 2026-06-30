"""
Seed test users with bcrypt passwords and sample notifications.
Run: python seed_users.py
"""
import asyncio
from datetime import datetime, timezone
from bson import ObjectId
from app.database import connect_to_mongo, get_database
from app.services.auth_service import hash_password

SEED_USERS = [
    {"firstName": "Admin",  "lastName": "User",      "email": "admin@pmx.local",  "password": "admin1234",  "roles": ["ADMIN"],     "status": "Active"},
    {"firstName": "Alice",  "lastName": "Developer", "email": "alice@pmx.local",  "password": "alice1234",  "roles": ["DEVELOPER"], "status": "Active"},
    {"firstName": "Bob",    "lastName": "Tester",    "email": "bob@pmx.local",    "password": "bob1234",    "roles": ["TESTER"],    "status": "Active"},
    {"firstName": "Carol",  "lastName": "Manager",   "email": "carol@pmx.local",  "password": "carol1234",  "roles": ["PO"],        "status": "Active"},
    {"firstName": "Dave",   "lastName": "Viewer",    "email": "dave@pmx.local",   "password": "dave1234",   "roles": ["VIEWER"],    "status": "Active"},
]

connect_to_mongo()


async def main():
    db = get_database()
    now = datetime.now(timezone.utc)
    seeded_ids: dict[str, ObjectId] = {}  # email -> _id for notification seeding

    print("=== Seeding users ===")
    for u in SEED_USERS:
        existing = await db.users.find_one({"email": u["email"]})
        if existing:
            seeded_ids[u["email"]] = existing["_id"]
            if not existing.get("passwordHash"):
                await db.users.update_one(
                    {"_id": existing["_id"]},
                    {"$set": {"passwordHash": hash_password(u["password"]), "isDeleted": False}},
                )
                print(f"  Updated password: {u['email']}")
            else:
                print(f"  Already exists:   {u['email']} (id={existing['_id']})")
            continue

        doc = {
            "firstName": u["firstName"],
            "lastName":  u["lastName"],
            "email":     u["email"],
            "passwordHash": hash_password(u["password"]),
            "roles":     u["roles"],
            "status":    u["status"],
            "isDeleted": False,
            "createdAt": now,
            "updatedAt": now,
        }
        result = await db.users.insert_one(doc)
        seeded_ids[u["email"]] = result.inserted_id
        print(f"  Created:          {u['email']} (id={result.inserted_id})")

    # --- Seed sample notifications ---
    print("\n=== Seeding sample notifications ===")
    existing_notif_count = await db.notifications.count_documents({})
    if existing_notif_count > 0:
        print(f"  Skipped — {existing_notif_count} notifications already exist")
    else:
        alice_id = seeded_ids.get("alice@pmx.local")
        bob_id   = seeded_ids.get("bob@pmx.local")
        admin_id = seeded_ids.get("admin@pmx.local")

        # Grab a real issue to reference if available
        sample_issue = await db.issues.find_one({}, {"_id": 1, "title": 1, "type": 1})

        notifs = []

        if alice_id and admin_id:
            notifs.append({
                "recipientId":    alice_id,
                "actorId":        admin_id,
                "type":           "ASSIGNMENT",
                "title":          "You were assigned a new task",
                "message":        "Admin User assigned you to: Set up CI/CD pipeline",
                "read":           False,
                "relatedItemId":  sample_issue["_id"] if sample_issue else None,
                "relatedItemType": "tasks" if sample_issue else None,
                "createdAt":      now,
            })
            notifs.append({
                "recipientId":    alice_id,
                "actorId":        bob_id,
                "type":           "COMMENT",
                "title":          'New comment on "Login page redesign"',
                "message":        "Bob Tester: Found a regression on Firefox — the modal z-index is broken",
                "read":           False,
                "relatedItemId":  sample_issue["_id"] if sample_issue else None,
                "relatedItemType": "stories" if sample_issue else None,
                "createdAt":      now,
            })

        if bob_id and alice_id:
            notifs.append({
                "recipientId":    bob_id,
                "actorId":        alice_id,
                "type":           "STATUS_CHANGE",
                "title":          "Issue status changed",
                "message":        'Alice Developer moved "API rate limiting" from In Progress to In Review',
                "read":           True,
                "relatedItemId":  sample_issue["_id"] if sample_issue else None,
                "relatedItemType": "tasks" if sample_issue else None,
                "createdAt":      now,
            })
            notifs.append({
                "recipientId":    bob_id,
                "actorId":        admin_id,
                "type":           "MENTION",
                "title":          "You were mentioned in a comment",
                "message":        "Admin User mentioned you: @bob can you verify this on staging?",
                "read":           False,
                "relatedItemId":  sample_issue["_id"] if sample_issue else None,
                "relatedItemType": "bugs" if sample_issue else None,
                "createdAt":      now,
            })

        if notifs:
            result = await db.notifications.insert_many(notifs)
            print(f"  Inserted {len(result.inserted_ids)} sample notifications")
        else:
            print("  No notifications to insert (no seeded user IDs resolved)")

    print("\n=== Done ===")
    print("\nTest credentials:")
    for u in SEED_USERS:
        print(f"  {u['email']:30s}  pw: {u['password']}")


asyncio.run(main())
