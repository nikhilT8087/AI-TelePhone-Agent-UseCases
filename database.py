from motor.motor_asyncio import AsyncIOMotorClient
from config import settings

client: AsyncIOMotorClient = None


async def connect_db():
    global client
    client = AsyncIOMotorClient(settings.MONGODB_URL)
    # Verify connection
    await client.admin.command("ping")


async def close_db():
    global client
    if client:
        client.close()


def get_db():
    return client[settings.MONGODB_DB_NAME]


def get_calls_collection():
    return get_db()["call_records"]