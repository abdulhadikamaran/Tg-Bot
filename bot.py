"""
Telegram Group Mention Bot — Main Entry Point.

Collects group members passively and lets admins (or everyone)
mention all members using the stealth "Trojan Horse" ghost-tagging strategy.

Triggers:
    @everyone  — Mention every stored member (permission depends on group setting).
    /setup     — Admin-only: send opt-in button for silent members.
    /settings  — Owner/admin: toggle who can use @everyone.
    /stats     — Show group member stats.
    /help      — Show help message in Kurdish Sorani.

Auto-setup: When the bot joins a group it automatically fetches admins,
             sends the opt-in button, and pins it.
"""

import logging
import re

from telegram import (
    Bot,
    ChatMemberUpdated,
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

from config import BOT_TOKEN
from database import (
    get_admin_only,
    get_valid_members,
    init_db,
    member_count,
    remove_member,
    set_admin_only,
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


async def _is_owner(bot: Bot, chat_id: int, user_id: int) -> bool:
    """Return True if user_id is the group owner (creator)."""
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status == "creator"
    except Exception:
        return False


# ===================================================================
# Helper: send opt-in button + pin (Kurdish Sorani)
# ===================================================================
async def _send_optin_button(bot: Bot, chat_id: int) -> None:
    """Send the opt-in inline button and try to pin it."""
    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton("📣 ئاگاداریەکان چالاک بکە", callback_data="optin")]]
    )
    msg = await bot.send_message(
        chat_id=chat_id,
        text="📣 <b>دوگمەکە دابگرە بۆ ئەوەی ئاگاداری گرووپ وەربگریت!</b>",
        reply_markup=keyboard,
        parse_mode="HTML",
    )
    try:
        await bot.pin_chat_message(
            chat_id=chat_id, message_id=msg.message_id, disable_notification=True
        )
    except Exception:
        pass  # Bot may lack pin permission


# ===================================================================
# Auto-setup: bot added to a group
# ===================================================================
async def bot_added_to_group(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """When the bot is added to a group, auto-fetch admins and send opt-in."""
    result: ChatMemberUpdated | None = update.my_chat_member
    if result is None:
        return

    old_status = result.old_chat_member.status
    new_status = result.new_chat_member.status

    if new_status == "administrator" and old_status != "administrator":
        chat_id = result.chat.id
        logger.info("Bot promoted to admin in chat %s — running auto-setup.", chat_id)

        # Fetch and store admins
        try:
            admins = await ctx.bot.get_chat_administrators(chat_id)
            for admin in admins:
                user = admin.user
                if not user.is_bot:
                    upsert_member(user.id, chat_id, user.username, user.first_name)
            logger.info("Stored %d admins for chat %s", len(admins), chat_id)
        except Exception as e:
            logger.error("Could not fetch admins: %s", e)

        # Send opt-in button + pin
        try:
            await _send_optin_button(ctx.bot, chat_id)
            logger.info("Opt-in button sent and pinned in chat %s", chat_id)
        except Exception as e:
            logger.error("Could not send opt-in button: %s", e)


# ===================================================================
# /setup — Manual opt-in button (backup)
# ===================================================================
async def setup_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin-only: manually re-send the opt-in button."""
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or user is None or chat.type == "private":
        return

    if not await _is_admin(ctx.bot, chat.id, user.id):
        if update.message:
            await update.message.reply_text("⛔ تەنها ئەدمینەکان دەتوانن /setup بەکاربهێنن.")
        return

    await _send_optin_button(ctx.bot, chat.id)


# ===================================================================
# /help — Kurdish Sorani help message
# ===================================================================
async def help_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Show help message in Kurdish Sorani."""
    if update.message:
        await update.message.reply_text(
            "📣 <b>یارمەتی بۆت</b>\n\n"
            "• <code>@everyone</code> — ئاگادارکردنەوەی هەموو ئەندامەکان\n"
            "   نموونە: <code>@everyone وەرن پابجی!</code>\n\n"
            "• /setup — دووبارە ناردنی دوگمەی تۆمارکردن\n"
            "• /stats — ئامارەکانی گرووپ\n"
            "• /settings — ڕێکخستنی مۆڵەتی @everyone\n"
            "   (تەنها ئەدمین یان هەموو ئەندامەکان)\n\n"
            "• /help — ئەم پەیامە",
            parse_mode="HTML",
        )


# ===================================================================
# /stats — Group member stats
# ===================================================================
async def stats_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Show group stats: how many members are tracked."""
    chat = update.effective_chat
    if chat is None or chat.type == "private":
        if update.message:
            await update.message.reply_text("ئەم فەرمانە تەنها لە گرووپ کار دەکات.")
        return

    count = member_count(chat.id)
    admin_only = get_admin_only(chat.id)
    mode = "تەنها ئەدمین" if admin_only else "هەموو ئەندامەکان"

    if update.message:
        await update.message.reply_text(
            f"📊 <b>ئاماری گرووپ</b>\n\n"
            f"👥 ئەندامە تۆمارکراوەکان: <b>{count}</b>\n"
            f"🔐 مۆڵەتی @everyone: <b>{mode}</b>",
            parse_mode="HTML",
        )


# ===================================================================
# /settings — Toggle admin-only / everyone mode
# ===================================================================
async def settings_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin-only: toggle who can use @everyone."""
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or user is None or chat.type == "private":
        return

    if not await _is_admin(ctx.bot, chat.id, user.id):
        if update.message:
            await update.message.reply_text("⛔ تەنها ئەدمینەکان دەتوانن ڕێکخستنەکان بگۆڕن.")
        return

    admin_only = get_admin_only(chat.id)
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🔐 تەنها ئەدمین" + (" ✅" if admin_only else ""),
                callback_data="perm_admin",
            ),
            InlineKeyboardButton(
                "👥 هەموو ئەندامەکان" + (" ✅" if not admin_only else ""),
                callback_data="perm_all",
            ),
        ]
    ])

    if update.message:
        await update.message.reply_text(
            "⚙️ <b>کێ دەتوانێت @everyone بەکاربهێنێت؟</b>",
            reply_markup=keyboard,
            parse_mode="HTML",
        )


