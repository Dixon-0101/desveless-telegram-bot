from datetime import datetime, timezone
from db import get_db


async def save_transcription(
    user_id: int,
    filename: str,
    content: str,
    duration_seconds: float,
    num_speakers: int,
    transcriber_backend: str,
    diarization_used: bool,
) -> None:
    await get_db().transcriptions.insert_one({
        "user_id": user_id,
        "filename": filename,
        "content": content,
        "duration_seconds": duration_seconds,
        "num_speakers": num_speakers,
        "transcriber_backend": transcriber_backend,
        "diarization_used": diarization_used,
        "created_at": datetime.now(timezone.utc),
    })


async def get_user_transcriptions(user_id: int, limit: int = 10) -> list[dict]:
    cursor = get_db().transcriptions.find(
        {"user_id": user_id},
        {"content": 0},
        sort=[("created_at", -1)],
    ).limit(limit)
    return await cursor.to_list(length=limit)


async def get_transcription_by_id(transcription_id: str) -> dict | None:
    from bson import ObjectId
    return await get_db().transcriptions.find_one({"_id": ObjectId(transcription_id)})
