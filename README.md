# RAG API Factory

Multi-tenant RAG (Retrieval-Augmented Generation) platform dengan dukungan multi-platform (Telegram, WhatsApp, Web).

## Quick Start

### One-Command Setup (Recommended)

```bash
make setup
```

Perintah ini akan otomatis:
- Membuat file `.env` dari template
- Setup Python virtual environment
- Install semua dependencies
- Start Docker services (PostgreSQL + MinIO)
- Run database migrations
- Verifikasi semua services

Setelah setup selesai, jalankan aplikasi:

**Development Mode:**
```bash
# Terminal 1 - Backend API (development)
source venv/bin/activate
./start-backend.sh    # Auto-reload enabled, binds to 0.0.0.0:8000

# Terminal 2 - Celery Worker (optional, untuk background processing)
source venv/bin/activate
./start-celery.sh
```

**Production Mode:**
```bash
# Option 1: Direct run (manual)
source venv/bin/activate
./start-production.sh  # Optimized for production, binds to 127.0.0.1:8000

# Option 2: Systemd service (recommended for VPS)
sudo systemctl start rag-api-factory
sudo systemctl status rag-api-factory

# See DEPLOYMENT.md for full production setup with Nginx
```

API akan tersedia di:
- **API Backend**: http://localhost:8000
- **API Docs (Swagger)**: http://localhost:8000/docs
- **MinIO Console**: http://localhost:9001 (minioadmin/minioadmin123)

Untuk panduan lengkap, lihat [SETUP.md](SETUP.md)

## Prerequisites

**Development:**
- **Python 3.11 or 3.12** (Python 3.13 not fully supported yet)
- **Docker & Docker Compose**
- **Make**

**Production (Additional):**
- **Nginx** (or Caddy as reverse proxy)
- **Systemd** (for service management)
- **Certbot** (for SSL/TLS)

See [SETUP.md](SETUP.md) for development setup
See [DEPLOYMENT.md](DEPLOYMENT.md) for production deployment

## Tech Stack

- **Backend**: FastAPI (Python 3.11+)
- **Database**: PostgreSQL 16 + pgvector
- **Queue**: Celery (database-backed, no Redis needed)
- **Storage**: MinIO (development) / S3-compatible (production)
- **LLM**: Google Gemini (default), OpenAI, Anthropic
- **Embeddings**: sentence-transformers (local)

## Features

- **Two-Tier Authentication**: Super Admin + Project API Keys
- **Multi-Project Support**: Isolated workspaces per client
- **Multi-Agent System**: Frontliner + Expert agents
- **Conversation Management**: Context-aware chat history
- **Platform Adapters**: Telegram, WhatsApp integration
- **Document Processing**: PDF, TXT, DOCX, MD support
- **Semantic Search**: Vector similarity with pgvector
- **Customizable Chunking**: Multiple strategies
- **Background Processing**: Async tasks with Celery

## Authentication & Authorization

### 🔑 Two-Tier Authentication System

This API uses a secure two-tier authentication model for isolated multi-project management:

#### 1. Super Admin API Key

**Purpose**: Administrative operations (creating projects, managing clients)

**Setup**:
```bash
# Generate a secure super admin key
python -c "import secrets; print('rag_' + secrets.token_urlsafe(48))"

# Add to .env file
SUPER_ADMIN_API_KEY=rag_<generated_key_here>
```

**Usage**:
```bash
# Create a new project for a client
curl -X POST http://localhost:8000/api/v1/projects \
  -H "X-API-Key: ${SUPER_ADMIN_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Client XYZ Project",
    "description": "RAG system for customer support",
    "slug": "client-xyz"
  }'
```

**Response** (save the `full_key`!):
```json
{
  "project": {
    "id": 1,
    "name": "Client XYZ Project",
    "slug": "client-xyz",
    "is_active": true,
    ...
  },
  "api_key": {
    "id": 1,
    "name": "Default API Key",
    "key_prefix": "rag_abc12345",
    "full_key": "rag_abc123def456...",
    "created_at": "2025-11-15T10:30:00Z"
  }
}
```

**⚠️ Security**:
- Store super admin key **only** in `.env` file (never commit to git)
- **Never** share super admin key with clients
- Rotate periodically for security

#### 2. Project API Keys

**Purpose**: Client operations (upload documents, chat, search)

**Scoping**: Each API key is tied to a specific project and can **only** access that project's data

**Client Workflow**:
1. Receive project API key from administrator
2. Use key in all API requests
3. Access only their project resources

**Usage Example**:
```bash
# Upload document (as client)
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "X-API-Key: rag_client_api_key_here" \
  -F "file=@document.pdf"

# Chat with RAG
curl -X POST http://localhost:8000/api/v1/chat \
  -H "X-API-Key: rag_client_api_key_here" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What is the refund policy?"
  }'
```

#### Authorization Matrix

| Operation | Super Admin | Project API Key |
|-----------|-------------|-----------------|
| Create Project | ✅ | ❌ |
| List All Projects | ✅ | ❌ |
| Create API Key | ✅ | ✅ (own project only) |
| Upload Document | ✅ | ✅ (own project only) |
| Chat/Query | ✅ | ✅ (own project only) |
| Delete Project | ✅ | ❌ |

