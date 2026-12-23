import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import ADMIN_USER_ID
from db.users import upsert_user, is_user_authorized
from db.transcriptions import get_user_transcriptions

logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    is_new = False
    try:
        is_new = await upsert_user(user.id, user.username, user.first_name)
    except Exception as e:
        logger.warning("No se pudo guardar usuario en DB: %s", e)

    await update.message.reply_text(
        "Hola! Envíame un mensaje de voz, un archivo de audio o un video y lo transcribiré para ti.\n\n"
        "Si aún no tienes acceso, contacta al administrador del bot.",
        do_quote=True,
    )

    # Notificar al admin solo cuando el usuario se registra por primera vez
    if is_new and user.id != ADMIN_USER_ID:
        username_str = f"@{user.username}" if user.username else "sin username"
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Autorizar", callback_data=f"authorize:{user.id}"),
        ]])
        try:
            await context.bot.send_message(
                chat_id=ADMIN_USER_ID,
                text=(
                    f"👤 *Nuevo usuario registrado:*\n\n"
                    f"• Nombre: {user.first_name}\n"
                    f"• Username: {username_str}\n"
                    f"• ID: `{user.id}`"
                ),
                parse_mode="Markdown",
                reply_markup=keyboard,
            )
        except Exception as e:
            logger.warning("No se pudo notificar al admin: %s", e)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Comandos disponibles:\n"
        "/start - Iniciar el bot\n"
        "/help - Mostrar esta ayuda\n"
        "/my_transcriptions - Ver tus últimas transcripciones\n\n"
        "Simplemente envía un audio, una nota de voz o un video y recibirás la transcripción en formato .md.",
        do_quote=True,
    )


async def my_transcriptions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id

    if not await is_user_authorized(user_id) and user_id != ADMIN_USER_ID:
        await update.message.reply_text(
            "No estás autorizado para usar este bot.", do_quote=True
        )
        return

    try:
        records = await get_user_transcriptions(user_id, limit=10)
    except Exception as e:
        logger.error("Error al obtener transcripciones: %s", e)
        await update.message.reply_text("Error al consultar transcripciones.", do_quote=True)
        return

    if not records:
        await update.message.reply_text("No tienes transcripciones guardadas aún.", do_quote=True)
        return

    await update.message.reply_text(
        f"📄 *Tus últimas {len(records)} transcripciones:*",
        parse_mode="Markdown",
        do_quote=True,
    )

    for i, r in enumerate(records, start=1):
        date    = r["created_at"].strftime("%Y-%m-%d %H:%M")
        dur     = int(r.get("duration_seconds", 0))
        m, s    = divmod(dur, 60)
        backend  = r.get("transcriber_backend", "?")
        speakers = r.get("num_speakers", 1)

        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("📋 Resumir", callback_data=f"summary_past:{r['_id']}"),
        ]])
        await update.message.reply_text(
            f"`{r['filename']}`\n"
            f"📅 {date} · ⏱ {m}:{s:02d} · 🎙 {speakers} hablante(s) · {backend}",
            parse_mode="Markdown",
            reply_markup=keyboard,
        )
