# Platform Adapter System

## Overview

The Platform Adapter System provides a unified interface for integrating the RAG Factory Template with various messaging platforms like Telegram, WhatsApp, Slack, Discord, etc.

This system enables developers to:
- Build conversational AI bots on multiple platforms
- Maintain consistent behavior across platforms
- Easily add new platform integrations
- Handle messages, webhooks, and responses uniformly

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Messaging Platform                        │
│              (Telegram, WhatsApp, Slack, etc.)              │
└────────────────────────┬────────────────────────────────────┘
                         │ Webhook
                         ▼
┌─────────────────────────────────────────────────────────────┐
│                  Platform Adapter                            │
│  • Receives webhook payload                                  │
│  • Validates authenticity                                    │
│  • Converts to normalized PlatformMessage                    │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│                  Message Handler                             │
│  • Gets/creates conversation                                 │
│  • Sends typing indicator                                    │
│  • Generates RAG response                                    │
│  • Formats response                                          │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│                  Platform Adapter                            │
│  • Converts to platform-specific format                      │
│  • Sends message via platform API                            │
└─────────────────────────────────────────────────────────────┘
```

## Components

### 1. PlatformAdapter (Base Interface)

Abstract base class that all platform adapters must implement.

**Location:** `app/services/platforms/base.py`

**Key Methods:**
- `send_message()` - Send a message to the platform
- `send_typing_action()` - Show typing indicator
- `handle_webhook()` - Process incoming webhook
- `verify_webhook()` - Verify webhook authenticity
- `check_health()` - Check adapter health

**Data Classes:**
- `PlatformMessage` - Normalized incoming message format
- `PlatformResponse` - Normalized outgoing response format

### 2. TelegramAdapter

Telegram Bot API integration.

**Location:** `app/services/platforms/telegram_adapter.py`

**Features:**
- HTTP-based API (no heavy dependencies)
- Webhook support with secret token verification
- Markdown formatting support
- Typing indicators
- Reply-to-message support

**Configuration:**
```bash
TELEGRAM_BOT_TOKEN=123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11
TELEGRAM_WEBHOOK_SECRET=my-secret-token
```

### 3. WhatsAppAdapter (Placeholder)

WhatsApp Business API integration (not yet implemented).

**Location:** `app/services/platforms/whatsapp_adapter.py`

**Status:** Placeholder - awaiting implementation

### 4. MessageHandler

Unified message handler that orchestrates the complete message flow.

**Location:** `app/services/platforms/message_handler.py`

**Features:**
- Platform-agnostic message processing
- Conversation management integration
- RAG generation integration
- Error handling with fallback messages
- Command support (/start, /help, /clear, /status)
- Streaming response support (optional)

### 5. PlatformAdapterFactory

Factory for creating platform adapters.

**Location:** `app/services/platforms/factory.py`

**Features:**
- Centralized adapter creation
- Configuration management
- Custom adapter registration
- Project-specific adapter instances

## Usage Examples

### Basic Telegram Bot Integration

```python
from app.services.platforms import TelegramAdapter, MessageHandler
from app.services.llm.factory import get_llm_service
from sqlalchemy.ext.asyncio import AsyncSession

# Initialize services
llm_service = get_llm_service()
telegram_adapter = TelegramAdapter(
    bot_token="123456:ABC-DEF...",
    webhook_secret="my-secret"
)
message_handler = MessageHandler(
    session=db_session,
    llm_service=llm_service
)

# In webhook endpoint
@app.post("/api/v1/webhooks/telegram/{project_id}")
async def telegram_webhook(
    project_id: int,
    payload: dict,
    session: AsyncSession = Depends(get_session)
):
    # Verify webhook
    signature = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    if not await telegram_adapter.verify_webhook(payload, signature):
        raise HTTPException(status_code=401, detail="Invalid signature")
    
    # Handle webhook
    message = await telegram_adapter.handle_webhook(payload)
    if message:
        await message_handler.handle_message(
            message=message,
            adapter=telegram_adapter,
            project_id=project_id
        )
    
    return {"ok": True}
```

### Using the Factory

```python
from app.services.platforms import PlatformAdapterFactory

# Create adapter using factory
config = {
    "bot_token": "123456:ABC-DEF...",
    "webhook_secret": "my-secret"
}
adapter = PlatformAdapterFactory.create_adapter("telegram", config)

# Check available platforms
platforms = PlatformAdapterFactory.get_available_platforms()
print(platforms)  # ['telegram']
```

### Handling Commands

```python
# In webhook handler
message = await adapter.handle_webhook(payload)
if message:
    # Check if it's a command
    if message_handler.is_command(message):
        await message_handler.handle_command(
            message=message,
            adapter=adapter,
            project_id=project_id
        )
    else:
        # Regular message
        await message_handler.handle_message(
            message=message,
            adapter=adapter,
            project_id=project_id
        )
```

### Streaming Responses (Advanced)

```python
# Use streaming for long responses
await message_handler.handle_message_streaming(
    message=message,
    adapter=adapter,
    project_id=project_id,
    chunk_size=50
)
```

## Creating Custom Adapters

To add a new platform (e.g., Slack, Discord):

### Step 1: Create Adapter Class

```python
# app/services/platforms/slack_adapter.py
from typing import Any, Dict, Optional
from .base import PlatformAdapter, PlatformMessage, PlatformResponse

