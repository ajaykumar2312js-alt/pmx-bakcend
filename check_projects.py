import asyncio
from app.database import connect_to_mongo, get_database

connect_to_mongo()

async def main():
    db = get_database()
    projects = await db.projects.find({}).to_list(length=10)
    print("=== PROJECTS ===")
    for p in projects:
        print(f"  ID: {p['_id']}, Name: {p.get('name')}, Key: {p.get('key')}")
        
    epics = await db.issues.find({"type": "EPIC"}).to_list(length=10)
    print("\n=== EPICS ===")
    for e in epics:
        print(f"  ID: {e['_id']}, Name: {e.get('name')}, Project: {e.get('projectId')}")

    backlog = await db.backlog_items.find({}).to_list(length=10)
    print("\n=== BACKLOG ITEMS ===")
    for b in backlog:
        print(f"  ID: {b['_id']}, Title: {b.get('title')}, Type: {b.get('type')}, Project: {b.get('projectId')}")

    issues = await db.issues.find({"type": {"$ne": "EPIC"}}).to_list(length=10)
    print("\n=== ISSUES (Stories, Tasks, etc) ===")
    for i in issues:
        print(f"  ID: {i['_id']}, Title: {i.get('title')}, Type: {i.get('type')}, Project: {i.get('projectId')}")

asyncio.run(main())
