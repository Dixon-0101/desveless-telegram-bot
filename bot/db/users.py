from datetime import datetime, timezone
from db import get_db


async def upsert_user(user_id: int, username: str | None, first_name: str) -> bool:
    """Returns True if the user was created for the first time."""
    result = await get_db().users.update_one(
        {"user_id": user_id},
        {
            "$set": {"username": username, "first_name": first_name},
            "$setOnInsert": {
                "user_id": user_id,
                "is_authorized": False,
                "created_at": datetime.now(timezone.utc),
            },
        },
        upsert=True,
    )
    return result.upserted_id is not None


async def is_user_authorized(user_id: int) -> bool:
    doc = await get_db().users.find_one({"user_id": user_id}, {"is_authorized": 1})
    return bool(doc and doc.get("is_authorized"))


async def authorize_user(user_id: int) -> bool:
    result = await get_db().users.update_one(
        {"user_id": user_id},
        {"$set": {"is_authorized": True}},
    )
    return result.matched_count > 0


async def deauthorize_user(user_id: int) -> bool:
    result = await get_db().users.update_one(
        {"user_id": user_id},
        {"$set": {"is_authorized": False}},
    )
    return result.matched_count > 0


async def get_all_users() -> list[dict]:
    cursor = get_db().users.find({}, sort=[("created_at", 1)])
    return await cursor.to_list(length=500)
