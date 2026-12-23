import asyncio
import io
import json
import logging
import math
import os
import re
import tempfile
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReactionTypeEmoji, ReplyParameters
from telegram.ext import ContextTypes, ConversationHandler
import services.telegram_downloader as tg_dl
from services.transcriber import (
    transcribe_audio_long,
    transcribe_with_segments_long,
    transcriber_supports_diarization,
    transcribe_with_diarization_long,
)
from services.diarizer import diarize, merge_speakers
from db.auth import check_authorized
from db.transcriptions import save_transcription
from db.config import get_config
from services.concurrency import TranscriptionSlot, queued
from services.media import MediaProcessingError, NoAudioStreamError, prepare_audio
from services.video_links import (
    VideoDownloadError,
    download_audio as download_video_audio,
    is_supported_video_url,
    platform_name,
)

logger = logging.getLogger(__name__)

WAITING_SPEAKERS        = 0
WAITING_CUSTOM_SPEAKERS = 1
_SPEAKER_OPTIONS = [1, 2, 3, 4]

_EMOJI_RECEIVED   = "👀"
_EMOJI_PROCESSING = "⚡"
_EMOJI_DONE       = "🎉"
_EMOJI_ERROR      = "😢"


# ── Utilidades ────────────────────────────────────────────────────────────────

async def _react(context: ContextTypes.DEFAULT_TYPE, chat_id: int, msg_id: int, emoji: str) -> None:
    try:
        await context.bot.set_message_reaction(
            chat_id=chat_id,
            message_id=msg_id,
            reaction=[ReactionTypeEmoji(emoji)],
        )
    except Exception as e:
        logger.warning("Reacción fallida (%s): %s", emoji, e)


def _build_md(title: str, text: str, duration_secs: float) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    h, r = divmod(int(duration_secs), 3600)
    m, s = divmod(r, 60)
    dur = f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
    return f"# {title}\n\n**Fecha:** {now}  \n**Duración:** {dur}\n\n---\n\n{text}\n"


def _is_media_doc(message) -> bool:
    doc = message.document
    if not doc:
        return False
    mime = doc.mime_type or ""
    return mime.startswith("audio/") or mime.startswith("video/")


def _get_extension(message) -> str:
    if message.voice:
        return ".ogg"
    if message.video_note:
        return ".mp4"
    if message.video:
        return os.path.splitext(message.video.file_name or "")[1] or ".mp4"
    if message.audio:
        return os.path.splitext(message.audio.file_name or "")[1] or ".mp3"
    if message.document:
        return os.path.splitext(message.document.file_name or "")[1] or ".ogg"
    return ".ogg"


_URL_RE    = re.compile(r'https?://\S+', re.IGNORECASE)
_GDRIVE_RE = re.compile(r'drive\.google\.com/file/d/([a-zA-Z0-9_-]+)')


def _write_file(path: str, data: bytes) -> None:
    with open(path, "wb") as f:
        f.write(data)


def _remove_file(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


_URL_ERROR_MESSAGES = {
    400: "❌ URL inválida (error 400).",
    401: "🔒 El archivo requiere autenticación (error 401). Asegúrate de que sea público.",
    403: "🚫 Acceso denegado (error 403). El archivo está restringido o no es público.",
    404: "❌ El archivo no existe o el enlace es incorrecto (error 404).",
    410: "❌ El archivo ya no está disponible (error 410).",
    429: "⏳ Demasiadas solicitudes. Intenta de nuevo en unos minutos.",
    500: "💥 Error en el servidor de origen (error 500). Intenta más tarde.",
}


async def _validate_url(url: str) -> str | None:
    """Retorna None si la URL es accesible, o un mensaje de error."""
    import httpx
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=15) as client:
            r = await client.head(url)
            # Drive devuelve 200 incluso en páginas de confirmación — no falso positivo
            if r.status_code >= 400:
                return _URL_ERROR_MESSAGES.get(
                    r.status_code,
                    f"❌ No se pudo acceder al archivo (error {r.status_code}).",
                )
    except httpx.TimeoutException:
        return "⏱ El servidor tardó demasiado en responder. Verifica que el enlace sea válido."
    except httpx.TooManyRedirects:
        return "🔄 El enlace tiene demasiadas redirecciones. Usa un enlace de descarga directa."
    except httpx.RequestError:
        return "🌐 No se pudo conectar con la URL. Verifica que el enlace sea correcto y público."
    return None


