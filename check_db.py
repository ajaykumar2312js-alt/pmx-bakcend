import asyncio
from app.database import connect_to_mongo, get_database

connect_to_mongo()

async def main():
    db = get_database()
    users = await db.users.find({}, {"_id": 1, "email": 1, "firstName": 1, "lastName": 1, "roles": 1, "status": 1, "passwordHash": 1}).to_list(length=50)
    print(f"=== USERS ({len(users)}) ===")
    for u in users:
        has_pw = bool(u.get("passwordHash"))
        print(f"  {u.get('firstName')} {u.get('lastName')} <{u.get('email')}> roles={u.get('roles')} status={u.get('status')} has_password={has_pw} id={u['_id']}")

    notifs = await db.notifications.find({}).to_list(length=5)
    print(f"\n=== NOTIFICATIONS (sample {len(notifs)}) ===")
    for n in notifs:
        print(f"  {n}")

    comments = await db.comments.find({}).to_list(length=5)
    print(f"\n=== COMMENTS (sample {len(comments)}) ===")
    for c in comments:
        print(f"  {c}")

    colls = await db.list_collection_names()
    print(f"\n=== COLLECTIONS === {sorted(colls)}")

asyncio.run(main())
