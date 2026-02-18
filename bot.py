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

import asyncio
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
        [[InlineKeyboardButton("✨ ئاگاداریەکان چالاک بکە ✨", callback_data="optin")]]
    )
    msg = await bot.send_message(
        chat_id=chat_id,
        text=(
            "✨ <b>بەخێربێیت بۆ گرووپ!</b> ✨\n\n"
            "📣 دوگمەکە دابگرە بۆ وەرگرتنی\n"
            "ئاگاداریە گرنگەکان 👇"
        ),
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
    """When the bot is added to a group, handle setup based on status."""
    result: ChatMemberUpdated | None = update.my_chat_member
    if result is None:
        return

    # 1. Ignore private chats (blocking/unblocking)
    if result.chat.type == "private":
        return

    old_status = result.old_chat_member.status
    new_status = result.new_chat_member.status
    chat_id = result.chat.id
    chat_title = result.chat.title or "Group"

    # ---------------------------------------------------------------
    # Case A: Bot Promoted to Admin (or added as Admin)
    # Action: Run full setup (Fetch admins, Send Opt-in, Pin)
    # ---------------------------------------------------------------
    if new_status == "administrator" and old_status != "administrator":
        logger.info("Bot promoted to admin in chat %s — running auto-setup.", chat_id)

        # 1. Cleanup: Delete the "Make me admin" message if we sent one recently
        welcome_id = ctx.chat_data.get("welcome_msg_id")
        if welcome_id:
            try:
                await ctx.bot.delete_message(chat_id=chat_id, message_id=welcome_id)
            except Exception:
                pass # Message might be too old or already deleted
            ctx.chat_data.pop("welcome_msg_id", None)

        # Notify that we are ready
        await ctx.bot.send_message(
            chat_id=chat_id,
            text=(
                "✅ <b>سڵاو! من ئێستا ئەدمینم.</b>\n\n"
                "🚀 <b>دەست دەکەم بە ڕێکخستنی گرووپ...</b>"
            ),
            parse_mode="HTML"
        )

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

    # ---------------------------------------------------------------
    # Case B: Bot Added as Regular Member
    # Action: Ask for Admin rights
    # ---------------------------------------------------------------
    elif new_status == "member" and old_status not in ("member", "administrator"):
        logger.info("Bot joined as member in chat %s — requesting admin.", chat_id)
        
        msg = await ctx.bot.send_message(
            chat_id=chat_id,
            text=(
                f"👋 <b>سڵاو، سوپاس بۆ زیادکردنم بۆ {chat_title}!</b>\n\n"
                "❗️ <b>بۆ ئەوەی کار بکەم، پێویستە بمکەیت بە ئەدمین.</b>\n\n"
                "🔑 <b>تکایە ئەم کارانە بکە:</b>\n"
                "1️⃣ کلیک لە ناوی گرووپ بکە.\n"
                "2️⃣ بڕۆ بۆ بەشی 'Edit' و دواتر 'Administrators'.\n"
                "3️⃣ 'Add Admin' دابگرە و بۆتەکە هەڵبژێرە.\n\n"
                "⚡ <i>دوای ئەوەی بووم بە ئەدمین، خۆم باقی کارەکان دەکەم!</i>"
            ),
            parse_mode="HTML"
        )
        # Store ID to delete it later when promoted
        ctx.chat_data["welcome_msg_id"] = msg.message_id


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
            await update.message.reply_text(
                "🚫 <b>دەستت پێ ناگات!</b>\n\n"
                "⛔ تەنها ئەدمینەکان دەتوانن ئەم فەرمانە بەکاربهێنن.",
                parse_mode="HTML",
            )
        return

    await _send_optin_button(ctx.bot, chat.id)


# ===================================================================
# /start — Welcome / Marketing message
# ===================================================================
async def start_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Show welcome message (marketing) in private, or help in groups."""
    chat = update.effective_chat
    if chat is None:
        return

    # In Group: Do nothing (Silent Start) to avoid spam
    if chat.type != "private":
        # Only show help if valid command usage, but on join usually best to be silent
        return

    # In Private: Show Marketing / Welcome info
    if update.message:
        await update.message.reply_text(
            "👋 <b>بەخێربێیت بۆ بۆتی ئاگادارکردنەوە!</b>\n\n"
            "🤖 <b>ئەم بۆتە چی دەکات؟</b>\n"
            "ئەم بۆتە یارمەتیت دەدات هەموو ئەندامانی گرووپەکەت بانگ بکەیت بە یەک جار!\n"
            "بێ ئەوەی ناوی یەک بە یەکیان بنووسیت.\n\n"
            "✨ <b>تایبەتمەندیەکان:</b>\n"
            "🔹 بانگکردنی هەمووان بە <code>@everyone</code>\n"
            "🔹 دیاریکردنی دەسەڵات (تەنها ئەدمین یان هەمووان)\n"
            "🔹 خێرا و سەلامەت\n"
            "🔹 پشتگیری کوردی سۆرانی\n\n"
            "🚀 <b>چۆن بەکاری بهێنم؟</b>\n"
            "1️⃣ بۆتەکە زیاد بکە بۆ گرووپەکەت\n"
            "2️⃣ بیکە بە ئەدمین (Admin)\n"
            "3️⃣ بنووسە <code>@everyone</code> لە گرووپ!\n\n"
            "👇 <b>کلیک لە خوارەوە بکە بۆ زیادکردن:</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("➕ زیادکردن بۆ گرووپ", url=f"https://t.me/{ctx.bot.username}?startgroup=true")]
            ])
        )


# ===================================================================
# /help — Command List
# ===================================================================
async def help_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Show technical help message (commands list)."""
    if update.message:
        await update.message.reply_text(
            "📣 <b>لیستی فەرمانەکان</b>\n\n"
            "1️⃣ <b>بانگکردنی هەمووان</b>\n"
            "<code>@everyone</code>\n\n"
            "2️⃣ <b>ئاماری گرووپ</b>\n"
            "<code>/stats</code>\n\n"
            "3️⃣ <b>ڕێکخستنی مۆڵەت</b>\n"
            "<code>/settings</code>\n\n"
            "4️⃣ <b>دووبارە ناردنی دوگمەی تۆمارکردن</b>\n"
            "<code>/setup</code>\n\n"
            "5️⃣ <b>لیستی ئەندامە تۆمارکراوەکان</b>\n"
            "<code>/members</code>\n\n"
            "6️⃣ <b>یارمەتی</b>\n"
            "<code>/help</code>\n",
            parse_mode="HTML",
        )


# ===================================================================
# /stats — Group member stats
# ===================================================================
# ===================================================================
# /stats — Enhanced Group Statistics
# ===================================================================
async def stats_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Show detailed visual statistics about the group."""
    chat = update.effective_chat
    if chat is None or chat.type == "private":
        if update.message:
            await update.message.reply_text(
                "🚫 <b>ئەم فەرمانە تەنها لە گرووپ کار دەکات.</b>\n\n"
                "تکایە بۆتەکە زیاد بکە بۆ گرووپێک سەرەتا.",
                parse_mode="HTML",
            )
        return

    # Security Check: Respect global "Admin Only" setting
    admin_only = get_admin_only(chat.id)
    user = update.effective_user
    if user and admin_only:
        if not await _is_admin(ctx.bot, chat.id, user.id):
             # Silently ignore or show error (optional)
            if update.message:
                await update.message.reply_text("⛔ <b>تەنها ئەدمین!</b>", parse_mode="HTML")
            return
            
    # Fetch stats
    total = member_count(chat.id)
    # in MVP we treat all tracked as active. 
    active = total
    inactive = 0 

    # Visual Progress Bar for Health
    bar_length = 10
    filled = int((active / (total or 1)) * bar_length)
    bar = "🟩" * filled + "⬜" * (bar_length - filled)

    admin_only = get_admin_only(chat.id)
    security_text = "🔒 ئەدمین" if admin_only else "🌐 هەمووان"

    text = (
        f"📊 <b>ئاماری گرووپ: {chat.title}</b>\n"
        f"▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n\n"
        f"👥 <b>کۆی گشتی:</b> {total}\n"
        f"🔥 <b>چالاك:</b> {active} (100%)\n"
        f"💤 <b>ناچالاك:</b> {inactive}\n\n"
        f"📈 <b>تەندروستی گرووپ:</b>\n"
        f"{bar}\n\n"
        f"🔐 <b>مۆڵەتی @everyone:</b> {security_text}"
    )

    if update.message:
        await update.message.reply_text(text, parse_mode="HTML")


# ===================================================================
# /settings — Modern Admin Dashboard
# ===================================================================
async def settings_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin-only: Interactive Control Panel."""
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or user is None or chat.type == "private":
        return

    if not await _is_admin(ctx.bot, chat.id, user.id):
        if update.message:
            await update.message.reply_text(
                "🚫 <b>دەستت پێ ناگات!</b>\n\n"
                "⛔ تەنها ئەدمینەکان دەتوانن ئەم فەرمانە بەکاربهێنن.",
                parse_mode="HTML",
            )
        return

    # Get current state
    admin_only = get_admin_only(chat.id)
    
    
    if admin_only:
        # Currently Admin Only -> Change to Everyone
        btn_text = "🔒 تەنها ئەدمین (گۆڕین)"
        callback = "perm_all"
        status_text = "🔒 <b>مۆڵەت:</b> تەنها ئەدمین"
    else:
        # Currently Everyone -> Change to Admin Only
        btn_text = "🔓 هەمووان (گۆڕین)"
        callback = "perm_admin"
        status_text = "🔓 <b>مۆڵەت:</b> هەموو ئەندامەکان"

    # Minimalist Dashboard
    text = (
        f"⚙️ <b>ڕێکخستنەکان</b>\n\n"
        f"{status_text}\n\n"
        "👇 بۆ گۆڕینی مۆڵەت کلیک بکە:"
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(btn_text, callback_data=callback)]
    ])

    if update.message:
        await update.message.reply_text(text, reply_markup=keyboard, parse_mode="HTML")


