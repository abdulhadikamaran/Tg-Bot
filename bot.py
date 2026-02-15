"""
Telegram Group Mention Bot — Main Entry Point.

Collects group members passively and lets admins mention everyone
using the stealth "Trojan Horse" ghost-tagging strategy.

Commands:
    /start  — Welcome message (also fetches admins on first run).
    /setup  — Admin-only: send opt-in button for silent members.
    /all    — Admin-only: mention every stored member (with cooldown).
"""

import asyncio
import logging
import time
from typing import Dict

from telegram import (
    Bot,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import BOT_TOKEN, COOLDOWN_SECONDS
from database import (
    init_db,
    member_count,
    get_valid_members,
    remove_member,
    upsert_member,
)
from mention import send_mentions

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    format="%(asctime)s | %(name)-18s | %(levelname)-7s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("bot")

# Cooldown tracker:  chat_id → last_use_timestamp
_cooldowns: Dict[int, float] = {}


# ===================================================================
# Helper: admin check
# ===================================================================
async def _is_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    """Return True if user_id is an admin or creator in chat_id."""
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ("administrator", "creator")
    except Exception:
        return False


# ===================================================================
# /start — Welcome & initial admin fetch
# ===================================================================
async def start_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start in a group: greet and fetch existing admins."""
    chat = update.effective_chat
    if chat is None or chat.type == "private":
        if update.message:
            await update.message.reply_text(
                "👋 Add me to a group and make me admin to get started!"
            )
        return

    # Fetch admins and store them
    try:
        admins = await ctx.bot.get_chat_administrators(chat.id)
        for admin in admins:
            user = admin.user
            if not user.is_bot:
                upsert_member(user.id, chat.id, user.username, user.first_name)
        logger.info("Stored %d admins for chat %s", len(admins), chat.id)
    except Exception as e:
        logger.error("Could not fetch admins: %s", e)

    if update.message:
        count = member_count(chat.id)
        await update.message.reply_text(
            f"✅ Bot is active!\n"
            f"📊 {count} members tracked so far.\n\n"
            f"Use /setup to let silent members opt-in.\n"
            f"Use /all to mention everyone (admin only)."
        )


# ===================================================================
# /setup — Opt-in button for silent members
# ===================================================================
async def setup_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin-only: send an inline button so silent users can opt in."""
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or user is None or chat.type == "private":
        return

    if not await _is_admin(ctx.bot, chat.id, user.id):
        if update.message:
            await update.message.reply_text("⛔ Only admins can use /setup.")
        return

    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔔 Enable Notifications", callback_data="optin")]]
    )

    if update.message:
        msg = await update.message.reply_text(
            "🔔 <b>Tap the button below to receive group-wide mentions!</b>",
            reply_markup=keyboard,
            parse_mode="HTML",
        )
        # Try to pin the message
        try:
            await ctx.bot.pin_chat_message(
                chat_id=chat.id, message_id=msg.message_id, disable_notification=True
            )
        except Exception:
            pass  # Bot may lack pin permission


# ===================================================================
# Opt-in callback
# ===================================================================
async def optin_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the opt-in button click."""
    query = update.callback_query
    if query is None:
        return
    await query.answer()

    user = query.from_user
    chat = update.effective_chat
    if user is None or chat is None:
        return

    upsert_member(user.id, chat.id, user.username, user.first_name)
    await query.answer("✅ You will now receive group mentions!", show_alert=True)
    logger.info("Opt-in: %s (%s) in chat %s", user.first_name, user.id, chat.id)


# ===================================================================
# /all — Mention everyone
# ===================================================================
async def all_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin-only: trigger stealth mentions for all stored members."""
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or user is None or chat.type == "private":
        return

    # --- Admin check ---
    if not await _is_admin(ctx.bot, chat.id, user.id):
        if update.message:
            await update.message.reply_text("⛔ Only admins can use /all.")
        return

    # --- Cooldown check ---
    now = time.time()
    last_used = _cooldowns.get(chat.id, 0)
    remaining = COOLDOWN_SECONDS - (now - last_used)
    if remaining > 0:
        mins = int(remaining // 60)
        secs = int(remaining % 60)
        if update.message:
            await update.message.reply_text(
                f"⏳ Cooldown active. Try again in {mins}m {secs}s."
            )
        return

    # --- Fetch members ---
    rows = get_valid_members(chat.id)
    if not rows:
        if update.message:
            await update.message.reply_text(
                "📭 No members stored yet. Ask members to send a message "
                "or use /setup so they can opt in."
            )
        return

    members = [
        {"user_id": r["user_id"], "username": r["username"], "first_name": r["first_name"]}
        for r in rows
    ]

    # --- Send mentions ---
    if update.message:
        await update.message.reply_text(
            f"📢 Mentioning {len(members)} members…"
        )

    sent = await send_mentions(ctx.bot, chat.id, members)
    _cooldowns[chat.id] = time.time()

    logger.info(
        "/all executed by %s in chat %s — %d batches sent for %d members",
        user.id,
        chat.id,
        sent,
        len(members),
    )


# ===================================================================
# Passive member collection: any group message
# ===================================================================
async def track_message(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Track every user who sends a message in the group."""
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or user is None or user.is_bot:
        return
    if chat.type == "private":
        return

    upsert_member(user.id, chat.id, user.username, user.first_name)


# ===================================================================
# Member join / leave events
# ===================================================================
async def track_new_member(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Track users when they join the group."""
    if update.message and update.message.new_chat_members:
        chat = update.effective_chat
        if chat is None:
            return
        for user in update.message.new_chat_members:
            if not user.is_bot:
                upsert_member(user.id, chat.id, user.username, user.first_name)
                logger.info("Joined: %s (%s) in chat %s", user.first_name, user.id, chat.id)


async def track_left_member(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Remove users when they leave the group."""
    if update.message and update.message.left_chat_member:
        chat = update.effective_chat
        user = update.message.left_chat_member
        if chat is None or user is None:
            return
        if not user.is_bot:
            remove_member(user.id, chat.id)
            logger.info("Left: %s (%s) in chat %s", user.first_name, user.id, chat.id)


# ===================================================================
# Main
# ===================================================================
def main() -> None:
    """Initialize and start the bot."""
    # Ensure database is ready
    init_db()
    logger.info("Database initialized.")

    # Build application
    app = Application.builder().token(BOT_TOKEN).build()

    # Register handlers (order matters — commands before generic message)
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("setup", setup_command))
    app.add_handler(CommandHandler("all", all_command))
    app.add_handler(CallbackQueryHandler(optin_callback, pattern="^optin$"))

    # Member join/leave (using message-based events)
    app.add_handler(
        MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, track_new_member)
    )
    app.add_handler(
        MessageHandler(filters.StatusUpdate.LEFT_CHAT_MEMBER, track_left_member)
    )

    # Passive message tracking (catch-all for text in groups)
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS,
            track_message,
        )
    )

    logger.info("🚀 Bot starting… Press Ctrl+C to stop.")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