### Authentication Flow Diagram

```
┌─────────────┐
│   Client    │ Requests new project
│  (via you)  │
└──────┬──────┘
       │
       ▼
┌─────────────────────────────────────────┐
│  Admin: Create Project with Super Key   │
│  POST /api/v1/projects                  │
│  X-API-Key: ${SUPER_ADMIN_API_KEY}      │
└──────┬──────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────┐
│  API Returns:                           │
│  - Project Details                      │
│  - First API Key (full_key)             │
└──────┬──────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────┐
│  Share API Key with Client              │
│  (via secure channel)                   │
└──────┬──────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────┐
│  Client Uses API Key                    │
│  - Upload documents                     │
│  - Chat with RAG                        │
│  - Manage their data                    │
└─────────────────────────────────────────┘
```

### Quick Start for Administrators

**Step 1: Setup Super Admin Key**
```bash
# Generate key
python -c "import secrets; print('rag_' + secrets.token_urlsafe(48))"

# Add to .env
echo "SUPER_ADMIN_API_KEY=rag_<your_generated_key>" >> .env

# Restart API
make restart
```

**Step 2: Create First Project**
```bash
export SUPER_ADMIN_KEY="your_super_admin_key_here"

curl -X POST http://localhost:8000/api/v1/projects \
  -H "X-API-Key: ${SUPER_ADMIN_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "My First Project",
    "description": "Testing project"
  }'

# Save the returned full_key!
```

**Step 3: Share API Key with Client**
```bash
# Send via secure channel (email, encrypted message, etc.)
# Client can now use this key for all operations
```

## Configuration

**SINGLE .env FILE** - Semua konfigurasi di satu tempat (root directory):
- Backend FastAPI
- Docker Compose
- Examples (Telegram bot, CLI client)

File `.env` di root adalah **single source of truth**.

### Minimal Configuration

Edit `.env` dan set minimal:
```env
GOOGLE_API_KEY=your-gemini-api-key-here
```

### For Development (Python venv)
```env
POSTGRES_SERVER=localhost
MINIO_ENDPOINT=localhost:9000
```

### For Production (Docker)
```env
POSTGRES_SERVER=postgres
MINIO_ENDPOINT=minio:9000
```

Full configuration options ada di [.env.example](.env.example)

## Makefile Commands

### Setup Commands
```bash
make setup              # One-command setup (interactive)
make quick-setup        # Quick setup tanpa konfirmasi (untuk CI/CD)
make install-deps       # Install/update Python dependencies
make check-requirements # Check dependencies
```

### Service Management
```bash
make status            # Status semua services
make up                # Start semua services
make down              # Stop semua services
make restart           # Restart semua services
make logs              # View logs (follow mode)
make logs-tail         # View last 100 lines
make health            # Health check semua services
```

### Database Operations
```bash
make db-migrate        # Run database migrations
make db-shell          # Access PostgreSQL shell
make db-status         # Database statistics
make db-backup         # Backup database
make db-restore FILE=  # Restore dari backup
make db-reset          # Reset database (WARNING: hapus semua data)
```

### Database Migrations (Alembic)
```bash
make db-migrate-auto MSG="description"    # Auto-generate migration
make db-migrate-manual MSG="description"  # Create manual migration
make db-migrate-downgrade                 # Rollback migration
make db-migrate-status                    # Current status
make db-migrate-history                   # Migration history
```

### Project Management
```bash
make project-create NAME="My Project" SLUG="my-project"
make project-list                          # List all projects
make project-show ID=1                     # Show project details
make project-stats ID=1                    # Project statistics
make project-delete ID=1                   # Delete project
```

### API Key Management
```bash
make apikey-list PROJECT_ID=1    # List API keys
make apikey-revoke KEY_ID=1      # Revoke API key
make apikey-delete KEY_ID=1      # Delete API key
```

### Conversation Management
```bash
make conversation-list PROJECT_ID=1     # List conversations
make conversation-show CONV_ID=1        # Show details
make conversation-clear CONV_ID=1       # Clear history
make conversation-stats PROJECT_ID=1    # Statistics
```

### Development Helpers
```bash
make dev               # Start services dan show logs
make fresh-start       # Clear logs dan restart
make clean             # Stop dan remove containers
make reset-all         # Complete reset (WARNING: hapus semua!)
```

Full list: `make help`

## API Endpoints

### Health Check
```bash
GET /health
```

### Projects
```bash
GET    /api/v1/projects
POST   /api/v1/projects
GET    /api/v1/projects/{id}
PUT    /api/v1/projects/{id}
DELETE /api/v1/projects/{id}
```

### API Keys
```bash
POST   /api/v1/projects/{project_id}/api-keys
GET    /api/v1/projects/{project_id}/api-keys
DELETE /api/v1/projects/{project_id}/api-keys/{key_id}
```

