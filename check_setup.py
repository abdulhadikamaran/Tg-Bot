
import sys
import os
import asyncio

# Add current directory to path
sys.path.append(os.getcwd())

print("--- DIAGNOSTIC START ---")

# 1. Check Python Version
print(f"Python Version: {sys.version}")

# 2. Check Directory Content
print(f"Current Directory: {os.getcwd()}")
print("Files:", os.listdir("."))

# 3. Check imports
print("Checking imports...")
try:
    import flask
    print(f"✅ Flask imported: {flask.__version__}")
except ImportError as e:
    print(f"❌ Flask import failed: {e}")

try:
    import telegram
    from telegram.ext import Application
    print(f"✅ python-telegram-bot imported: {telegram.__version__}")
except ImportError as e:
    print(f"❌ python-telegram-bot import failed: {e}")

try:
    from dotenv import load_dotenv
    print("✅ python-dotenv imported")
except ImportError as e:
    print(f"❌ python-dotenv import failed: {e}")

# 4. Check Config & Env
print("Checking configuration...")
try:
    import config
    if config.BOT_TOKEN:
        print(f"✅ BOT_TOKEN found: {config.BOT_TOKEN[:5]}...{config.BOT_TOKEN[-5:]}")
    else:
        print("❌ BOT_TOKEN is empty or missing!")
except Exception as e:
    print(f"❌ Config import failed: {e}")

# 5. Check Flask App Creation
print("Checking Flask App...")
try:
    from flask_app import app
    print("✅ Flask App imported successfully")
except Exception as e:
    print(f"❌ Flask App import failed: {e}")

# 6. Check Bot Application
print("Checking Bot Application...")
try:
    from bot import create_application
    bot_app = create_application()
    print("✅ Bot Application created successfully")
except Exception as e:
    print(f"❌ Bot Application creation failed: {e}")

print("--- DIAGNOSTIC END ---")
