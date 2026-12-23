import os
from db import get_db

_DEFAULTS = {
    "transcriber_backend":          os.environ.get("TRANSCRIBER_BACKEND", "groq"),
    "whisper_model":                os.environ.get("WHISPER_MODEL", "whisper-large-v3-turbo"),
    "diarization_enabled":          os.environ.get("DIARIZATION_ENABLED", "true").lower() == "true",
    "assemblyai_diarization":       os.environ.get("ASSEMBLYAI_DIARIZATION", "true").lower() == "true",
    "max_concurrent_transcriptions": int(os.environ.get("MAX_CONCURRENT_TRANSCRIPTIONS", "3")),
}


async def get_config() -> dict:
    doc = await get_db().config.find_one({"_id": "global"})
    if not doc:
        await get_db().config.insert_one({"_id": "global", **_DEFAULTS})
        return dict(_DEFAULTS)
    return {k: doc.get(k, v) for k, v in _DEFAULTS.items()}


async def set_config_value(key: str, value) -> None:
    await get_db().config.update_one(
        {"_id": "global"},
        {"$set": {key: value}},
        upsert=True,
    )
