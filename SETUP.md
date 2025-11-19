# Setup Guide - RAG API Factory

Panduan lengkap untuk setup dan menjalankan RAG API Factory.

## 🚀 Quick Start - One Command Setup

Cara tercepat dan termudah:

```bash
make setup
```

Perintah ini akan otomatis:
1. ✅ Membuat file `.env` dari template (jika belum ada)
2. ✅ Membuat Python virtual environment
3. ✅ Install semua dependencies Python
4. ✅ Start Docker services (PostgreSQL + MinIO)
5. ✅ Run database migrations (Alembic)
6. ✅ Verifikasi semua services berjalan dengan baik

### Output Example

```
🚀 RAG Factory Template - Complete Setup
==========================================

This will setup:
  ✓ Environment configuration (.env)
  ✓ Python virtual environment
  ✓ Python dependencies
  ✓ Docker services (PostgreSQL + MinIO)
  ✓ Database migrations

Continue? (y/n): y

📝 Step 1/5: Checking environment configuration...
   ✓ .env file exists

🐍 Step 2/5: Setting up Python virtual environment...
   ✓ Virtual environment created
   ✓ Dependencies installed

🐳 Step 3/5: Starting Docker services...
   ✓ Docker services started

📊 Step 4/5: Running database migrations...
   ✓ Migrations completed

🔍 Step 5/5: Verifying setup...
   ✓ All services ready

==========================================
✅ Setup Complete!
```

## 🏃 Quick Setup (Non-Interactive)

Untuk CI/CD atau skrip otomatis tanpa konfirmasi:

```bash
make quick-setup
```

## Prerequisites

Sebelum menjalankan setup, pastikan terinstall:

- **Python 3.11 atau 3.12** (RECOMMENDED) - `python3 --version`
  - ⚠️ **PENTING**: Python 3.13 belum sepenuhnya didukung karena beberapa dependencies tidak memiliki pre-built wheels
  - ✅ Gunakan Python 3.11 atau 3.12 untuk pengalaman terbaik
- **Docker & Docker Compose** - `docker --version && docker compose version`
- **Make** - `make --version`
- **Git** - (optional) `git --version`

### Install Prerequisites (Ubuntu/Debian)

```bash
# Update package list
sudo apt update

# Install Python 3.11 (RECOMMENDED)
sudo apt install python3.11 python3.11-venv python3.11-dev

# Atau Python 3.12
# sudo apt install python3.12 python3.12-venv python3.12-dev

# Install build essentials (diperlukan untuk beberapa dependencies)
sudo apt install build-essential

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# Install Docker Compose (if not included)
sudo apt install docker-compose-plugin

# Install Make
sudo apt install make

# Logout and login again for docker group to take effect
```

### Install Prerequisites (macOS)

```bash
# Install Homebrew (if not installed)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Install Python
brew install python@3.11

# Install Docker Desktop
brew install --cask docker

# Make is pre-installed on macOS
```

## Manual Setup (Step by Step)

Jika ingin lebih control terhadap proses setup:

### 1. Clone Repository

```bash
git clone <repository-url>
cd rag-api-factory
```

### 2. Setup Environment Variables

```bash
# Copy template
cp .env.example .env

# Edit configuration
nano .env
```

**REQUIRED**: Set minimal konfigurasi ini:
```env
GOOGLE_API_KEY=your-gemini-api-key-here
```

**Optional**: Konfigurasi tambahan
```env
# LLM Provider (default: gemini)
LLM_PROVIDER=gemini
LLM_MODEL=gemini-2.5-flash

# Telegram Bot (if using)
TELEGRAM_BOT_TOKEN=your_telegram_bot_token

# Storage (default: minio untuk development)
STORAGE_BACKEND=minio
```

### 3. Create Python Virtual Environment

```bash
python3 -m venv venv
source venv/bin/activate
```

### 4. Install Dependencies

```bash
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

### 5. Start Docker Services

```bash
cd infrastructure/docker
docker compose up -d
cd ../..
```

Verifikasi services:
```bash
make status
```

### 6. Run Database Migrations

```bash
source venv/bin/activate  # if not already activated
alembic upgrade head
```

atau menggunakan make:
```bash
make db-migrate
```

### 7. Verify Setup

```bash
make health
```

## Running the Application

### Start Backend API

```bash
# Terminal 1
source venv/bin/activate
./start-backend.sh
```

Atau manual:
```bash
source venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API akan tersedia di: `http://localhost:8000`
API Docs (Swagger): `http://localhost:8000/docs`

### Start Celery Worker (Optional)

Untuk background task processing:

```bash
# Terminal 2
source venv/bin/activate
./start-celery.sh
```

Atau manual:
```bash
source venv/bin/activate
celery -A app.core.celery worker --loglevel=info
```

## Service URLs

Setelah setup selesai:

| Service | URL | Credentials |
|---------|-----|-------------|
| Backend API | http://localhost:8000 | - |
| API Docs | http://localhost:8000/docs | - |
| MinIO Console | http://localhost:9001 | minioadmin / minioadmin123 |
| PostgreSQL | localhost:5432 | ragfactory / ragfactory |

