from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from config import MONGO_URI, MONGO_DB

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("Base de datos no conectada. Llama a connect() primero.")
    return _db


async def connect() -> None:
    global _client, _db
    _client = AsyncIOMotorClient(MONGO_URI)
    _db = _client[MONGO_DB]
    await _create_indexes()


async def disconnect() -> None:
    if _client:
        _client.close()


async def _create_indexes() -> None:
    db = get_db()
    await db.users.create_index("user_id", unique=True, background=True)
    await db.transcriptions.create_index("user_id", background=True)
    await db.transcriptions.create_index([("created_at", -1)], background=True)
