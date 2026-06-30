import asyncio
from app.database import connect_to_mongo, get_database
connect_to_mongo()

async def main():
    db = get_database()
    # Mark all notifications unread so the frontend badge shows
    result = await db.notifications.update_many({}, {"$set": {"read": False}})
    print(f"Reset {result.modified_count} notifications to unread")

asyncio.run(main())
