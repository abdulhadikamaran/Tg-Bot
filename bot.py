"""
Telegram Group Mention Bot — Main Entry Point.

Collects group members passively and lets admins (or everyone)
mention all members using the stealth "Trojan Horse" ghost-tagging strategy.

Triggers:
    @everyone  — Mention every stored member (permission depends on group setting).
    /setup     — Admin-only: send opt-in button for silent members.
    /settings  — Owner/admin: toggle permissions and language.
    /stats     — Show group member stats.
    /help      — Show help message.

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
    get_group_settings,
    get_valid_members,
    init_db,
    is_member,
    member_count,
    remove_member,
    set_admin_only,
    set_group_language,
    upsert_member,
    upsert_members_batch,
)
from mention import send_mentions
from locales import get_string

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    format="%(asctime)s | %(name)-18s | %(levelname)-7s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ===================================================================
# Global State
# ===================================================================
from cachetools import TTLCache
import time

COOLDOWN_SECONDS = 300  # 5 Minutes
# Stores (chat_id) -> timestamp of last allowed mention
_COOLDOWN_CACHE = TTLCache(maxsize=1000, ttl=COOLDOWN_SECONDS)


# ===================================================================
# Helper: Language & Admin
# ===================================================================
def _get_lang(chat_id: int, user_language_code: str = None, is_private: bool = False) -> str:
    """Determine the language to use ('ku' or 'en')."""
    if is_private:
        # For private chats, try to guess from user's client language
        if user_language_code and user_language_code.startswith("ku"):
            return "ku"
        return "en"  # Default to English for private chats unless Kurdish
    
    # For groups, check the database setting
    settings = get_group_settings(chat_id)
    return settings["language"]


async def _is_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    """Return True if user_id is an admin or creator in chat_id."""
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ("administrator", "creator")
    except Exception:
        return False


# ===================================================================
# Helper: send opt-in button + pin
# ===================================================================
async def _send_optin_button(bot: Bot, chat_id: int) -> None:
    """Send the opt-in inline button and try to pin it."""
    lang = _get_lang(chat_id)
    
    btn_text = get_string(lang, "btn_optin")
    text = f"{get_string(lang, 'welcome_group_title')}\n\n{get_string(lang, 'welcome_group_text')}"
    
    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton(btn_text, callback_data="optin")]]
    )
    msg = await bot.send_message(
        chat_id=chat_id,
        text=text,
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
    
    # Get language (defaults to 'ku' if new)
    lang = _get_lang(chat_id)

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
                pass 
            ctx.chat_data.pop("welcome_msg_id", None)

        # Notify that we are ready
        await ctx.bot.send_message(
            chat_id=chat_id,
            text=get_string(lang, "admin_promoted"),
            parse_mode="HTML"
        )

        # Fetch and store admins
        try:
            admins = await ctx.bot.get_chat_administrators(chat_id)
            admin_data = []
            for admin in admins:
                user = admin.user
                if not user.is_bot:
                    admin_data.append((user.id, chat_id, user.username, user.first_name))
            
            if admin_data:
                upsert_members_batch(admin_data)
                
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
            text=get_string(lang, "need_admin", chat_title=chat_title),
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
        
    lang = _get_lang(chat.id)

    if not await _is_admin(ctx.bot, chat.id, user.id):
        if update.message:
            await update.message.reply_text(
                get_string(lang, "error_admin_only"),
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
    user = update.effective_user
    if chat is None:
        return

    # In Group: Do nothing (Silent Start) to avoid spam
    if chat.type != "private":
        return

    # In Private: Show Marketing / Welcome info (check user language)
    lang = _get_lang(chat.id, user.language_code if user else None, is_private=True)
    
    if update.message:
        await update.message.reply_text(
            get_string(lang, "start_private"),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(get_string(lang, "btn_add_to_group"), url=f"https://t.me/{ctx.bot.username}?startgroup=true")]
            ])
        )


# ===================================================================
# /help — Command List
# ===================================================================
async def help_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Show technical help message (commands list)."""
    chat = update.effective_chat
    if not chat:
        return
        
    # Determine language
    is_private = chat.type == "private"
    user_lang = update.effective_user.language_code if update.effective_user else None
    lang = _get_lang(chat.id, user_lang, is_private=is_private)

    if update.message:
        await update.message.reply_text(
            get_string(lang, "help_text"),
            parse_mode="HTML",
        )


