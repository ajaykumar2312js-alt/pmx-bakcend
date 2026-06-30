import asyncio
from app.database import connect_to_mongo, get_database
connect_to_mongo()

async def main():
    db = get_database()
    issues = await db.issues.find({"type": {"$in": ["TASK", "STORY", "BUG"]}}).to_list(length=5)
    for i in issues:
        print(f"{i['_id']}  type={i.get('type')}  assigneeId={i.get('assigneeId')}  title={i.get('title', '')[:50]}")

asyncio.run(main())
