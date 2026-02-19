"""
SQLite database module for the Telegram Group Mention Bot.
Handles all persistent storage of group members and group settings.
"""

import sqlite3
from datetime import datetime
from typing import List, Optional, Dict

from config import DATABASE_PATH

# Global cache for group settings
_SETTINGS_CACHE: Dict[int, Dict] = {}


def _get_connection() -> sqlite3.Connection:
    """Return a connection to the SQLite database."""
    # Set a timeout (e.g., 30 seconds) to wait for the lock to clear
    conn = sqlite3.connect(DATABASE_PATH, timeout=30.0)
    
    # Enable WAL mode for better concurrency (readers don't block writers)
    conn.execute("PRAGMA journal_mode=WAL;")
    
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------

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
            admin_only    BOOLEAN DEFAULT 1,
            language      TEXT    DEFAULT 'en'
        )
    """)
    
    # Migration: Check if 'language' column exists (for existing DBs)
    try:
        conn.execute("SELECT language FROM group_settings LIMIT 1")
    except sqlite3.OperationalError:
        # Column missing, add it
        conn.execute("ALTER TABLE group_settings ADD COLUMN language TEXT DEFAULT 'en'")
        
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Group Settings
# ---------------------------------------------------------------------------
def get_group_settings(chat_id: int) -> dict:
    """Return a dict of settings for the group: {'admin_only': bool, 'language': str}."""
    # Check cache first
    if chat_id in _SETTINGS_CACHE:
        return _SETTINGS_CACHE[chat_id]

    conn = _get_connection()
    row = conn.execute(
        "SELECT admin_only, language FROM group_settings WHERE chat_id = ?", (chat_id,)
    ).fetchone()
    conn.close()
    
    if row is None:
        settings = {"admin_only": True, "language": "en"}
    else:
        # Handle possible NULLs if migration failed or old row
        lang = row["language"] if row["language"] else "en"
        settings = {"admin_only": bool(row["admin_only"]), "language": lang}
    
    # Update cache
    _SETTINGS_CACHE[chat_id] = settings
    return settings


def set_admin_only(chat_id: int, admin_only: bool) -> None:
    """Set the @everyone permission mode for a group."""
    conn = _get_connection()
    # Ensure row exists
    conn.execute(
        """
        INSERT INTO group_settings (chat_id, admin_only, language)
        VALUES (?, ?, 'en')
        ON CONFLICT(chat_id) DO UPDATE SET admin_only = excluded.admin_only
        """,
        (chat_id, int(admin_only)),
    )
    conn.commit()
    conn.close()
    
    # Invalidate cache
    _SETTINGS_CACHE.pop(chat_id, None)


def set_group_language(chat_id: int, language: str) -> None:
    """Set the language for a group ('ku' or 'en')."""
    conn = _get_connection()
    conn.execute(
        """
        INSERT INTO group_settings (chat_id, admin_only, language)
        VALUES (?, 1, ?)
        ON CONFLICT(chat_id) DO UPDATE SET language = excluded.language
        """,
        (chat_id, language),
    )
    conn.commit()
    conn.close()
    
    # Invalidate cache
    _SETTINGS_CACHE.pop(chat_id, None)

# Wrappers for backward compatibility if needed, but we updated the usage
def get_admin_only(chat_id: int) -> bool:
    return get_group_settings(chat_id)["admin_only"]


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
    try:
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
    finally:
        conn.close()


def upsert_members_batch(
    members: List[tuple[int, int, Optional[str], str]]
) -> None:
    """
    Insert multiple members in a single transaction.
    members: List of tuples (user_id, chat_id, username, first_name)
    """
    if not members:
        return

    conn = _get_connection()
    try:
        # Prepare data with timestamp
        now = datetime.utcnow()
        data = [
            (uid, cid, uname, fname, now)
            for (uid, cid, uname, fname) in members
        ]
        
        conn.executemany(
            """
            INSERT INTO members (user_id, chat_id, username, first_name, last_seen, is_valid)
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT(user_id, chat_id) DO UPDATE SET
                username   = excluded.username,
                first_name = excluded.first_name,
                last_seen  = excluded.last_seen,
                is_valid   = 1
            """,
            data,
        )
        conn.commit()
    finally:
        conn.close()


def is_member(user_id: int, chat_id: int) -> bool:
    """Check if a user is already a valid member of the group."""
    conn = _get_connection()
    row = conn.execute(
        "SELECT 1 FROM members WHERE user_id = ? AND chat_id = ? AND is_valid = 1",
        (user_id, chat_id),
    ).fetchone()
    conn.close()
    return row is not None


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

