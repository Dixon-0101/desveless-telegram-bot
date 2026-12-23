from telegram import Update
from telegram.ext import ContextTypes
from config import ADMIN_USER_ID
from db.users import is_user_authorized


async def check_authorized(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user_id = update.effective_user.id
    if user_id == ADMIN_USER_ID:
        return True
    return await is_user_authorized(user_id)
