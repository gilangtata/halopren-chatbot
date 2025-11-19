# Telegram Bot Example

A simple Telegram bot that integrates with the RAG Factory Template API.

## Features

- Command handling (/start, /help, /new)
- Conversation context management
- Source attribution
- Error handling
- Typing indicators
- Clean, user-friendly responses

## Prerequisites

- Python 3.9+
- RAG Factory Template backend running
- Telegram Bot Token (from @BotFather)
- Valid API key and project ID

## Setup

### 1. Create a Telegram Bot

1. Open Telegram and search for @BotFather
2. Send `/newbot` command
3. Follow the prompts to create your bot
4. Save the bot token (looks like `123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11`)

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment

```bash
cp .env.example .env
```

Edit `.env` and add your credentials:

```bash
TELEGRAM_BOT_TOKEN=your-bot-token-from-botfather
API_BASE_URL=http://localhost:8000
API_KEY=your-rag-api-key
PROJECT_ID=your-project-id
```

### 4. Start the Bot

```bash
python bot.py
```

You should see:
```
INFO - Starting Telegram bot...
INFO - Bot started! Press Ctrl+C to stop.
```

### 5. Test the Bot

1. Open Telegram and search for your bot
2. Send `/start` to begin
3. Ask a question about your documents
4. The bot will respond with an answer and sources

## Usage

### Commands

- `/start` - Welcome message and introduction
- `/help` - Show help information
- `/new` - Start a new conversation (clears context)

### Asking Questions

Simply send any text message:

```
User: What is the refund policy?
Bot: According to our policy, refunds are available within 30 days...

📚 Sources:
1. refund-policy.pdf (95% match)
2. terms-of-service.pdf (87% match)
```

## How It Works

### Architecture

```
Telegram User
    ↓
Telegram Bot API
    ↓
bot.py (This script)
    ↓
RAG Factory API
    ↓
Response back to user
```

### Conversation Management

The bot maintains conversation context per user:

```python
# Store conversation IDs
user_conversations = {
    user_id_1: "conv-uuid-1",
    user_id_2: "conv-uuid-2",
}
```

Each user gets their own conversation thread, maintaining context across messages.

### API Integration

```python
# Simple API client
class RAGClient:
    def chat(self, message, conversation_id=None):
        response = requests.post(
            f"{base_url}/api/v1/projects/{project_id}/chat",
            headers={"X-API-Key": api_key},
            json={
                "message": message,
                "conversation_id": conversation_id
            }
        )
        return response.json()
```

## Customization

### Add More Commands

```python
async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show conversation statistics."""
    user_id = update.effective_user.id
    conv_id = user_conversations.get(user_id)
    
    if not conv_id:
        await update.message.reply_text("No active conversation")
        return
    
    # Fetch stats from API
    stats = rag_client.get_conversation_stats(conv_id)
    await update.message.reply_text(f"Messages: {stats['message_count']}")

# Register the handler
application.add_handler(CommandHandler("stats", stats_command))
```

### Add Inline Buttons

```python
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # ... get response ...
    
    # Add buttons
    keyboard = [
        [
            InlineKeyboardButton("👍 Helpful", callback_data="helpful"),
            InlineKeyboardButton("👎 Not helpful", callback_data="not_helpful")
        ],
        [InlineKeyboardButton("🔄 Regenerate", callback_data="regenerate")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        reply_text,
        reply_markup=reply_markup
    )
```

### Add File Upload

```python
async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle document uploads."""
    document = update.message.document
    
    # Download file
    file = await document.get_file()
    file_path = f"/tmp/{document.file_name}"
    await file.download_to_drive(file_path)
    
    # Upload to RAG API
    with open(file_path, 'rb') as f:
        response = requests.post(
            f"{API_BASE_URL}/api/v1/projects/{PROJECT_ID}/documents/upload",
            headers={"X-API-Key": API_KEY},
            files={"file": f}
        )
    
    await update.message.reply_text("✅ Document uploaded successfully!")

# Register handler
application.add_handler(MessageHandler(filters.Document.ALL, handle_document))
```

## Deployment

### Using systemd (Linux)

Create `/etc/systemd/system/telegram-bot.service`:

```ini
[Unit]
Description=RAG Telegram Bot
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/telegram-bot
Environment="PATH=/path/to/venv/bin"
ExecStart=/path/to/venv/bin/python bot.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl enable telegram-bot
sudo systemctl start telegram-bot
sudo systemctl status telegram-bot
```

### Using Docker

Create `Dockerfile`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py .
COPY .env .

CMD ["python", "bot.py"]
```

Build and run:

```bash
docker build -t rag-telegram-bot .
docker run -d --name telegram-bot rag-telegram-bot
```

### Using Webhook (Production)

For production, use webhooks instead of polling:

```python
def main():
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    
    # ... register handlers ...
    
    # Use webhook instead of polling
    application.run_webhook(
        listen="0.0.0.0",
        port=8443,
        url_path="telegram",
        webhook_url=f"https://your-domain.com/telegram"
    )
```

## Troubleshooting

### Bot doesn't respond

1. Check bot is running: `ps aux | grep bot.py`
2. Check logs for errors
3. Verify API credentials in `.env`
4. Test API directly: `curl http://localhost:8000/api/v1/health`

### "Invalid API key" error

- Verify API key starts with `rag_`
- Check project ID matches the API key's project
- Ensure API key hasn't expired

### Timeout errors

- Increase timeout in `rag_client.chat()`: `timeout=60`
- Check backend is responding: `curl http://localhost:8000/docs`
- Verify network connectivity

### Rate limiting

If you hit rate limits:

1. Add delay between requests
2. Request higher rate limits for your API key
3. Implement request queuing

## Next Steps

- Add user authentication
- Implement feedback collection
- Add analytics and logging
- Create admin commands
- Add multi-language support
- Implement conversation export
- Add voice message support

## License

MIT License - feel free to use and modify.
