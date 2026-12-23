import io
import logging
from datetime import datetime
from telegram import Update
from telegram.ext import ContextTypes
from services.summarizer import summarize, estimate_wait_minutes
from db.transcriptions import get_transcription_by_id

logger = logging.getLogger(__name__)


def _wait_msg(text: str) -> str:
    mins = estimate_wait_minutes(text)
    if mins == 0:
        return "⏳ Generando resumen, un momento..."
    return (
        f"⏳ La transcripción es larga, se procesará en partes.\n"
        f"Tiempo estimado: ~{mins} min. Te aviso cuando esté listo."
    )


async def handle_summary_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    action = query.data.split(":", 1)[1]  # "yes" | "no"

    if action == "no":
        try:
            await query.edit_message_text("👍 De acuerdo.")
        except Exception:
            pass
        return

    text = context.user_data.get("pending_summary")
    chat_id = context.user_data.get("orig_chat_id") or query.message.chat_id

    if not text:
        await query.edit_message_text("❌ No hay transcripción disponible.")
        return

    try:
        await query.edit_message_text(_wait_msg(text))
    except Exception:
        pass

    try:
        summary = await summarize(text)

        filename = f"resumen_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
        await context.bot.send_document(
            chat_id=chat_id,
            document=io.BytesIO(summary.encode("utf-8")),
            filename=filename,
            caption="📋 Resumen generado",
        )

        try:
            await query.edit_message_text("✅ Resumen listo.")
        except Exception:
            pass

        context.user_data.pop("pending_summary", None)

    except Exception as e:
        logger.error("Error generando resumen: %s", e, exc_info=True)
        await context.bot.send_message(
            chat_id=chat_id,
            text="❌ Error al generar el resumen. Inténtalo de nuevo.",
        )


async def handle_summary_past_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    transcription_id = query.data.split(":", 1)[1]
    chat_id = query.message.chat_id

    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass

    try:
        record = await get_transcription_by_id(transcription_id)
        if not record or not record.get("content"):
            await context.bot.send_message(chat_id=chat_id, text="❌ No se encontró la transcripción.")
            return

        await context.bot.send_message(chat_id=chat_id, text=_wait_msg(record["content"]))

        summary = await summarize(record["content"])

        filename = f"resumen_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
        await context.bot.send_document(
            chat_id=chat_id,
            document=io.BytesIO(summary.encode("utf-8")),
            filename=filename,
            caption=f"📋 Resumen de `{record['filename']}`",
            parse_mode="Markdown",
        )

    except Exception as e:
        logger.error("Error generando resumen de transcripción pasada: %s", e, exc_info=True)
        await context.bot.send_message(chat_id=chat_id, text="❌ Error al generar el resumen. Inténtalo de nuevo.")
