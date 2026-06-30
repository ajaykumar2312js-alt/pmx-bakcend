from pymongo import ASCENDING, DESCENDING


class NotificationModel:
    collection = "notifications"

    @classmethod
    async def ensure_indexes(cls, db) -> None:
        coll = db[cls.collection]
        await coll.create_index(
            [("recipientId", ASCENDING), ("createdAt", DESCENDING)],
            name="recipient_time",
        )
        await coll.create_index(
            [("recipientId", ASCENDING), ("read", ASCENDING)],
            name="recipient_unread",
        )