async def settings_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the permission toggle button."""
    query = update.callback_query
    if query is None:
        return

    user = query.from_user
    chat = update.effective_chat
    if user is None or chat is None:
        await query.answer()
        return

    # Only admins can change settings
    if not await _is_admin(ctx.bot, chat.id, user.id):
        await query.answer("⛔ تەنها ئەدمینەکان!", show_alert=True)
        return

    if query.data == "perm_admin":
        set_admin_only(chat.id, True)
        await query.answer("✅ تەنها ئەدمینەکان دەتوانن @everyone بەکاربهێنن.", show_alert=True)
    elif query.data == "perm_all":
        set_admin_only(chat.id, False)
        await query.answer("✅ هەموو ئەندامەکان دەتوانن @everyone بەکاربهێنن.", show_alert=True)

    # Update the button display
    admin_only = get_admin_only(chat.id)
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🔐 تەنها ئەدمین" + (" ✅" if admin_only else ""),
                callback_data="perm_admin",
            ),
            InlineKeyboardButton(
                "👥 هەموو ئەندامەکان" + (" ✅" if not admin_only else ""),
                callback_data="perm_all",
            ),
        ]
    ])
    try:
        await query.edit_message_reply_markup(reply_markup=keyboard)
    except Exception:
        pass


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
    await query.answer("✅ لە ئێستاوە ئاگاداریەکانی گرووپ وەردەگریت!", show_alert=True)
    logger.info("Opt-in: %s (%s) in chat %s", user.first_name, user.id, chat.id)


# ===================================================================
# @everyone — Mention everyone (triggered by text message)
# ===================================================================
async def everyone_trigger(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Trigger stealth mentions when someone sends @everyone."""
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or user is None or chat.type == "private":
        return

    # --- Permission check (per-group setting) ---
    admin_only = get_admin_only(chat.id)
    if admin_only:
        if not await _is_admin(ctx.bot, chat.id, user.id):
            return  # Silently ignore non-admins
    # If not admin_only, anyone can use it

    # Extract custom text (everything except @everyone)
    raw_text = update.message.text if update.message else ""
    custom_text = re.sub(r"(?i)@everyone", "", raw_text).strip()

    # --- Fetch members ---
    rows = get_valid_members(chat.id)
    if not rows:
        if update.message:
            await update.message.reply_text(
                "📭 هیچ ئەندامێک تۆمار نەکراوە. ئەندامەکان پێویستە نامە بنێرن "
                "یان دوگمەی تۆمارکردن دابگرن."
            )
        return

    members = [
        {"user_id": r["user_id"], "username": r["username"], "first_name": r["first_name"]}
        for r in rows
    ]

    # --- Send mentions ---
    sent = await send_mentions(ctx.bot, chat.id, members, custom_text=custom_text)

    logger.info(
        "@everyone by %s in chat %s — %d batches sent for %d members",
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
    init_db()
    logger.info("Database initialized.")

    app = Application.builder().token(BOT_TOKEN).build()

    # --- Auto-setup when bot is added to a group ---
    app.add_handler(ChatMemberHandler(bot_added_to_group, ChatMemberHandler.MY_CHAT_MEMBER))

    # --- Commands ---
    app.add_handler(CommandHandler("setup", setup_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("settings", settings_command))
    app.add_handler(CallbackQueryHandler(optin_callback, pattern="^optin$"))
    app.add_handler(CallbackQueryHandler(settings_callback, pattern="^perm_"))

    # --- @everyone trigger ---
    app.add_handler(
        MessageHandler(
            filters.Regex(r"(?i)@everyone") & filters.ChatType.GROUPS,
            everyone_trigger,
        )
    )

    # --- Member join/leave ---
    app.add_handler(
        MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, track_new_member)
    )
    app.add_handler(
        MessageHandler(filters.StatusUpdate.LEFT_CHAT_MEMBER, track_left_member)
    )

    # --- Passive message tracking ---
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS,
            track_message,
        )
    )

    logger.info("🚀 Bot starting… Press Ctrl+C to stop.")
    app.run_polling(drop_pending_updates=True, allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