async def _download_gdrive(file_id: str) -> str:
    """
    Descarga un archivo de Google Drive usando el mecanismo de sesión:
    1. GET viewer → establece cookies
    2. POST a drive.usercontent.google.com → devuelve JSON con downloadUrl (prefijado con )]}'\\n)
    3. GET downloadUrl → stream del archivo
    """
    import httpx

    with tempfile.NamedTemporaryFile(suffix=".audio", delete=False) as tmp:
        tmp_path = tmp.name

    session_headers = {
        "User-Agent": "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:152.0) Gecko/20100101 Firefox/152.0",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://drive.google.com/",
    }

    async with httpx.AsyncClient(
        follow_redirects=True, timeout=300, headers=session_headers
    ) as client:
        # 1. Visitar el visor para obtener cookies de sesión
        await client.get(f"https://drive.google.com/file/d/{file_id}/view?usp=sharing")

        # 2. Solicitar la URL de descarga real
        resp = await client.post(
            "https://drive.usercontent.google.com/uc",
            params={"id": file_id, "export": "download", "auditContext": "forDisplay"},
            headers={
                "X-Drive-First-Party": "DriveViewer",
                "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
                "Origin": "https://drive.google.com",
            },
            content=b"",
        )
        resp.raise_for_status()

        # Google antepone )]}'  para prevenir JSON hijacking — hay que quitarlo
        raw = resp.text
        if raw.startswith(")]}'"):
            raw = raw.split("\n", 1)[1]

        data = json.loads(raw)
        download_url = data.get("downloadUrl")
        if not download_url:
            raise RuntimeError(
                f"Google Drive no devolvió URL de descarga. "
                f"Estado: {data.get('scanResult', 'desconocido')}"
            )

        # 3. Descargar el archivo en stream (acumular en memoria → escribir en executor)
        async with client.stream("GET", download_url) as r:
            r.raise_for_status()
            buf = io.BytesIO()
            async for chunk in r.aiter_bytes(1024 * 1024):
                buf.write(chunk)
        await asyncio.get_running_loop().run_in_executor(None, _write_file, tmp_path, buf.getvalue())

    return tmp_path


async def _download_url(url: str) -> str:
    """Descarga el archivo desde una URL y lo guarda en un archivo temporal."""
    import httpx
    m = _GDRIVE_RE.search(url)
    if m:
        return await _download_gdrive(m.group(1))

    with tempfile.NamedTemporaryFile(suffix=".audio", delete=False) as tmp:
        tmp_path = tmp.name

    async with httpx.AsyncClient(follow_redirects=True, timeout=300) as client:
        async with client.stream("GET", url) as response:
            response.raise_for_status()
            buf = io.BytesIO()
            async for chunk in response.aiter_bytes(1024 * 1024):
                buf.write(chunk)
    await asyncio.get_running_loop().run_in_executor(None, _write_file, tmp_path, buf.getvalue())
    return tmp_path


# ── Handlers ──────────────────────────────────────────────────────────────────

async def _prepare_media_or_reply(message, path: str) -> str | None:
    """Extract audio from a local video, delete the video and return the audio path."""
    loop = asyncio.get_running_loop()
    try:
        audio_path = await loop.run_in_executor(None, prepare_audio, path)
    except NoAudioStreamError:
        logger.info("El archivo no tiene pista de audio: %s", path)
        await loop.run_in_executor(None, _remove_file, path)
        await message.reply_text(
            "El archivo no tiene audio para transcribir.", do_quote=True
        )
        return None
    except MediaProcessingError as e:
        logger.error("No se pudo procesar el audio del archivo: %s", e, exc_info=True)
        await loop.run_in_executor(None, _remove_file, path)
        await message.reply_text(
            "No se pudo extraer el audio del archivo. Inténtalo de nuevo.", do_quote=True
        )
        return None

    if audio_path != path:
        logger.info("Audio extraído del video; eliminando el archivo original")
        await loop.run_in_executor(None, _remove_file, path)
    return audio_path


