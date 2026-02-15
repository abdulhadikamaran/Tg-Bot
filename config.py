"""
Configuration module for the Telegram Group Mention Bot.
Loads environment variables and defines constants.
"""

import os
import sys
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Load .env file
# ---------------------------------------------------------------------------
load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")

if not BOT_TOKEN:
    print("❌ ERROR: BOT_TOKEN is not set. Create a .env file with your token.")
    print("   See .env.example for the template.")
    sys.exit(1)

# ---------------------------------------------------------------------------
# Mention Engine Constants
# ---------------------------------------------------------------------------
BATCH_SIZE: int = 10          # Users per stealth message
BATCH_DELAY: float = 2.5     # Seconds between batches (flood-control safety)
COOLDOWN_SECONDS: int = 300   # 5-minute cooldown for /all command

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
DATABASE_PATH: str = "members.db"