async def settings_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle settings toggles."""
    query = update.callback_query
    if query is None:
        return
    
    user = query.from_user
    chat = update.effective_chat
    if user is None or chat is None:
        await query.answer()
        return

    # Security Check
    if not await _is_admin(ctx.bot, chat.id, user.id):
        await query.answer("⛔ تەنها ئەدمین دەتوانێت دەستکاری بکات!", show_alert=True)
        return

    # Handle Logic
    data = query.data
    if data == "perm_admin":
        set_admin_only(chat.id, True)
    elif data == "perm_all":
        set_admin_only(chat.id, False)
    elif data == "refresh_settings":
        pass  # Just re-render

    # Re-render Dashboard
    admin_only = get_admin_only(chat.id)
    
    if admin_only:
        btn_text = "🔒 تەنها ئەدمین (گۆڕین)"
        callback = "perm_all"
        status_text = "🔒 <b>مۆڵەت:</b> تەنها ئەدمین"
    else:
        btn_text = "🔓 هەمووان (گۆڕین)"
        callback = "perm_admin"
        status_text = "🔓 <b>مۆڵەت:</b> هەموو ئەندامەکان"

    text = (
        f"⚙️ <b>ڕێکخستنەکان</b>\n\n"
        f"{status_text}\n\n"
        "👇 بۆ گۆڕینی مۆڵەت کلیک بکە:"
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(btn_text, callback_data=callback)]
    ])
    
    try:
        # We must edit both text and markup to show the change clearly
        await query.edit_message_text(text=text, reply_markup=keyboard, parse_mode="HTML")
        await query.answer("✅ ڕێکخستنەکان گۆڕدران")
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
    await query.answer("✅ چالاک کرا!\n\nلە ئێستاوە ئاگاداریەکانی گرووپ وەردەگریت ✨", show_alert=True)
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

    # Extract custom text
    if update.message.text.startswith("/"):
        # Triggered by /everyone command
        # Remove "/everyone" from the text to get the custom message
        raw_text = update.message.text
        custom_text = re.sub(r"(?i)/everyone(@\w+)?", "", raw_text).strip()
    else:
        # Triggered by @everyone mention
        raw_text = update.message.text if update.message else ""
        custom_text = re.sub(r"(?i)@everyone", "", raw_text).strip()

    # --- Fetch members ---
    rows = get_valid_members(chat.id)
    if not rows:
        if update.message:
            await update.message.reply_text(
                "📭 <b>هیچ ئەندامێک تۆمار نەکراوە!</b>\n\n"
                "💬 ئەندامەکان پێویستە نامە بنێرن\n"
                "✨ یان دوگمەی تۆمارکردن دابگرن",
                parse_mode="HTML",
            )
        return

    members = [
        {"user_id": r["user_id"], "username": r["username"], "first_name": r["first_name"]}
        for r in rows
    ]

    # --- Send mentions ---
    sent = await send_mentions(ctx.bot, chat.id, members, custom_text=custom_text)

    # --- Confirmation message (auto-delete after 5s) ---
    try:
        confirm = await ctx.bot.send_message(
            chat_id=chat.id,
            text=f"✅ ئاگاداری بۆ <b>{len(members)}</b> ئەندام نێردرا",
            parse_mode="HTML",
        )
        # Auto-delete after 5 seconds (blocking wait to ensure execution in WSGI)
        await _auto_delete(ctx.bot, chat.id, confirm.message_id, 5)
    except Exception:
        pass

    logger.info(
        "@everyone by %s in chat %s — %d batches sent for %d members",
        user.id,
        chat.id,
        sent,
        len(members),
    )


# ===================================================================
# Auto-delete helper
# ===================================================================
async def _auto_delete(bot: Bot, chat_id: int, message_id: int, delay: int) -> None:
    """Delete a message after a delay."""
    await asyncio.sleep(delay)
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception:
        pass


# ===================================================================
# /members — List tracked members (admin-only)
# ===================================================================
async def members_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin-only: show the list of tracked members."""
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or user is None or chat.type == "private":
        return

    # Security: Check global setting
    admin_only = get_admin_only(chat.id)
    
    # If Admin Only mode is ON, verify user is admin
    if admin_only:
        if not await _is_admin(ctx.bot, chat.id, user.id):
            if update.message:
                await update.message.reply_text(
                    "🚫 <b>دەستت پێ ناگات!</b>\n\n"
                    "⛔ تەنها ئەدمینەکان دەتوانن ئەم فەرمانە بەکاربهێنن.",
                    parse_mode="HTML",
                )
            return

    rows = get_valid_members(chat.id)
    if not rows:
        if update.message:
            await update.message.reply_text(
                "📭 <b>هیچ ئەندامێک تۆمار نەکراوە!</b>",
                parse_mode="HTML",
            )
        return

    # Build the member list
    lines = []
    for i, r in enumerate(rows, 1):
        lines.append(f"{i}. {r['first_name']}")

    # Telegram message limit is 4096 chars, split if needed
    header = f"👥 <b>ئەندامە تۆمارکراوەکان:</b> ({len(rows)})\n\n"
    text = header + "\n".join(lines)

    # Split into chunks if too long
    if len(text) <= 4096:
        if update.message:
            await update.message.reply_text(text, parse_mode="HTML")
    else:
        # Send in chunks
        if update.message:
            await update.message.reply_text(header, parse_mode="HTML")
        chunk = ""
        for line in lines:
            if len(chunk) + len(line) + 1 > 4000:
                await ctx.bot.send_message(chat.id, chunk, parse_mode="HTML")
                chunk = ""
            chunk += line + "\n"
        if chunk:
            await ctx.bot.send_message(chat.id, chunk, parse_mode="HTML")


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
# ===================================================================
# Application Builder (for Flask/WSGI)
# ===================================================================
def create_application() -> Application:
    """Create and configure the bot application."""
    app = Application.builder().token(BOT_TOKEN).build()

    # --- Auto-setup when bot is added to a group ---
    app.add_handler(
        ChatMemberHandler(bot_added_to_group, ChatMemberHandler.MY_CHAT_MEMBER)
    )

    # --- Commands ---
    app.add_handler(CommandHandler("start", start_command))  # /start shows marketing in private
    app.add_handler(CommandHandler("setup", setup_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("settings", settings_command))
    app.add_handler(CommandHandler("members", members_command))
    app.add_handler(CallbackQueryHandler(optin_callback, pattern="^optin$"))
    app.add_handler(CallbackQueryHandler(settings_callback, pattern="^(perm_|refresh_settings)"))

    # --- @everyone trigger ---
    app.add_handler(CommandHandler("everyone", everyone_trigger))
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
    return app


# ===================================================================
# Main (Local Polling)
# ===================================================================
def main() -> None:
    """Initialize and start the bot in polling mode."""
    init_db()
    logger.info("Database initialized.")

    app = create_application()

    logger.info("🚀 Bot starting (Polling Mode)… Press Ctrl+C to stop.")
    app.run_polling(drop_pending_updates=True, allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
