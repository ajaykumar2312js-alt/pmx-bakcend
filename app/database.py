from motor.motor_asyncio import AsyncIOMotorClient
from app.config.settings import settings

class Database:
    client: AsyncIOMotorClient = None
    db = None

db_config = Database()

def connect_to_mongo():
    db_config.client = AsyncIOMotorClient(settings.MONGODB_URI)
    db_config.db = db_config.client.get_database("pmx")
    print("Connected to MongoDB pmx database")

def close_mongo_connection():
    if db_config.client is not None:
        db_config.client.close()
        print("Closed MongoDB connection")

def get_database():
    return db_config.db

def validate_priority_field(payload: dict):
    if not payload:
        return
    priority = payload.get("priority")
    if priority is not None:
        if priority not in {"LOW", "MEDIUM", "HIGH"}:
            raise ValueError(f"Invalid priority: '{priority}'. Allowed values: LOW, MEDIUM, HIGH")
