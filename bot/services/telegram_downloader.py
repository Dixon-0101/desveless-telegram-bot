import logging
from pyrogram import Client
from config import TELEGRAM_TOKEN, TELEGRAM_API_ID, TELEGRAM_API_HASH

logger = logging.getLogger(__name__)

_client: Client | None = None


async def connect() -> None:
    global _client
    _client = Client(
        "bot",
        api_id=TELEGRAM_API_ID,
        api_hash=TELEGRAM_API_HASH,
        bot_token=TELEGRAM_TOKEN,
        in_memory=True,
    )
    await _client.start()
    logger.info("Pyrogram conectado (MTProto).")


async def disconnect() -> None:
    global _client
    if _client:
        await _client.stop()
        logger.info("Pyrogram desconectado.")


async def download(file_id: str, output_path: str) -> str:
    """Descarga cualquier archivo de Telegram sin límite de tamaño."""
    await _client.download_media(file_id, file_name=output_path)
    return output_path
