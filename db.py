from motor.motor_asyncio import AsyncIOMotorClient
from config import settings

class Database:
    client: AsyncIOMotorClient = None
    db = None

db_config = Database()

def connect_to_mongo():
    db_config.client = AsyncIOMotorClient(settings.MONGODB_URI)
    # Get database name from URI, default to pmx if not found
    db_config.db = db_config.client.get_database("pmx")
    print("Connected to MongoDB")

def close_mongo_connection():
    if db_config.client is not None:
        db_config.client.close()
        print("Closed MongoDB connection")

def get_database():
    return db_config.db
