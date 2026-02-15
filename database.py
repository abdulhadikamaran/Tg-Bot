"""
SQLite database module for the Telegram Group Mention Bot.
Handles all persistent storage of group members and group settings.
"""

import sqlite3
from datetime import datetime
from typing import List, Optional

from config import DATABASE_PATH


def _get_connection() -> sqlite3.Connection:
    """Return a connection to the SQLite database."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------
def init_db() -> None:
    """Create the members and group_settings tables if they do not exist."""
    conn = _get_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS members (
            user_id     INTEGER   NOT NULL,
            chat_id     INTEGER   NOT NULL,
            username    TEXT,
            first_name  TEXT      NOT NULL,
            last_seen   DATETIME  DEFAULT CURRENT_TIMESTAMP,
            is_valid    BOOLEAN   DEFAULT 1,
            PRIMARY KEY (user_id, chat_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS group_settings (
            chat_id       INTEGER PRIMARY KEY,
            admin_only    BOOLEAN DEFAULT 1
        )
    """)
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Group Settings
# ---------------------------------------------------------------------------
def get_admin_only(chat_id: int) -> bool:
    """Return True if @everyone is restricted to admins only (default)."""
    conn = _get_connection()
    row = conn.execute(
        "SELECT admin_only FROM group_settings WHERE chat_id = ?", (chat_id,)
    ).fetchone()
    conn.close()
    if row is None:
        return True  # Default: admin-only
    return bool(row["admin_only"])


def set_admin_only(chat_id: int, admin_only: bool) -> None:
    """Set the @everyone permission mode for a group."""
    conn = _get_connection()
    conn.execute(
        """
        INSERT INTO group_settings (chat_id, admin_only)
        VALUES (?, ?)
        ON CONFLICT(chat_id) DO UPDATE SET admin_only = excluded.admin_only
        """,
        (chat_id, int(admin_only)),
    )
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Member CRUD
# ---------------------------------------------------------------------------
def upsert_member(
    user_id: int,
    chat_id: int,
    username: Optional[str],
    first_name: str,
) -> None:
    """Insert a new member or update their info if they already exist."""
    conn = _get_connection()
    conn.execute(
        """
        INSERT INTO members (user_id, chat_id, username, first_name, last_seen, is_valid)
        VALUES (?, ?, ?, ?, ?, 1)
        ON CONFLICT(user_id, chat_id) DO UPDATE SET
            username   = excluded.username,
            first_name = excluded.first_name,
            last_seen  = excluded.last_seen,
            is_valid   = 1
        """,
        (user_id, chat_id, username, first_name, datetime.utcnow()),
    )
    conn.commit()
    conn.close()


def remove_member(user_id: int, chat_id: int) -> None:
    """Remove a member from the database (e.g. they left the group)."""
    conn = _get_connection()
    conn.execute(
        "DELETE FROM members WHERE user_id = ? AND chat_id = ?",
        (user_id, chat_id),
    )
    conn.commit()
    conn.close()


def get_valid_members(chat_id: int) -> List[sqlite3.Row]:
    """Return all valid (reachable) members for a given chat."""
    conn = _get_connection()
    rows = conn.execute(
        "SELECT user_id, username, first_name FROM members WHERE chat_id = ? AND is_valid = 1",
        (chat_id,),
    ).fetchall()
    conn.close()
    return rows


def invalidate_member(user_id: int, chat_id: int) -> None:
    """Mark a member as invalid (deleted account / unreachable)."""
    conn = _get_connection()
    conn.execute(
        "UPDATE members SET is_valid = 0 WHERE user_id = ? AND chat_id = ?",
        (user_id, chat_id),
    )
    conn.commit()
    conn.close()


def member_count(chat_id: int) -> int:
    """Return the total number of valid members for a chat."""
    conn = _get_connection()
    result = conn.execute(
        "SELECT COUNT(*) FROM members WHERE chat_id = ? AND is_valid = 1",
        (chat_id,),
    ).fetchone()
    conn.close()
    return result[0] if result else 0
