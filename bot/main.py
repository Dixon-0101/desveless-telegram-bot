import logging
from telegram import Update, BotCommand, BotCommandScopeChat, BotCommandScopeDefault
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    filters,
)
from config import TELEGRAM_TOKEN, ADMIN_USER_ID
import db
import services.telegram_downloader as tg_dl
from handlers.commands import start, help_command, my_transcriptions
from handlers.admin import add_user, remove_user, list_users, handle_authorize_callback
from handlers.settings import settings, handle_settings_callback
from handlers.summary import handle_summary_callback, handle_summary_past_callback
from handlers.audio import (
    handle_audio,
    handle_url,
    handle_speaker_count,
    handle_custom_speaker_input,
    WAITING_SPEAKERS,
    WAITING_CUSTOM_SPEAKERS,
)

import os as _os

_LOG_PATH = "/app/logs/bot.log"
_os.makedirs(_os.path.dirname(_LOG_PATH), exist_ok=True)

_file_handler = logging.FileHandler(_LOG_PATH, encoding="utf-8")
_file_handler.setFormatter(
    logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[logging.StreamHandler(), _file_handler],
)
logger = logging.getLogger(__name__)

_AUDIO_FILTER = (
    filters.VOICE
    | filters.AUDIO
    | (filters.Document.MimeType("audio/mpeg")
       | filters.Document.MimeType("audio/ogg")
       | filters.Document.MimeType("audio/wav")
       | filters.Document.MimeType("audio/mp4")
       | filters.Document.MimeType("audio/x-m4a")
       | filters.Document.MimeType("video/ogg"))
)

_VIDEO_FILTER = filters.VIDEO | filters.VIDEO_NOTE | filters.Document.VIDEO

_MEDIA_FILTER = _AUDIO_FILTER | _VIDEO_FILTER

_URL_FILTER = filters.TEXT & ~filters.COMMAND & filters.Regex(r'https?://')


_USER_COMMANDS = [
    BotCommand("start",             "Iniciar el bot"),
    BotCommand("my_transcriptions", "Mis últimas transcripciones"),
    BotCommand("help",              "Ayuda y comandos disponibles"),
]

_ADMIN_COMMANDS = _USER_COMMANDS + [
    BotCommand("settings",    "Configuración del bot en tiempo real"),
    BotCommand("list_users",  "Ver todos los usuarios registrados"),
    BotCommand("add_user",    "Autorizar usuario: /add_user <id>"),
    BotCommand("remove_user", "Desautorizar usuario: /remove_user <id>"),
]


async def _error_handler(_, context) -> None:
    logger.error("Excepción no capturada:", exc_info=context.error)


async def _post_init(app: Application) -> None:
    await db.connect()
    logger.info("Conectado a MongoDB.")
    await tg_dl.connect()
    await app.bot.set_my_commands(_USER_COMMANDS, scope=BotCommandScopeDefault())
    await app.bot.set_my_commands(_ADMIN_COMMANDS, scope=BotCommandScopeChat(chat_id=ADMIN_USER_ID))
    logger.info("Menú de comandos configurado.")


async def _post_shutdown(app: Application) -> None:
    await tg_dl.disconnect()
    await db.disconnect()
    logger.info("Desconectado de MongoDB.")


def main() -> None:
    app = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .concurrent_updates(True)
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
        .build()
    )

    audio_conv = ConversationHandler(
        entry_points=[
            MessageHandler(_MEDIA_FILTER, handle_audio),
            MessageHandler(_URL_FILTER, handle_url),
        ],
        states={
            WAITING_SPEAKERS: [CallbackQueryHandler(handle_speaker_count)],
            WAITING_CUSTOM_SPEAKERS: [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_custom_speaker_input)],
        },
        fallbacks=[],
        per_user=True,
        per_chat=True,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("my_transcriptions", my_transcriptions))
    app.add_handler(CommandHandler("settings", settings))
    app.add_handler(CommandHandler("add_user", add_user))
    app.add_handler(CommandHandler("remove_user", remove_user))
    app.add_handler(CommandHandler("list_users", list_users))
    app.add_handler(CallbackQueryHandler(handle_authorize_callback, pattern="^authorize:"))
    app.add_handler(CallbackQueryHandler(handle_settings_callback, pattern="^cfg:"))
    app.add_handler(CallbackQueryHandler(handle_summary_callback,      pattern="^summary:"))
    app.add_handler(CallbackQueryHandler(handle_summary_past_callback, pattern="^summary_past:"))
    app.add_handler(audio_conv)
    app.add_error_handler(_error_handler)

    logger.info("Bot iniciado. Esperando mensajes...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
