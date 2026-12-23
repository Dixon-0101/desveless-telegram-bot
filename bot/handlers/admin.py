import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import ADMIN_USER_ID
from db.users import authorize_user, deauthorize_user, get_all_users

logger = logging.getLogger(__name__)


def _is_admin(update: Update) -> bool:
    return update.effective_user.id == ADMIN_USER_ID


async def add_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await update.message.reply_text("No tienes permiso para usar este comando.", do_quote=True)
        return

    if not context.args:
        await update.message.reply_text("Uso: /add_user <user_id>", do_quote=True)
        return

    try:
        user_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("ID de usuario inválido. Debe ser un número.", do_quote=True)
        return

    found = await authorize_user(user_id)
    if found:
        await update.message.reply_text(f"✅ Usuario {user_id} autorizado.", do_quote=True)
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="✅ Tu acceso ha sido aprobado. Ya puedes enviar audios para transcribir.",
            )
        except Exception:
            pass
    else:
        await update.message.reply_text(
            f"Usuario {user_id} no encontrado. Pídele que envíe /start primero.",
            do_quote=True,
        )


async def remove_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await update.message.reply_text("No tienes permiso para usar este comando.", do_quote=True)
        return

    if not context.args:
        await update.message.reply_text("Uso: /remove_user <user_id>", do_quote=True)
        return

    try:
        user_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("ID de usuario inválido. Debe ser un número.", do_quote=True)
        return

    found = await deauthorize_user(user_id)
    if found:
        await update.message.reply_text(f"🚫 Usuario {user_id} desautorizado.", do_quote=True)
    else:
        await update.message.reply_text(f"Usuario {user_id} no encontrado.", do_quote=True)


async def list_users(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update):
        await update.message.reply_text("No tienes permiso para usar este comando.", do_quote=True)
        return

    users = await get_all_users()
    if not users:
        await update.message.reply_text("No hay usuarios registrados.", do_quote=True)
        return

    pending   = [u for u in users if not u.get("is_authorized") and u["user_id"] != ADMIN_USER_ID]
    authorized = [u for u in users if u.get("is_authorized") or u["user_id"] == ADMIN_USER_ID]

    lines = []

    if pending:
        lines.append(f"🔒 *Pendientes de autorización ({len(pending)}):*\n")
        for u in pending:
            uid   = u["user_id"]
            name  = u.get("first_name", "?")
            uname = f" (@{u['username']})" if u.get("username") else ""
            date  = u["created_at"].strftime("%Y-%m-%d %H:%M") if u.get("created_at") else "?"
            lines.append(f"• `{uid}` — {name}{uname}\n  📅 {date}")
        lines.append("")

    if authorized:
        lines.append(f"✅ *Autorizados ({len(authorized)}):*\n")
        for u in authorized:
            uid   = u["user_id"]
            name  = u.get("first_name", "?")
            uname = f" (@{u['username']})" if u.get("username") else ""
            admin_tag = " 👑" if uid == ADMIN_USER_ID else ""
            lines.append(f"• `{uid}` — {name}{uname}{admin_tag}")

    # Botones de autorización rápida para pendientes
    keyboard = None
    if pending:
        buttons = [
            [InlineKeyboardButton(
                f"✅ {u.get('first_name', u['user_id'])}",
                callback_data=f"authorize:{u['user_id']}",
            )]
            for u in pending
        ]
        keyboard = InlineKeyboardMarkup(buttons)

    await update.message.reply_text(
        "\n".join(lines),
        parse_mode="Markdown",
        reply_markup=keyboard,
        do_quote=True,
    )


async def handle_authorize_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if update.effective_user.id != ADMIN_USER_ID:
        await query.answer("No tienes permiso.", show_alert=True)
        return

    user_id = int(query.data.split(":")[1])
    found = await authorize_user(user_id)

    if found:
        original = query.message.text or ""
        await query.edit_message_text(
            original + "\n\n✅ *Autorizado*",
            parse_mode="Markdown",
        )
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="✅ Tu acceso ha sido aprobado. Ya puedes enviar audios para transcribir.",
            )
        except Exception as e:
            logger.warning("No se pudo notificar al usuario %s: %s", user_id, e)
    else:
        await query.edit_message_text(
            f"⚠️ Usuario {user_id} no encontrado en la base de datos.\n"
            "Pídele que envíe /start primero.",
        )
