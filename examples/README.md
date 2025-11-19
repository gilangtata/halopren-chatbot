# RAG Factory Template - Example Applications

This directory contains example applications demonstrating how to use the RAG Factory Template.

## Examples

1. **Simple Web Chat Interface** (`web-chat/`) - Basic HTML/JavaScript chat interface
2. **Telegram Bot** (`telegram-bot/`) - Complete Telegram bot implementation
3. **WhatsApp Bot** (`whatsapp-bot/`) - WhatsApp Business API bot
4. **CLI Client** (`cli-client/`) - Command-line interface for RAG queries

## Prerequisites

- RAG Factory Template backend running (see main README.md)
- Valid API key (create via `/api/v1/projects/{id}/api-keys`)
- Python 3.9+ (for Python examples)
- Node.js 16+ (for web examples)

## Quick Start

Each example directory contains its own README with specific setup instructions.

### General Setup

1. Start the RAG Factory backend:
   ```bash
   cd backend
   docker-compose up -d
   ```

2. Create a project and API key:
   ```bash
   # Create project
   curl -X POST http://localhost:8000/api/v1/projects \
     -H "Content-Type: application/json" \
     -d '{"name": "My Project", "description": "Test project"}'
   
   # Create API key (replace {project_id} with your project ID)
   curl -X POST http://localhost:8000/api/v1/projects/{project_id}/api-keys \
     -H "Content-Type: application/json" \
     -d '{"name": "Example App Key"}'
   ```

3. Save the API key - you'll need it for the examples

4. Upload some documents to your project:
   ```bash
   curl -X POST http://localhost:8000/api/v1/projects/{project_id}/documents/upload \
     -H "X-API-Key: your-api-key" \
     -F "file=@document.pdf"
   ```

## Example Overview

### 1. Simple Web Chat Interface

A minimal single-page application demonstrating:
- API key authentication
- Sending chat messages
- Displaying responses with sources
- Conversation history

**Tech Stack**: HTML, CSS, vanilla JavaScript

### 2. Telegram Bot

A complete Telegram bot implementation showing:
- Webhook setup
- Message handling
- Conversation management
- Error handling

**Tech Stack**: Python, python-telegram-bot

### 3. WhatsApp Bot

WhatsApp Business API integration demonstrating:
- Webhook verification
- Message processing
- Media handling
- Template messages

**Tech Stack**: Python, Flask, WhatsApp Business API

### 4. CLI Client

Command-line interface for:
- Interactive chat sessions
- Document upload
- Project management
- Batch queries

**Tech Stack**: Python, Click, Rich

## Configuration

All examples use environment variables for configuration. Copy `.env.example` to `.env` in each example directory and update with your values:

```bash
# Common configuration
API_BASE_URL=http://localhost:8000
API_KEY=your-api-key-here
PROJECT_ID=your-project-id
```

## Development

Each example is designed to be:
- **Minimal**: Only essential code, easy to understand
- **Self-contained**: Can run independently
- **Well-documented**: Inline comments and README
- **Customizable**: Easy to modify for your needs

## Support

For issues or questions:
- Check the main documentation: `../README.md`
- Review API documentation: http://localhost:8000/docs
- Check example-specific README files

## License

These examples are provided under the same license as the RAG Factory Template (MIT).