## Common Issues & Solutions

### Issue: Port Already in Use

**Error**: `Bind for 0.0.0.0:5432 failed: port is already allocated`

**Solution**:
```bash
# Check what's using the port
sudo lsof -i :5432

# Stop conflicting service or change port in .env
POSTGRES_PORT=5433
```

### Issue: Docker Permission Denied

**Error**: `permission denied while trying to connect to Docker daemon`

**Solution**:
```bash
# Add user to docker group
sudo usermod -aG docker $USER

# Logout and login again, or:
newgrp docker
```

### Issue: Python Version Mismatch

**Error**: `Python 3.11 or 3.12 is required`

**Solution**:
```bash
# Install Python 3.11 (RECOMMENDED untuk production)
sudo apt update
sudo apt install python3.11 python3.11-venv python3.11-dev build-essential

# Or Python 3.12
# sudo apt install python3.12 python3.12-venv python3.12-dev build-essential

# Or use pyenv for version management
pyenv install 3.11.9
pyenv local 3.11.9

# Verify installation
python3.11 --version
```

### Issue: NumPy Build Error (Python 3.13)

**Error**: `Cannot compile Python.h` atau `numpy build failed`

**Root Cause**: Python 3.13 belum didukung penuh oleh beberapa dependencies

**Solution**: **Downgrade ke Python 3.11 atau 3.12**
```bash
# Remove existing venv
rm -rf venv/

# Install Python 3.11
sudo apt install python3.11 python3.11-venv python3.11-dev build-essential

# Run setup again
make setup
```

### Issue: Dependencies Installation Failed

**Error**: Various pip installation errors

**Solution**:
```bash
# Update pip
pip install --upgrade pip setuptools wheel

# Install build dependencies (Ubuntu/Debian)
sudo apt install build-essential python3-dev libpq-dev

# Try installing again
pip install -r requirements.txt
```

### Issue: Database Migration Failed

**Error**: `alembic.util.exc.CommandError`

**Solution**:
```bash
# Check database connection
make health

# Reset and re-run migrations
make db-reset  # WARNING: deletes all data
make db-migrate

# Or check migration status
make db-migrate-status
```

## Updating the Application

### Update Dependencies

```bash
source venv/bin/activate
pip install --upgrade -r requirements.txt
```

atau menggunakan make:
```bash
make install-deps
```

### Run New Migrations

```bash
make db-migrate
```

### Rebuild Docker Containers

```bash
make rebuild
```

## Cleanup

### Stop Services

```bash
make down
```

### Remove All Data (CAUTION!)

```bash
make reset-all
```

This will:
- Stop all containers
- Remove all volumes (database data, MinIO data)
- Remove networks

### Remove Virtual Environment

```bash
deactivate  # if activated
rm -rf venv/
```

## Development Tips

### Check Service Status

```bash
make status
```

### View Logs

```bash
# All services
make logs

# Specific service
make logs-db
make logs-minio
```

### Database Operations

```bash
# Access PostgreSQL shell
make db-shell

# Check database status
make db-status

# Backup database
make db-backup

# Restore database
make db-restore FILE=backup.sql
```

### Quick Development Workflow

```bash
# Fresh start with clean logs
make fresh-start

# View logs
make logs-tail

# Check health
make health
```

## Next Steps

After successful setup:

1. **Create a Project**
   ```bash
   make project-create NAME="My First Project" SLUG="my-first"
   ```

2. **Generate API Key**
   - Use API endpoint: `POST /api/v1/projects/{id}/api-keys`
   - Or via web interface: http://localhost:8000/docs

3. **Upload Documents**
   ```bash
   curl -X POST http://localhost:8000/api/v1/projects/1/documents/upload \
     -H "X-API-Key: rag_..." \
     -F "file=@document.pdf"
   ```

4. **Test Chat**
   ```bash
   curl -X POST http://localhost:8000/api/v1/projects/1/chat \
     -H "X-API-Key: rag_..." \
     -H "Content-Type: application/json" \
     -d '{"message": "What is this document about?"}'
   ```

5. **Integrate with Platform**
   - See [examples/telegram-bot/](examples/telegram-bot/) for Telegram integration
   - See [examples/cli-client/](examples/cli-client/) for CLI client

## Resources

- **Full Documentation**: [PETUNJUK_PENGGUNAAN.md](PETUNJUK_PENGGUNAAN.md)
- **Architecture**: [ARSITEKTUR_RAG_TELEGRAM.md](ARSITEKTUR_RAG_TELEGRAM.md)
- **Multi-Agent System**: [AGENT_SYSTEM.md](AGENT_SYSTEM.md)
- **Platform Integration**: [PLATFORM_ADAPTERS.md](PLATFORM_ADAPTERS.md)
- **Migration Guide**: [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md)
- **API Reference**: http://localhost:8000/docs (after starting)

## Support

Jika mengalami masalah:

1. Check logs: `make logs`
2. Check health: `make health`
3. Check configuration: `cat .env`
4. Review documentation above
5. Create issue di repository

---

**Happy Coding! 🚀**
