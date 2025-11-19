#!/usr/bin/env python3
"""
Simple Telegram Bot Example for RAG Factory Template

This example demonstrates how to create a Telegram bot that integrates
with the RAG Factory Template API.

Requirements:
    pip install python-telegram-bot requests python-dotenv

Usage:
    1. Create a bot with @BotFather on Telegram
    2. Configure root .env file with TELEGRAM_BOT_TOKEN, API_KEY, PROJECT_ID
    3. Run: python bot.py
"""

import os
import logging
from pathlib import Path
from typing import Optional

import requests
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from dotenv import load_dotenv

# Load environment variables from local .env (not root!)
# This ensures clean separation between backend and client configs
local_dir = Path(__file__).parent
env_path = local_dir / ".env"
load_dotenv(dotenv_path=env_path)

# Fallback: try root .env if local not found (for backward compatibility)
if not env_path.exists():
    project_root = Path(__file__).parent.parent.parent
    env_path = project_root / ".env"
    load_dotenv(dotenv_path=env_path)
    logger.warning(
        f"Using root .env file. Please create {local_dir}/.env for clean separation. "
        f"See {local_dir}/.env.example for template."
    )

# Configuration
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
API_KEY = os.getenv("API_KEY")
PROJECT_ID = os.getenv("PROJECT_ID")

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)


class RAGClient:
    """Simple client for RAG Factory API."""
    
    def __init__(self, base_url: str, api_key: str, project_id: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.project_id = project_id
        self.session = requests.Session()
        self.session.headers.update({
            "X-API-Key": api_key,
            "Content-Type": "application/json"
        })
    
    def chat(
        self,
        message: str,
        conversation_id: Optional[str] = None
    ) -> dict:
        """
        Send a chat message to the RAG API.
        
        Args:
            message: User message
            conversation_id: Optional conversation ID for context
        
        Returns:
            dict: API response with 'response', 'conversation_id', 'sources'
        """
        url = f"{self.base_url}/api/v1/projects/{self.project_id}/chat"
        
        payload = {
            "message": message,
            "stream": False
        }
        
        if conversation_id:
            payload["conversation_id"] = conversation_id
        
        try:
            response = self.session.post(url, json=payload, timeout=30)
            response.raise_for_status()
            return response.json()
        
        except requests.exceptions.RequestException as e:
            logger.error(f"API request failed: {e}")
            raise


# Store conversation IDs per user
user_conversations = {}


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    user = update.effective_user
    
    welcome_message = f"""
👋 Hello {user.first_name}!

I'm a RAG-powered assistant. I can answer questions based on the documents in my knowledge base.

**Commands:**
/start - Show this message
/new - Start a new conversation
/help - Show help information

Just send me a message to get started!
    """
    
    await update.message.reply_text(welcome_message.strip())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command."""
    help_text = """
**How to use this bot:**

1. Simply send me any question
2. I'll search my knowledge base and provide an answer
3. I remember our conversation context
4. Use /new to start a fresh conversation

**Tips:**
- Be specific in your questions
- I'll cite sources when available
- If I don't know something, I'll tell you

**Commands:**
/start - Welcome message
/new - Start new conversation
/help - This help message
    """
    
    await update.message.reply_text(help_text.strip())


async def new_conversation_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /new command to start a new conversation."""
    user_id = update.effective_user.id
    
    # Clear conversation ID
    if user_id in user_conversations:
        del user_conversations[user_id]
    
    await update.message.reply_text(
        "✨ Started a new conversation! Previous context has been cleared."
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle regular text messages."""
    user_id = update.effective_user.id
    user_message = update.message.text
    
    # Show typing indicator
    await update.message.chat.send_action("typing")
    
    try:
        # Get or create RAG client
        rag_client = RAGClient(API_BASE_URL, API_KEY, PROJECT_ID)
        
        # Get conversation ID for this user
        conversation_id = user_conversations.get(user_id)
        
        # Send message to RAG API
        logger.info(f"User {user_id} asked: {user_message}")
        response = rag_client.chat(user_message, conversation_id)
        
        # Save conversation ID
        if response.get("conversation_id"):
            user_conversations[user_id] = response["conversation_id"]
        
        # Format response
        reply_text = response["response"]
        
        # Add sources if available
        sources = response.get("sources", [])
        if sources:
            reply_text += "\n\n📚 **Sources:**\n"
            for idx, source in enumerate(sources[:3], 1):  # Show max 3 sources
                doc_name = source.get("document_name", "Unknown")
                similarity = source.get("similarity", 0)
                reply_text += f"{idx}. {doc_name} ({similarity:.0%} match)\n"
        
        # Send response
        await update.message.reply_text(reply_text)
        logger.info(f"Responded to user {user_id}")
    
    except requests.exceptions.Timeout:
        await update.message.reply_text(
            "⏱️ Sorry, the request timed out. Please try again."
        )
    
    except requests.exceptions.HTTPError as e:
        logger.error(f"HTTP error: {e}")
        await update.message.reply_text(
            "❌ Sorry, I encountered an error. Please try again later."
        )
    
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ An unexpected error occurred. Please try again."
        )


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle errors."""
    logger.error(f"Update {update} caused error {context.error}")


def main():
    """Start the bot."""
    # Validate configuration
    if not TELEGRAM_BOT_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN not set in environment")
    if not API_KEY:
        raise ValueError("API_KEY not set in environment")
    if not PROJECT_ID:
        raise ValueError("PROJECT_ID not set in environment")
    
    logger.info("Starting Telegram bot...")
    logger.info(f"API Base URL: {API_BASE_URL}")
    logger.info(f"Project ID: {PROJECT_ID}")
    
    # Create application
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    
    # Register handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("new", new_conversation_command))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )
    application.add_error_handler(error_handler)
    
    # Start bot
    logger.info("Bot started! Press Ctrl+C to stop.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
