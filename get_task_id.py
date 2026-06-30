import asyncio
from app.database import connect_to_mongo, get_database
connect_to_mongo()
async def main():
    db = get_database()
    task = await db.issues.find_one({"type": "TASK"}, {"_id": 1, "title": 1, "assigneeId": 1})
    print(str(task["_id"]), "|", task.get("title", "")[:40], "|", task.get("assigneeId"))
asyncio.run(main())
