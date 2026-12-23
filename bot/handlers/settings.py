import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import ADMIN_USER_ID
from db.config import get_config, set_config_value

logger = logging.getLogger(__name__)

_WHISPER_MODELS   = ["whisper-large-v3-turbo", "whisper-large-v3"]
_CONCURRENCY_OPTS = [1, 2, 3, 5]


def _btn(label: str, key: str, value, current) -> InlineKeyboardButton:
    active = current == value if not isinstance(value, bool) else current == value
    prefix = "◉ " if active else ""
    return InlineKeyboardButton(f"{prefix}{label}", callback_data=f"cfg:{key}:{value}")


async def _settings_keyboard(cfg: dict) -> InlineKeyboardMarkup:
    backend = cfg["transcriber_backend"]
    model   = cfg["whisper_model"]
    diar    = cfg["diarization_enabled"]
    aai     = cfg["assemblyai_diarization"]
    conc    = int(cfg.get("max_concurrent_transcriptions", 3))

    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎙 Backend de transcripción", callback_data="cfg:noop")],
        [
            _btn("Groq",       "transcriber_backend", "groq",       backend),
            _btn("AssemblyAI", "transcriber_backend", "assemblyai", backend),
        ],
        [InlineKeyboardButton("📝 Modelo Whisper (solo Groq)", callback_data="cfg:noop")],
        [_btn(m.replace("whisper-", ""), "whisper_model", m, model) for m in _WHISPER_MODELS],
        [InlineKeyboardButton("👥 Diarización (hablantes)", callback_data="cfg:noop")],
        [
            _btn("Activada",    "diarization_enabled", True,  diar),
            _btn("Desactivada", "diarization_enabled", False, diar),
        ],
        [InlineKeyboardButton("🏷 Diarización nativa AssemblyAI", callback_data="cfg:noop")],
        [
            _btn("Activada",    "assemblyai_diarization", True,  aai),
            _btn("Desactivada", "assemblyai_diarization", False, aai),
        ],
        [InlineKeyboardButton("⚡ Transcripciones simultáneas", callback_data="cfg:noop")],
        [_btn(str(n), "max_concurrent_transcriptions", n, conc) for n in _CONCURRENCY_OPTS],
    ])


def _config_text(cfg: dict) -> str:
    from services.concurrency import active, queued
    backend = cfg["transcriber_backend"].capitalize()
    model   = cfg["whisper_model"]
    diar    = "✅ Activada" if cfg["diarization_enabled"] else "❌ Desactivada"
    aai     = "✅ Activada" if cfg["assemblyai_diarization"] else "❌ Desactivada"
    conc    = int(cfg.get("max_concurrent_transcriptions", 3))
    return (
        f"⚙️ *Configuración del Bot*\n\n"
        f"Backend: `{backend}`\n"
        f"Modelo Whisper: `{model}`\n"
        f"Diarización: {diar}\n"
        f"Diarización AssemblyAI: {aai}\n"
        f"Transcripciones simultáneas: `{conc}` "
        f"_(activas: {active()}, en cola: {queued()})_"
    )


async def settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user.id != ADMIN_USER_ID:
        await update.message.reply_text("No tienes permiso para usar este comando.", do_quote=True)
        return

    cfg      = await get_config()
    keyboard = await _settings_keyboard(cfg)
    await update.message.reply_text(
        _config_text(cfg),
        parse_mode="Markdown",
        reply_markup=keyboard,
        do_quote=True,
    )


async def handle_settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if update.effective_user.id != ADMIN_USER_ID:
        await query.answer("No tienes permiso.", show_alert=True)
        return

    _, key, raw_value = query.data.split(":", 2)

    if key == "noop":
        return

    # Convertir al tipo correcto
    if raw_value == "True":
        value = True
    elif raw_value == "False":
        value = False
    elif raw_value.isdigit():
        value = int(raw_value)
    else:
        value = raw_value

    await set_config_value(key, value)

    cfg      = await get_config()
    keyboard = await _settings_keyboard(cfg)
    await query.edit_message_text(
        _config_text(cfg),
        parse_mode="Markdown",
        reply_markup=keyboard,
    )