# ===================================================================
# /stats — Enhanced Group Statistics
# ===================================================================
async def stats_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Show detailed visual statistics about the group."""
    chat = update.effective_chat
    if chat is None or chat.type == "private":
        # Usually private chat uses 'en' unless explicit, catch here
        lang = "en" # Default fallback
        if update.effective_user and update.effective_user.language_code and update.effective_user.language_code.startswith("ku"):
            lang = "ku"
            
        if update.message:
            await update.message.reply_text(
                get_string(lang, "error_group_only"),
                parse_mode="HTML",
            )
        return

    # Security Check: Respect global "Admin Only" setting
    settings = get_group_settings(chat.id)
    admin_only = settings["admin_only"]
    lang = settings["language"]
    
    user = update.effective_user
    if user and admin_only:
        if not await _is_admin(ctx.bot, chat.id, user.id):
             # Silently ignore or show error
            if update.message:
                await update.message.reply_text("⛔ " + get_string(lang, "error_admin_only").split("\n")[0], parse_mode="HTML")
            return
            
    # Fetch stats
    total = member_count(chat.id)
    active = total
    inactive = 0 

    # Visual Progress Bar for Health
    bar_length = 10
    filled = int((active / (total or 1)) * bar_length)
    bar = "🟩" * filled + "⬜" * (bar_length - filled)

    perm_text = get_string(lang, "stats_perm_admin" if admin_only else "stats_perm_all")

    text = (
        f"{get_string(lang, 'stats_header', chat_title=chat.title)}\n"
        f"▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n\n"
        f"{get_string(lang, 'stats_total', total=total)}\n"
        f"{get_string(lang, 'stats_active', active=active)}\n"
        f"{get_string(lang, 'stats_inactive', inactive=inactive)}\n\n"
        f"{get_string(lang, 'stats_health')}\n"
        f"{bar}\n\n"
        f"{perm_text}"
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

    lang = _get_lang(chat.id)

    if not await _is_admin(ctx.bot, chat.id, user.id):
        if update.message:
            await update.message.reply_text(
                get_string(lang, "error_admin_only"),
                parse_mode="HTML",
            )
        return

    # Get current state
    settings = get_group_settings(chat.id)
    admin_only = settings["admin_only"]
    current_lang = settings["language"]
    
    if admin_only:
        perm_btn_text = get_string(current_lang, "btn_perm_all") # Click to switch to ALL
        perm_callback = "perm_all"
        status_text = get_string(current_lang, "settings_perm_admin")
    else:
        perm_btn_text = get_string(current_lang, "btn_perm_admin") # Click to switch to ADMIN
        perm_callback = "perm_admin"
        status_text = get_string(current_lang, "settings_perm_all")

    # Language Button (Toggle)
    if current_lang == "ku":
        lang_btn_text = get_string(current_lang, "btn_lang_en") # Click to switch to EN
        lang_callback = "lang_en"
        lang_text = get_string(current_lang, "settings_lang_ku")
    else:
        lang_btn_text = get_string(current_lang, "btn_lang_ku") # Click to switch to KU
        lang_callback = "lang_ku"
        lang_text = get_string(current_lang, "settings_lang_en")

    # Dashboard Text
    text = get_string(current_lang, "settings_text", status_text=status_text, lang_text=lang_text)

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(perm_btn_text, callback_data=perm_callback)],
        [InlineKeyboardButton(lang_btn_text, callback_data=lang_callback)]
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
    
    # We first need the language to ensure error messages are correct
    # But for "Settings", we use the group's language
    settings = get_group_settings(chat.id)
    current_lang = settings["language"]

    # Security Check
    if not await _is_admin(ctx.bot, chat.id, user.id):
        await query.answer(get_string(current_lang, "settings_alert_admin"), show_alert=True)
        return

    # Handle Logic
    data = query.data
    
    if data == "perm_admin":
        set_admin_only(chat.id, True)
    elif data == "perm_all":
        set_admin_only(chat.id, False)
    elif data == "lang_en":
        set_group_language(chat.id, "en")
        current_lang = "en" # Update local ref for immediate redraw
    elif data == "lang_ku":
        set_group_language(chat.id, "ku")
        current_lang = "ku" # Update local ref for immediate redraw
        
    # Re-fetch settings to confirm state (especially for perms)
    settings = get_group_settings(chat.id)
    admin_only = settings["admin_only"]
    # current_lang is already updated if we changed language, or is same as settings['language']
    
    # Re-render Dashboard
    if admin_only:
        perm_btn_text = get_string(current_lang, "btn_perm_all")
        perm_callback = "perm_all"
        status_text = get_string(current_lang, "settings_perm_admin")
    else:
        perm_btn_text = get_string(current_lang, "btn_perm_admin")
        perm_callback = "perm_admin"
        status_text = get_string(current_lang, "settings_perm_all")
        
    if current_lang == "ku":
        lang_btn_text = get_string(current_lang, "btn_lang_en")
        lang_callback = "lang_en"
        lang_text = get_string(current_lang, "settings_lang_ku")
    else:
        lang_btn_text = get_string(current_lang, "btn_lang_ku")
        lang_callback = "lang_ku"
        lang_text = get_string(current_lang, "settings_lang_en")

    text = get_string(current_lang, "settings_text", status_text=status_text, lang_text=lang_text)

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(perm_btn_text, callback_data=perm_callback)],
        [InlineKeyboardButton(lang_btn_text, callback_data=lang_callback)]
    ])
    
    try:
        await query.edit_message_text(text=text, reply_markup=keyboard, parse_mode="HTML")
        await query.answer(get_string(current_lang, "settings_updated"))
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
    # We delay answering until we know the result (success or already exists)

    user = query.from_user
    chat = update.effective_chat
    if user is None or chat is None:
        return
        
    lang = _get_lang(chat.id)
    
    # Check if user is already a member to give correct feedback
    if is_member(user.id, chat.id):
        # Already registered - Show "Already on list" toast
        await query.answer(get_string(lang, "optin_already"), show_alert=False)
    else:
        # New member - Register and show "Success" toast
        upsert_member(user.id, chat.id, user.username, user.first_name)
        await query.answer(get_string(lang, "optin_success"), show_alert=False)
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
    settings = get_group_settings(chat.id)
    admin_only = settings["admin_only"]
    lang = settings["language"]
    
    if admin_only:
        if not await _is_admin(ctx.bot, chat.id, user.id):
            return  # Silently ignore non-admins
    # If not admin_only, anyone can use it

    # ---------------------------------------------------------------
    # Cooldown Check (Only if not admin)
    # ---------------------------------------------------------------
    is_admin_user = await _is_admin(ctx.bot, chat.id, user.id)
    if not is_admin_user:
        last_used = _COOLDOWN_CACHE.get(chat.id)
        if last_used:
            # Check elapsed time (double check in case TTL hasn't fired yet)
            remaining = COOLDOWN_SECONDS - (time.time() - last_used)
            if remaining > 0:
                mins = int(remaining // 60) + 1
                if update.message:
                    await update.message.reply_text(
                        get_string(lang, "error_cooldown", minutes=mins),
                        parse_mode="HTML"
                    )
                return

    # Extract custom text
    if update.message.text.startswith("/"):
        # Triggered by /everyone command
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
                get_string(lang, "error_no_members"),
                parse_mode="HTML",
            )
        return

    # Mark cooldown if not admin
    if not is_admin_user:
        _COOLDOWN_CACHE[chat.id] = time.time()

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
            text=get_string(lang, "everyone_sent", count=len(members)),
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

    settings = get_group_settings(chat.id)
    admin_only = settings["admin_only"]
    lang = settings["language"]
    
    # If Admin Only mode is ON, verify user is admin
    if admin_only:
        if not await _is_admin(ctx.bot, chat.id, user.id):
            if update.message:
                await update.message.reply_text(
                    get_string(lang, "error_admin_only"),
                    parse_mode="HTML",
                )
            return

    rows = get_valid_members(chat.id)
    if not rows:
        if update.message:
            await update.message.reply_text(
                get_string(lang, "error_no_members"),
                parse_mode="HTML",
            )
        return

    # Build the member list
    lines = []
    for i, r in enumerate(rows, 1):
        lines.append(f"{i}. {r['first_name']}")

    # Telegram message limit is 4096 chars, split if needed
    header = get_string(lang, "members_header", count=len(rows))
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
    # Filter already handles private chats, but safe to keep or remove.
    # We'll just upsert.
    upsert_member(user.id, chat.id, user.username, user.first_name)
    logger.debug("Passive collection: %s in %s", user.id, chat.id)


# ===================================================================
# Member join / leave events
# ===================================================================
async def track_new_member(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Track users when they join the group."""
    if update.message and update.message.new_chat_members:
        chat = update.effective_chat
        if chat is None:
            return
        
        # Collect valid new members
        new_members = []
        for user in update.message.new_chat_members:
            if not user.is_bot:
                new_members.append((user.id, chat.id, user.username, user.first_name))
        
        if new_members:
            upsert_members_batch(new_members)
            logger.info("Batch joined: %d users in chat %s", len(new_members), chat.id)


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
    app.add_handler(CallbackQueryHandler(settings_callback, pattern="^(perm_|lang_|refresh_settings)"))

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