### Documents
```bash
POST   /api/v1/projects/{project_id}/documents/upload
GET    /api/v1/projects/{project_id}/documents
GET    /api/v1/projects/{project_id}/documents/{doc_id}
DELETE /api/v1/projects/{project_id}/documents/{doc_id}
```

### Chat
```bash
POST   /api/v1/projects/{project_id}/chat
GET    /api/v1/projects/{project_id}/conversations
GET    /api/v1/projects/{project_id}/conversations/{conv_id}
```

### Webhooks (Platform Integration)
```bash
POST   /api/v1/webhooks/telegram/{project_id}
POST   /api/v1/webhooks/whatsapp/{project_id}
```

Full documentation: http://localhost:8000/docs

## Examples

### Telegram Bot

Setup dan jalankan Telegram bot:

```bash
# Set TELEGRAM_BOT_TOKEN di .env
nano .env

# Jalankan bot
cd examples/telegram-bot
pip install -r requirements.txt
python bot.py
```

Bot akan menggunakan konfigurasi dari `.env` di root directory.

Lihat [examples/telegram-bot/README.md](examples/telegram-bot/README.md) untuk detail.

### CLI Client

Interactive CLI untuk testing:

```bash
cd examples/cli-client
pip install -r requirements.txt

# Chat
python rag_cli.py chat "Your question here"

# Upload document
python rag_cli.py upload document.pdf

# Search
python rag_cli.py search "query"
```

Lihat [examples/cli-client/README.md](examples/cli-client/README.md) untuk detail.

### Web Chat (Coming Soon)

Web-based chat interface.

## Development

### Manual Setup

Jika tidak ingin menggunakan `make setup`:

```bash
# 1. Setup environment
cp .env.example .env
nano .env  # Set GOOGLE_API_KEY

# 2. Create venv
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 3. Start Docker services
cd infrastructure/docker
docker compose up -d
cd ../..

# 4. Run migrations
alembic upgrade head

# 5. Start backend
./start-backend.sh
```

### Start Backend Manually

```bash
source venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Start Celery Worker Manually

```bash
source venv/bin/activate
celery -A app.core.celery worker --loglevel=info
```

## Testing

Run tests:

```bash
source venv/bin/activate
pytest
```

Run with coverage:

```bash
pytest --cov=app --cov-report=html
```

## Project Structure

```
rag-api-factory/
├── app/                          # Main application
│   ├── api/                      # API endpoints
│   │   └── v1/                  # API v1
│   ├── core/                     # Core configuration
│   ├── models/                   # Database models
│   ├── schemas/                  # Pydantic schemas
│   ├── services/                 # Business logic
│   └── main.py                   # FastAPI app
├── alembic/                      # Database migrations
├── examples/                     # Example integrations
│   ├── telegram-bot/            # Telegram bot example
│   ├── cli-client/              # CLI client example
│   └── web-chat/                # Web chat (coming soon)
├── infrastructure/
│   └── docker/                  # Docker compose
│       └── docker-compose.yml   # Services definition
├── scripts/                      # Utility scripts
├── .env.example                  # Environment template
├── Makefile                      # Make commands
├── requirements.txt              # Python dependencies
├── start-backend.sh             # Backend starter
├── start-celery.sh              # Celery starter
├── start-dev.sh                 # Dev environment starter
└── README.md                     # This file
```

## Documentation

- **[SETUP.md](SETUP.md)** - Complete setup guide
- **[PETUNJUK_PENGGUNAAN.md](PETUNJUK_PENGGUNAAN.md)** - Panduan lengkap (Indonesian)
- **[ARSITEKTUR_RAG_TELEGRAM.md](ARSITEKTUR_RAG_TELEGRAM.md)** - Architecture overview
- **[AGENT_SYSTEM.md](AGENT_SYSTEM.md)** - Multi-agent system
- **[PLATFORM_ADAPTERS.md](PLATFORM_ADAPTERS.md)** - Platform integrations
- **[MIGRATION_GUIDE.md](MIGRATION_GUIDE.md)** - Migration guide
- **[.env.example](.env.example)** - All configuration options

## Troubleshooting

### Port already in use

```bash
# Check port usage
sudo lsof -i :5432
sudo lsof -i :9000

# Change port in .env
POSTGRES_PORT=5433
MINIO_ENDPOINT=localhost:9001
```

### Docker permission denied

```bash
sudo usermod -aG docker $USER
newgrp docker
```

### Migration failed

```bash
# Check database connection
make health

# Check migration status
make db-migrate-status

# Force migrations
make db-migrate
```

### Dependencies installation failed

```bash
# Ubuntu/Debian
sudo apt install build-essential python3-dev libpq-dev

# Reinstall
pip install --upgrade pip
pip install -r requirements.txt
```

More troubleshooting: [SETUP.md](SETUP.md#common-issues--solutions)

## Contributing

1. Fork repository
2. Create feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add AmazingFeature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Open Pull Request

## License

MIT License - see LICENSE file for details

## Support

- GitHub Issues: Create issue di repository
- Documentation: Lihat folder docs/
- API Docs: http://localhost:8000/docs

---

**Made with ❤️ using FastAPI, PostgreSQL, and Google Gemini**
