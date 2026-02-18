"""
Mention engine implementing the "Trojan Horse" Stealth Tagging strategy.

Each message contains a visible anchor emoji plus up to 10 invisible
<a href="tg://user?id=..."> tags with zero-width spaces, triggering
push notifications without cluttering the chat.
"""

import asyncio
import logging
from typing import List, Dict, Any

from telegram import Bot
from telegram.error import BadRequest, RetryAfter

from config import BATCH_SIZE, BATCH_DELAY
from database import invalidate_member

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Message Builders
# ---------------------------------------------------------------------------
def build_stealth_message(members: List[Dict[str, Any]], custom_text: str = "") -> str:
    """
    Build a "Trojan Horse" HTML message.

    Format:  @everyone custom_text <a href="tg://user?id=X">\u200b</a> ...

    Args:
        members:     list of dicts with at least 'user_id' key.
        custom_text: optional visible text to include beside the @everyone.

    Returns:
        HTML-formatted string ready to send with parse_mode=HTML.
    """
    tags = "".join(
        f'<a href="tg://user?id={m["user_id"]}">\u200b</a>'
        for m in members
    )
    if custom_text:
        return f"@everyone {custom_text}{tags}"
    return f"@everyone{tags}"


def build_visible_fallback(members: List[Dict[str, Any]]) -> str:
    """
    Fallback: plain-text visible mention list using @username or first_name.

    Used when stealth mode fails (e.g. Telegram strips the HTML).
    """
    parts: list[str] = []
    for m in members:
        if m.get("username"):
            parts.append(f"@{m['username']}")
        else:
            parts.append(m["first_name"])
    return "📣 " + " ".join(parts)


# ---------------------------------------------------------------------------
# Send Engine
# ---------------------------------------------------------------------------
async def send_mentions(
    bot: Bot,
    chat_id: int,
    members: List[Dict[str, Any]],
    custom_text: str = "",
    delete_after: bool = False,
) -> int:
    """
    Send stealth mention messages in batches.

    Args:
        bot:          The Telegram Bot instance.
        chat_id:      Target group chat ID.
        members:      List of member dicts (user_id, username, first_name).
        custom_text:  Visible text to show beside @everyone (only in first batch).
        delete_after: If True, delete each batch message after sending
                      (notification already delivered).

    Returns:
        Number of messages sent.
    """
    if not members:
        return 0

    # Split into chunks of BATCH_SIZE
    batches = [
        members[i : i + BATCH_SIZE]
        for i in range(0, len(members), BATCH_SIZE)
    ]

    sent_count = 0

    for i, batch in enumerate(batches):
        # Include custom text only in the first batch message
        text = custom_text if i == 0 else ""
        html = build_stealth_message(batch, custom_text=text)

        try:
            msg = await bot.send_message(
                chat_id=chat_id,
                text=html,
                parse_mode="HTML",
            )
            sent_count += 1
            logger.info(
                "Batch sent: %d users in chat %s (msg_id=%s)",
                len(batch),
                chat_id,
                msg.message_id,
            )

            # Optional: auto-delete the message to keep chat clean
            if delete_after:
                try:
                    await bot.delete_message(
                        chat_id=chat_id, message_id=msg.message_id
                    )
                except Exception:
                    pass  # Best-effort deletion

        except BadRequest as e:
            # A user in this batch is unreachable — try visible fallback
            logger.warning("Stealth batch failed (%s), using fallback.", e)
            fallback = build_visible_fallback(batch)
            try:
                await bot.send_message(chat_id=chat_id, text=fallback)
                sent_count += 1
            except Exception as fb_err:
                logger.error("Fallback also failed: %s", fb_err)

            # Try to identify and invalidate problematic users
            for m in batch:
                try:
                    single = build_stealth_message([m])
                    await bot.send_message(
                        chat_id=chat_id, text=single, parse_mode="HTML"
                    )
                except BadRequest:
                    logger.info(
                        "Invalidating user %s in chat %s",
                        m["user_id"],
                        chat_id,
                    )
                    invalidate_member(m["user_id"], chat_id)

        except RetryAfter as e:
            # Telegram told us to slow down
            logger.warning("Flood control: sleeping %s seconds.", e.retry_after)
            await asyncio.sleep(e.retry_after)
            # Retry this batch
            try:
                msg = await bot.send_message(
                    chat_id=chat_id, text=html, parse_mode="HTML"
                )
                sent_count += 1
            except Exception as retry_err:
                logger.error("Retry also failed: %s", retry_err)

        # Throttle between batches
        await asyncio.sleep(BATCH_DELAY)

    return sent_count