class SlackAdapter(PlatformAdapter):
    def __init__(self, bot_token: str, signing_secret: str):
        self.bot_token = bot_token
        self.signing_secret = signing_secret
        # Initialize Slack client
    
    async def send_message(self, response: PlatformResponse) -> bool:
        # Implement Slack message sending
        pass
    
    async def send_typing_action(self, chat_id: str) -> bool:
        # Implement Slack typing indicator
        pass
    
    async def handle_webhook(self, payload: Dict[str, Any]) -> Optional[PlatformMessage]:
        # Parse Slack webhook payload
        pass
    
    async def verify_webhook(self, payload: Dict[str, Any], signature: str) -> bool:
        # Verify Slack webhook signature
        pass
    
    async def check_health(self) -> bool:
        # Check Slack API connectivity
        pass
```

### Step 2: Register Adapter

```python
from app.services.platforms import PlatformAdapterFactory
from .slack_adapter import SlackAdapter

# Register custom adapter
PlatformAdapterFactory.register_adapter("slack", SlackAdapter)
```

### Step 3: Use Adapter

```python
# Create Slack adapter
config = {
    "bot_token": "xoxb-...",
    "signing_secret": "..."
}
slack_adapter = PlatformAdapterFactory.create_adapter("slack", config)

# Use with message handler
await message_handler.handle_message(
    message=message,
    adapter=slack_adapter,
    project_id=project_id
)
```

## Supported Commands

The MessageHandler supports the following built-in commands:

- `/start` - Welcome message with bot introduction
- `/help` - Display help information and available commands
- `/clear` - Clear conversation history
- `/status` - Show conversation statistics

You can extend command support by modifying the `handle_command()` method in `MessageHandler`.

## Configuration

### Environment Variables

```bash
# Telegram
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_WEBHOOK_SECRET=your_secret_token

# WhatsApp (when implemented)
WHATSAPP_API_TOKEN=your_token
WHATSAPP_PHONE_NUMBER_ID=your_phone_id
WHATSAPP_VERIFY_TOKEN=your_verify_token
```

### Project-Specific Configuration

Platform credentials can be stored per-project in the database:

```python
# Store in project.config JSON field
{
    "telegram_config": {
        "bot_token": "project-specific-token",
        "webhook_secret": "project-secret"
    }
}
```

## Webhook Setup

### Telegram

1. Create bot via @BotFather
2. Get bot token
3. Set webhook:
```bash
curl -X POST "https://api.telegram.org/bot<TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://your-domain.com/api/v1/webhooks/telegram/1",
    "secret_token": "your-secret-token"
  }'
```

### WhatsApp (when implemented)

1. Set up WhatsApp Business API
2. Configure webhook URL in Meta Developer Console
3. Verify webhook with verify_token

## Error Handling

The system includes comprehensive error handling:

1. **Webhook Verification Failures** - Returns 401 Unauthorized
2. **Message Processing Errors** - Sends fallback error message to user
3. **Platform API Errors** - Logs error and attempts retry
4. **Generation Errors** - Returns graceful error message

## Testing

### Unit Tests

```python
import pytest
from app.services.platforms import TelegramAdapter, PlatformMessage

@pytest.mark.asyncio
async def test_telegram_webhook_handling():
    adapter = TelegramAdapter(
        bot_token="test_token",
        webhook_secret="test_secret"
    )
    
    payload = {
        "message": {
            "message_id": 123,
            "from": {"id": 456, "first_name": "Test"},
            "chat": {"id": 456, "type": "private"},
            "date": 1234567890,
            "text": "Hello bot!"
        }
    }
    
    message = await adapter.handle_webhook(payload)
    assert message is not None
    assert message.text == "Hello bot!"
    assert message.platform == "telegram"
```

### Integration Tests

```python
@pytest.mark.asyncio
async def test_message_handler_flow(db_session, mock_llm_service):
    handler = MessageHandler(
        session=db_session,
        llm_service=mock_llm_service
    )
    
    message = PlatformMessage(
        platform="telegram",
        platform_user_id="123",
        platform_chat_id="123",
        text="Test question",
        message_id="456",
        timestamp=datetime.now()
    )
    
    adapter = MockTelegramAdapter()
    success = await handler.handle_message(
        message=message,
        adapter=adapter,
        project_id=1
    )
    
    assert success
    assert adapter.sent_messages > 0
```

## Best Practices

1. **Always verify webhooks** - Prevent unauthorized access
2. **Use typing indicators** - Improve user experience
3. **Handle errors gracefully** - Send user-friendly error messages
4. **Log platform interactions** - Aid debugging and monitoring
5. **Rate limit webhook endpoints** - Prevent abuse
6. **Store credentials securely** - Use environment variables or secrets manager
7. **Test with mock adapters** - Avoid hitting real APIs in tests
8. **Monitor adapter health** - Use health check endpoints

## Troubleshooting

### Webhook Not Receiving Messages

1. Check webhook URL is publicly accessible
2. Verify SSL certificate is valid
3. Check webhook is properly registered with platform
4. Verify secret token matches

### Messages Not Sending

1. Check adapter health: `await adapter.check_health()`
2. Verify API credentials are correct
3. Check platform API status
4. Review error logs for details

### Authentication Failures

1. Verify webhook secret is configured
2. Check signature header name matches platform
3. Ensure signature verification logic is correct

## Future Enhancements

- [ ] WhatsApp Business API implementation
- [ ] Slack integration
- [ ] Discord integration
- [ ] Microsoft Teams integration
- [ ] Message media support (images, files)
- [ ] Rich message formatting (buttons, cards)
- [ ] Webhook retry mechanism
- [ ] Platform-specific analytics

## References

- [Telegram Bot API Documentation](https://core.telegram.org/bots/api)
- [WhatsApp Business API Documentation](https://developers.facebook.com/docs/whatsapp)
- [Platform Adapter Design Pattern](https://en.wikipedia.org/wiki/Adapter_pattern)