async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Transcribe audio desde una URL pública (AssemblyAI pasa la URL; Groq descarga primero)."""
    message = update.message
    if not await check_authorized(update, context):
        await message.reply_text(
            "No estás autorizado para usar este bot. Contacta al administrador.",
            do_quote=True,
        )
        return ConversationHandler.END

    match = _URL_RE.search(message.text or "")
    if not match:
        return ConversationHandler.END

    url = match.group(0)
    cfg = await get_config()
    backend = cfg.get("transcriber_backend", "groq")
    video_link = is_supported_video_url(url)
    platform = platform_name(url)

    # Validar URL antes de hacer nada (TikTok/YouTube se resuelven con yt-dlp)
    if not video_link:
        error_msg = await _validate_url(url)
        if error_msg:
            await message.reply_text(error_msg, do_quote=True)
            return ConversationHandler.END

    context.user_data["orig_chat_id"] = message.chat_id
    context.user_data["orig_msg_id"]  = message.message_id
    context.user_data["user_id"]      = update.effective_user.id
    context.user_data["cfg"]          = cfg

    await _react(context, message.chat_id, message.message_id, _EMOJI_RECEIVED)

    # Google Drive no permite descargas directas desde servidores externos (AssemblyAI incluido)
    # → siempre descargamos nosotros para Drive; para otras URLs AssemblyAI lo descarga solo.
    # TikTok y YouTube siempre se descargan localmente con yt-dlp.
    needs_local_download = video_link or backend == "groq" or _GDRIVE_RE.search(url) is not None

    if needs_local_download:
        if video_link:
            await message.reply_text(
                f"⬇️ Descargando audio del video de {platform}...", do_quote=True
            )
            try:
                audio_path = await asyncio.get_running_loop().run_in_executor(
                    None, download_video_audio, url
                )
            except VideoDownloadError as e:
                logger.error("Error descargando %s: %s", platform, e)
                if "sign in to confirm" in str(e).lower():
                    text = (
                        "❌ YouTube pidió verificación anti-bot desde este servidor. "
                        "Hay que cargar cookies de YouTube (YTDLP_COOKIES_FILE)."
                    )
                else:
                    text = (
                        f"❌ No se pudo descargar el video de {platform}. "
                        "Verifica que el enlace sea público y siga disponible."
                    )
                await message.reply_text(text, do_quote=True)
                return ConversationHandler.END
        else:
            await message.reply_text("⬇️ Descargando audio desde la URL...", do_quote=True)
            try:
                audio_path = await _download_url(url)
            except Exception as e:
                logger.error("Error descargando URL: %s", e)
                await message.reply_text(
                    "❌ No se pudo descargar el audio. Asegúrate de que el enlace sea público y directo.",
                    do_quote=True,
                )
                return ConversationHandler.END
    else:
        # URL directa (Dropbox, S3, etc.) — AssemblyAI descarga desde sus servidores
        audio_path = url

    if needs_local_download:
        audio_path = await _prepare_media_or_reply(message, audio_path)
        if audio_path is None:
            return ConversationHandler.END

    context.user_data["audio_path"] = audio_path

    if not cfg["diarization_enabled"]:
        await _react(context, message.chat_id, message.message_id, _EMOJI_PROCESSING)
        path = context.user_data.pop("audio_path")
        await _process_and_send(context, path, num_speakers=1)
        return ConversationHandler.END

    keyboard = [
        [InlineKeyboardButton(f"{n} {'hablante' if n == 1 else 'hablantes'}", callback_data=str(n))
         for n in _SPEAKER_OPTIONS],
        [InlineKeyboardButton("✏️ Otro número...", callback_data="custom")],
    ]
    await message.reply_text(
        "¿Cuántos hablantes hay en el audio?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        do_quote=True,
    )
    return WAITING_SPEAKERS

async def handle_audio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    message = update.message

    if not await check_authorized(update, context):
        await message.reply_text(
            "No estás autorizado para usar este bot. Contacta al administrador.",
            do_quote=True,
        )
        return ConversationHandler.END

    media = (
        message.voice
        or message.audio
        or message.video
        or message.video_note
        or (message.document if _is_media_doc(message) else None)
    )

    if media is None:
        await message.reply_text(
            "Por favor, envía una nota de voz, un audio o un video.", do_quote=True
        )
        return ConversationHandler.END

    cfg = await get_config()
    context.user_data["orig_chat_id"] = message.chat_id
    context.user_data["orig_msg_id"]  = message.message_id
    context.user_data["user_id"]      = update.effective_user.id
    context.user_data["cfg"]          = cfg

    await _react(context, message.chat_id, message.message_id, _EMOJI_RECEIVED)

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=_get_extension(message), delete=False) as tmp:
            tmp_path = tmp.name
        await tg_dl.download(media.file_id, tmp_path)
    except Exception as e:
        logger.error("Error descargando archivo de Telegram: %s", e, exc_info=True)
        if tmp_path:
            await asyncio.get_running_loop().run_in_executor(None, _remove_file, tmp_path)
        await message.reply_text("❌ Error al descargar el archivo. Inténtalo de nuevo.", do_quote=True)
        return ConversationHandler.END

    audio_path = await _prepare_media_or_reply(message, tmp_path)
    if audio_path is None:
        return ConversationHandler.END
    context.user_data["audio_path"] = audio_path

    if not cfg["diarization_enabled"]:
        await _react(context, message.chat_id, message.message_id, _EMOJI_PROCESSING)
        tmp_path = context.user_data.pop("audio_path")
        await _process_and_send(context, tmp_path, num_speakers=1)
        return ConversationHandler.END

    keyboard = [
        [InlineKeyboardButton(f"{n} {'hablante' if n == 1 else 'hablantes'}", callback_data=str(n))
         for n in _SPEAKER_OPTIONS],
        [InlineKeyboardButton("✏️ Otro número...", callback_data="custom")],
    ]
    await message.reply_text(
        "¿Cuántos hablantes hay en el audio?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        do_quote=True,
    )
    return WAITING_SPEAKERS


async def handle_speaker_count(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "custom":
        await query.edit_message_text("Escribe el número de hablantes:")
        return WAITING_CUSTOM_SPEAKERS

    num_speakers = int(query.data)
    try:
        await query.message.delete()
    except Exception:
        pass

    orig_chat_id = context.user_data.get("orig_chat_id")
    orig_msg_id  = context.user_data.get("orig_msg_id")
    await _react(context, orig_chat_id, orig_msg_id, _EMOJI_PROCESSING)

    tmp_path = context.user_data.pop("audio_path", None)
    try:
        await _process_and_send(context, tmp_path, num_speakers=num_speakers)
    except Exception as e:
        logger.error("Error inesperado en handle_speaker_count: %s", e, exc_info=True)
        await context.bot.send_message(
            chat_id=orig_chat_id,
            text="❌ Ocurrió un error inesperado. Inténtalo de nuevo.",
            reply_parameters=ReplyParameters(message_id=orig_msg_id),
        )
    return ConversationHandler.END


async def handle_custom_speaker_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.message.text or "").strip()

    if not text.isdigit() or int(text) < 1:
        await update.message.reply_text(
            "Por favor, escribe un número entero mayor a 0.", do_quote=True
        )
        return WAITING_CUSTOM_SPEAKERS

    num_speakers = int(text)
    try:
        await update.message.delete()
    except Exception:
        pass

    orig_chat_id = context.user_data.get("orig_chat_id")
    orig_msg_id  = context.user_data.get("orig_msg_id")
    await _react(context, orig_chat_id, orig_msg_id, _EMOJI_PROCESSING)

    tmp_path = context.user_data.pop("audio_path", None)
    try:
        await _process_and_send(context, tmp_path, num_speakers=num_speakers)
    except Exception as e:
        logger.error("Error inesperado en handle_custom_speaker_input: %s", e, exc_info=True)
        await context.bot.send_message(
            chat_id=orig_chat_id,
            text="❌ Ocurrió un error inesperado. Inténtalo de nuevo.",
            reply_parameters=ReplyParameters(message_id=orig_msg_id),
        )
    return ConversationHandler.END


async def _process_and_send(
    context: ContextTypes.DEFAULT_TYPE,
    tmp_path: str,
    num_speakers: int,
) -> None:
    orig_chat_id = context.user_data.get("orig_chat_id")
    orig_msg_id  = context.user_data.get("orig_msg_id")
    user_id      = context.user_data.get("user_id")
    cfg          = context.user_data.get("cfg") or {}

    async with TranscriptionSlot() as slot:
        if slot.waited:
            en_cola = queued()
            await context.bot.send_message(
                chat_id=orig_chat_id,
                text=f"⏳ Hay {en_cola} transcripción(es) en proceso. Tu audio está en cola, te aviso cuando esté listo.",
                reply_parameters=ReplyParameters(message_id=orig_msg_id),
            )
        await _transcribe(context, tmp_path, num_speakers, orig_chat_id, orig_msg_id, user_id, cfg)


async def _transcribe(
    context: ContextTypes.DEFAULT_TYPE,
    tmp_path: str,
    num_speakers: int,
    orig_chat_id: int,
    orig_msg_id: int,
    user_id: int | None,
    cfg: dict,
) -> None:
    backend             = cfg.get("transcriber_backend", "groq")
    diarization_enabled = cfg.get("diarization_enabled", True)
    aai_diarization     = cfg.get("assemblyai_diarization", True)

    extracted_path: str | None = None

    try:
        from services.chunker import get_duration, CHUNK_SECONDS
        is_url = tmp_path.startswith("http")
        audio_path = tmp_path
        if not is_url:
            audio_path = await asyncio.get_running_loop().run_in_executor(None, prepare_audio, tmp_path)
            if audio_path != tmp_path:
                extracted_path = audio_path

        # ffprobe no puede medir URLs de servicios externos — se omite para URLs
        if is_url:
            duration = 0.0
        else:
            duration = await asyncio.get_running_loop().run_in_executor(None, get_duration, audio_path)
        num_chunks = 1 if is_url else math.ceil(duration / CHUNK_SECONDS)

        if num_chunks > 1:
            logger.info("Audio largo (~%d min) en %d fragmentos", int(duration / 60), num_chunks)

        diarization_used = False
        if diarization_enabled and num_speakers > 1:
            if transcriber_supports_diarization(backend) and aai_diarization:
                text = await transcribe_with_diarization_long(audio_path, backend, num_speakers)
            else:
                segments, speakers = await asyncio.gather(
                    transcribe_with_segments_long(audio_path, backend),
                    diarize(audio_path, num_speakers=num_speakers),
                )
                text = merge_speakers(segments, speakers)
            title = "Transcripción con Hablantes"
            diarization_used = True
        else:
            text  = await transcribe_audio_long(audio_path, backend)
            title = "Transcripción"

        if not text:
            await context.bot.send_message(
                chat_id=orig_chat_id,
                text="No se pudo extraer texto del audio.",
                reply_parameters=ReplyParameters(message_id=orig_msg_id),
            )
            await _react(context, orig_chat_id, orig_msg_id, _EMOJI_ERROR)
            return

        md_content = _build_md(title, text, duration)
        filename   = f"transcripcion_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
        document   = io.BytesIO(md_content.encode("utf-8"))

        await context.bot.send_document(
            chat_id=orig_chat_id,
            document=document,
            filename=filename,
            reply_parameters=ReplyParameters(message_id=orig_msg_id),
        )
        await _react(context, orig_chat_id, orig_msg_id, _EMOJI_DONE)

        # Ofrecer resumen
        context.user_data["pending_summary"] = text
        await context.bot.send_message(
            chat_id=orig_chat_id,
            text="¿Quieres un resumen con los puntos más importantes?",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ Sí, resumir", callback_data="summary:yes"),
                InlineKeyboardButton("❌ No gracias",  callback_data="summary:no"),
            ]]),
            reply_parameters=ReplyParameters(message_id=orig_msg_id),
        )

        if user_id:
            try:
                await save_transcription(
                    user_id=user_id,
                    filename=filename,
                    content=md_content,
                    duration_seconds=duration,
                    num_speakers=num_speakers,
                    transcriber_backend=backend,
                    diarization_used=diarization_used,
                )
            except Exception as db_err:
                logger.warning("No se pudo guardar transcripción en DB: %s", db_err)

    except NoAudioStreamError:
        logger.info("El archivo no tiene pista de audio: %s", tmp_path)
        await context.bot.send_message(
            chat_id=orig_chat_id,
            text="El archivo no tiene audio para transcribir.",
            reply_parameters=ReplyParameters(message_id=orig_msg_id),
        )
        await _react(context, orig_chat_id, orig_msg_id, _EMOJI_ERROR)
    except MediaProcessingError as e:
        logger.error("No se pudo procesar el audio del archivo: %s", e, exc_info=True)
        await context.bot.send_message(
            chat_id=orig_chat_id,
            text="No se pudo extraer el audio del archivo. Inténtalo de nuevo.",
            reply_parameters=ReplyParameters(message_id=orig_msg_id),
        )
        await _react(context, orig_chat_id, orig_msg_id, _EMOJI_ERROR)
    except Exception as e:
        logger.error("Error procesando audio: %s", e, exc_info=True)
        await context.bot.send_message(
            chat_id=orig_chat_id,
            text="Ocurrió un error al procesar el audio. Inténtalo de nuevo.",
            reply_parameters=ReplyParameters(message_id=orig_msg_id),
        )
        await _react(context, orig_chat_id, orig_msg_id, _EMOJI_ERROR)
    finally:
        loop = asyncio.get_running_loop()
        if extracted_path:
            await loop.run_in_executor(None, _remove_file, extracted_path)
        if tmp_path and not tmp_path.startswith("http"):
            await loop.run_in_executor(None, _remove_file, tmp_path)
