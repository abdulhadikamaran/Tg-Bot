
from flask import Flask, request, jsonify, send_from_directory
from telegram import Update
from bot import create_application
import asyncio
from database import init_db
import os

# Initialize Flask
# We point static_folder to 'website' so Flask knows where to look
app = Flask(__name__, static_folder='website')

# Initialize Database
init_db()

# Initialize Bot Application
# NOTE: In a WSGI environment (like PythonAnywhere), we create the application once.
bot_app = create_application()

@app.route('/')
def index():
    # Serve the main landing page
    return send_from_directory('website', 'index.html')

@app.route('/style.css')
def style():
    # Serve the stylesheet
    return send_from_directory('website', 'style.css')

@app.route('/webhook', methods=['POST'])
def webhook():
    """Handle incoming Telegram updates."""
    # Verify Secret Token
    secret_token = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    from config import SECRET_TOKEN
    
    if secret_token != SECRET_TOKEN:
        return "Unauthorized", 403

    if request.method == "POST":
        async def process():
            # Using the application as a context manager ensures it's initialized
            # and shut down correctly for this specific event loop.
            async with bot_app:
                update = Update.de_json(request.get_json(force=True), bot_app.bot)
                await bot_app.process_update(update)

        try:
            asyncio.run(process())
            return "OK"
        except Exception as e:
            print(f"Error processing update: {e}")
            return "Error", 500
            
    return "Invalid Method"

@app.route('/set_webhook', methods=['GET'])
def set_webhook():
    """Helper route to set the webhook manually."""
    # Get the domain from the request
    host_url = request.host_url
    webhook_url = f"{host_url}webhook"
    
    async def _set():
        from config import SECRET_TOKEN
        # Initialize the bot for this operation
        async with bot_app:
            await bot_app.bot.set_webhook(webhook_url, secret_token=SECRET_TOKEN)
            return await bot_app.bot.get_webhook_info()

    try:
        info = asyncio.run(_set())
        return jsonify({
            "status": "Webhook set successfully", 
            "url": webhook_url, 
            "info": str(info)
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    # For local testing only
    app.run(debug=True, port=5000)
