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
# Get the directory where this file (config.py) is located
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Load .env from that directory
load_dotenv(os.path.join(BASE_DIR, ".env"))

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
SECRET_TOKEN: str = os.getenv("SECRET_TOKEN", "default-secret-token-change-me")

if not BOT_TOKEN:
    print("❌ ERROR: BOT_TOKEN is not set. Create a .env file with your token.")
    print("   See .env.example for the template.")
    sys.exit(1)

# ---------------------------------------------------------------------------
# Mention Engine Constants
# ---------------------------------------------------------------------------
BATCH_SIZE: int = 10          # Users per stealth message
BATCH_DELAY: float = 2.5     # Seconds between batches (flood-control safety)

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
DATABASE_PATH: str = "members.db"
