# Panduan Lengkap: Setup RAG Factory Project & Telegram Integration

## Panduan Langkah demi Langkah dari Nol hingga Chat Bot Telegram yang Berfungsi

### 📋 Daftar Isi

1. [Prasyarat](#prasyarat)
2. [Step 1: Environment Setup & Service Startup](#step-1-environment-setup--service-startup)
3. [Step 2: Project Creation](#step-2-project-creation)
4. [Step 3: API Key Generation](#step-3-api-key-generation)
5. [Step 4: Document Upload & Processing](#step-4-document-upload--processing)
6. [Step 5: Telegram Bot Configuration](#step-5-telegram-bot-configuration)
7. [Step 6: Test Chat Functionality](#step-6-test-chat-functionality)
8. [Step 7: Production Setup & Monitoring](#step-7-production-setup--monitoring)
9. [Troubleshooting](#troubleshooting)

---

## Prasyarat

### Software yang Dibutuhkan
- **Docker 20.10+** dan **Docker Compose 2.0+**
- **Python 3.11+** (untuk development tanpa Docker)
- **Git** untuk clone repository
- **curl** untuk testing API
- **jq** (optional) untuk JSON parsing di command line

### API Keys yang Diperlukan
- **Google Gemini API Key** (dapatkan dari [Google AI Studio](https://makersuite.google.com/app/apikey))
- **Telegram Bot Token** (dapatkan dari @BotFather di Telegram)

---

## Step 1: Environment Setup & Service Startup

### 1.1 Clone Repository dan Setup Environment

```bash
# Clone repository
git clone <repository-url>
cd rag-api-factory

# Copy environment template
cp .env.example .env

# Edit environment variables
nano .env
```

### 1.2 Konfigurasi Environment Variables (Minimal)

Edit file `.env` dan konfigurasi variabel berikut:

```bash
# Database Configuration (untuk Docker)
POSTGRES_SERVER=postgres
POSTGRES_PORT=5432
POSTGRES_USER=ragfactory
POSTGRES_PASSWORD=ragfactory
POSTGRES_DB=rag_factory_db

# Storage Configuration (Development dengan MinIO)
STORAGE_BACKEND=minio
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin123
MINIO_BUCKET=documents

# LLM Configuration (WAJIB - Google Gemini)
LLM_PROVIDER=gemini
LLM_MODEL=gemini-2.5-flash
GOOGLE_API_KEY=PASTE_GEMINI_API_KEY_ANDA_DISINI

# API Configuration
API_BASE_URL=http://localhost:8000  # Ganti dengan domain Anda untuk production

# Telegram Configuration (jika akan menggunakan Telegram)
TELEGRAM_BOT_TOKEN=PASTE_TELEGRAM_BOT_TOKEN_ANDA_DISINI
```

**⚠️ PENTING:**
- `GOOGLE_API_KEY` wajib diisi untuk LLM functionality
- `POSTGRES_SERVER` harus `postgres` untuk Docker setup
- `MINIO_ENDPOINT` harus `minio:9000` untuk Docker setup

### 1.3 Start Semua Services

```bash
# Gunakan Makefile untuk setup otomatis
make setup

# Atau start manual
cd infrastructure/docker
docker compose up -d
```

### 1.4 Run Database Migrations

```bash
# Pastikan venv sudah ada dan dependencies terinstall
make db-migrate

# Atau manual dengan venv
source venv/bin/activate
alembic upgrade head
```

### 1.5 Start Backend API dan Celery Worker

```bash
# Terminal 1: Start Backend API
make backend-start

# Terminal 2: Start Celery Worker (untuk background processing)
make celery-start
```

### 1.6 Verifikasi Semua Services Berjalan

```bash
# Check service status
make status

# Check service health
make health

# Test API health endpoint
curl http://localhost:8000/api/v1/health
```

Expected health response:
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "services": {
    "database": {
      "status": "connected",
      "pool_size": 10
    },
    "storage": {
      "status": "connected",
      "backend": "minio"
    },
    "celery": {
      "status": "running"
    },
    "llm": {
      "status": "available",
      "provider": "gemini"
    }
  }
}
```

**✅ Service URLs:**
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs
- MinIO Console: http://localhost:9001 (minioadmin/minioadmin123)

---

## Step 2: Project Creation

### 2.1 Create Project Baru

```bash
curl -X POST "http://localhost:8000/api/v1/projects" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Customer Support Bot",
    "slug": "support-bot",
    "description": "RAG-powered customer support assistant",
    "config": {
      "chunk_size": 750,
      "chunk_overlap": 75,
      "chunking_strategy": "semantic",
      "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
      "max_documents": 1000,
      "allowed_file_types": ["pdf", "txt", "docx", "md"],
      "rag_top_k": 5,
      "rag_min_similarity": 0.7
    }
  }'
```

Expected response:
```json
{
  "id": 1,
  "name": "Customer Support Bot",
  "slug": "support-bot",
  "description": "RAG-powered customer support assistant",
  "config": {
    "chunk_size": 750,
    "chunk_overlap": 75,
    "chunking_strategy": "semantic",
    "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
    "max_documents": 1000,
    "allowed_file_types": ["pdf", "txt", "docx", "md"],
    "rag_top_k": 5,
    "rag_min_similarity": 0.7
  },
  "is_active": true,
  "created_at": "2025-01-14T10:00:00Z",
  "updated_at": "2025-01-14T10:00:00Z"
}
```

### 2.2 Simpan Project ID

Simpan `id` dari response (contoh: `1`) untuk digunakan pada step selanjutnya.

### 2.3 Verify Project Creation

```bash
# List semua projects
curl -X GET "http://localhost:8000/api/v1/projects"

# Atau gunakan Makefile
make project-list
```

---

## Step 3: API Key Generation

### 3.1 Generate API Key untuk Project

```bash
# Ganti {PROJECT_ID} dengan ID project dari Step 2
curl -X POST "http://localhost:8000/api/v1/projects/1/api-keys" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Production API Key",
    "description": "API key untuk production environment"
  }'
```

Expected response:
```json
{
  "id": 1,
  "project_id": 1,
  "name": "Production API Key",
  "description": "API key untuk production environment",
  "key_prefix": "rag_abc123def",
  "full_key": "rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234",
  "is_active": true,
  "expires_at": null,
  "metadata": {},
  "created_at": "2025-01-14T10:05:00Z"
}
```

### 3.2 Simpan API Key dengan Aman

**⚠️ PENTING:** Full API key hanya ditampilkan sekali. Simpan dengan aman!

```bash
# Set environment variable untuk kemudahan
export API_KEY="rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"
export PROJECT_ID=1
```

### 3.3 Verify API Key

```bash
# List API keys untuk project
curl -X GET "http://localhost:8000/api/v1/projects/1/api-keys"

# Atau gunakan Makefile
make apikey-list PROJECT_ID=1
```

---

## Step 4: Document Upload & Processing

### 4.1 Upload Dokumen

```bash
# Upload file PDF/TXT/DOCX/MD
curl -X POST "http://localhost:8000/api/v1/documents/upload?project_id=1" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -F "file=@/path/to/your/document.pdf"
```

Expected response:
```json
{
  "id": 1,
  "filename": "1_1731412000_document.pdf",
  "original_filename": "document.pdf",
  "file_size": 1024000,
  "mime_type": "application/pdf",
  "status": "pending",
  "project_id": 1,
  "uploaded_at": "2025-01-14T10:10:00Z"
}
```

### 4.2 Monitor Processing Status

```bash
# Check document processing status
curl -X GET "http://localhost:8000/api/v1/documents/1/status" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"
```

Expected response setelah completed:
```json
{
  "document_id": 1,
  "document_status": "completed",
  "jobs": [
    {
      "job_id": "celery-task-uuid-123",
      "job_type": "complete_pipeline",
      "status": "completed",
      "progress_percent": 100.0
    }
  ],
  "overall_progress": 100.0,
  "is_processing": false,
  "is_completed": true,
  "has_errors": false
}
```

### 4.3 Verify Document Processing

```bash
# List semua documents di project
curl -X GET "http://localhost:8000/api/v1/documents?project_id=1" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"

# Lihat chunks yang telah dibuat
curl -X GET "http://localhost:8000/api/v1/documents/1/chunks" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"
```

### 4.4 Upload Multiple Documents (Optional)

```bash
# Upload multiple documents
for file in docs/*.pdf; do
  curl -X POST "http://localhost:8000/api/v1/documents/upload?project_id=1" \
    -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
    -F "file=@$file"
  echo "Uploaded $file"
done
```

---

## Step 5: Telegram Bot Configuration

### 5.1 Create Telegram Bot

1. **Buka Telegram** dan cari **@BotFather**
2. **Kirim command** `/newbot`
3. **Follow prompts** untuk:
   - Bot name (contoh: "Customer Support Bot")
   - Bot username (contoh: "MySupportBot")
4. **Simpan Bot Token** yang diberikan (format: `1234567890:ABCdefGHIjklMNOpqrsTUVwxyz`)

### 5.2 Configure Telegram Integration di Project

```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/platforms/telegram" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -d '{
    "bot_token": "1234567890:ABC-DEF1234ghIkl-zyx57W2v1u123ew11",
    "webhook_secret": "your-secret-webhook-token-12345"
  }'
```

Expected response:
```json
{
  "bot_token_preview": "1234567890:ABC...",
  "webhook_secret_configured": true,
  "webhook_url": "http://localhost:8000/api/v1/webhooks/telegram/1"
}
```

### 5.3 Set Webhook di Telegram

**Untuk Development dengan ngrok:**

```bash
# Install ngrok jika belum ada
# https://ngrok.com/download

# Start ngrok untuk expose local server
ngrok http 8000

# Copy HTTPS URL dari ngrok (contoh: https://abc123.ngrok.io)

# Set webhook dengan ngrok URL
curl -X POST "https://api.telegram.org/bot<YOUR_BOT_TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://abc123.ngrok.io/api/v1/webhooks/telegram/1",
    "secret_token": "your-secret-webhook-token-12345"
  }'
```

**Untuk Production dengan Domain:**

```bash
# Update .env dengan production URL
API_BASE_URL=https://yourdomain.com

# Configure Telegram dengan production URL
curl -X POST "http://localhost:8000/api/v1/projects/1/platforms/telegram" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -d '{
    "bot_token": "1234567890:ABC-DEF1234ghIkl-zyx57W2v1u123ew11",
    "webhook_secret": "your-secret-webhook-token-12345"
  }'

# Set webhook dengan production URL
curl -X POST "https://api.telegram.org/bot<YOUR_BOT_TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://yourdomain.com/api/v1/webhooks/telegram/1",
    "secret_token": "your-secret-webhook-token-12345"
  }'
```

### 5.4 Verify Webhook Configuration

```bash
# Check webhook status
curl -X GET "https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getWebhookInfo"
```

Expected response:
```json
{
  "ok": true,
  "result": {
    "url": "https://yourdomain.com/api/v1/webhooks/telegram/1",
    "has_custom_certificate": false,
    "pending_update_count": 0,
    "last_error_date": null,
    "last_error_message": null
  }
}
```

### 5.5 Test Telegram Bot Health

```bash
# Check Telegram integration health
curl -X GET "http://localhost:8000/api/v1/projects/1/platforms/telegram/health" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"
```

---

## Step 6: Test Chat Functionality

### 6.1 Test Chat via API

```bash
# Test chat sederhana
curl -X POST "http://localhost:8000/api/v1/projects/1/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -d '{
    "message": "Apa itu RAG?"
  }'
```

Expected response:
```json
{
  "response": "RAG (Retrieval-Augmented Generation) adalah teknik yang menggabungkan retrieval (pencarian) dokumen dengan generasi teks menggunakan AI. Sistem ini mengambil informasi relevan dari dokumen Anda, lalu menggunakan LLM untuk menghasilkan jawaban yang akurat berdasarkan konteks tersebut.",
  "conversation_id": "123e4567-e89b-12d3-a456-426614174000",
  "sources": [
    {
      "chunk_id": 123,
      "document_id": 45,
      "document_name": "rag-guide.pdf",
      "chunk_index": 5,
      "similarity_score": 0.89,
      "page_number": 12
    }
  ],
  "metadata": {
    "model": "gemini-2.5-flash",
    "provider": "gemini",
    "num_sources": 1,
    "retrieval_time_ms": 125.5,
    "generation_time_ms": 850.2,
    "usage": {
      "prompt_tokens": 450,
      "completion_tokens": 120,
      "total_tokens": 570
    }
  },
  "timestamp": "2025-01-14T10:30:00Z"
}
```

### 6.2 Test Chat dengan Context

```bash
# Test lanjutan percakapan dengan conversation_id
curl -X POST "http://localhost:8000/api/v1/projects/1/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -d '{
    "message": "Bisakah dijelaskan lebih detail?",
    "conversation_id": "123e4567-e89b-12d3-a456-426614174000"
  }'
```

### 6.3 Test Streaming Response

```bash
# Test streaming response
curl -X POST "http://localhost:8000/api/v1/projects/1/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -d '{
    "message": "Jelaskan tentang AI",
    "stream": true
  }'
```

### 6.4 Test Chat via Telegram Bot

1. **Buka Telegram** dan cari bot Anda
2. **Kirim pesan** seperti:
   - `/start` - untuk memulai
   - "Halo, siapa kamu?" - untuk testing
   - "Apa itu RAG?" - untuk testing dengan dokumen
   - Pertanyaan spesifik tentang dokumen yang diupload

### 6.5 Available Commands di Telegram Bot

- `/start` - Memulai percakapan
- `/help` - Menampilkan bantuan
- `/clear` - Menghapus history percakapan
- `/status` - Menampilkan status bot
- `/sources` - Menampilkan sumber dokumen yang tersedia

### 6.6 Verify Chat Functionality

```bash
# Check conversation history
curl -X GET "http://localhost:8000/api/v1/projects/1/conversations" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"

# Check conversation statistics
curl -X GET "http://localhost:8000/api/v1/projects/1/conversations/stats" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"

# Atau gunakan Makefile
make conversation-list PROJECT_ID=1
make conversation-stats PROJECT_ID=1
```

---

## Step 7: Production Setup & Monitoring

### 7.1 Production Environment Configuration

Update `.env` untuk production:

```bash
# Production settings
DEBUG=false
LOG_LEVEL=WARNING

# Production API URL
API_BASE_URL=https://yourdomain.com

# Production Storage (S3)
STORAGE_BACKEND=s3
S3_ENDPOINT=s3.amazonaws.com
S3_ACCESS_KEY=your_aws_access_key
S3_SECRET_KEY=your_aws_secret_key
S3_BUCKET=rag-documents
S3_REGION=us-east-1
S3_SECURE=true

# Production Security
DISABLE_AUTH=false
ENABLE_SECURITY_HEADERS=true

# Production Rate Limiting
RATE_LIMIT_ENABLED=true
RATE_LIMIT_PER_MINUTE=60
RATE_LIMIT_UPLOAD_PER_HOUR=10
```

### 7.2 Production Deployment dengan Docker

```bash
# Production docker-compose
cd infrastructure/docker
docker compose -f docker-compose.prod.yml up -d
```

### 7.3 SSL Certificate Setup

```bash
# Install SSL certificate untuk production
# Menggunakan Let's Encrypt dengan Certbot
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d yourdomain.com
```

### 7.4 Monitoring dan Health Checks

```bash
# Setup monitoring
curl -X GET "http://localhost:8000/api/v1/health" | jq

# Monitor logs
make logs

# Check system resources
make top

# Database status
make db-status

# Project statistics
make project-stats PROJECT_ID=1
```

### 7.5 Backup dan Maintenance

```bash
# Backup database
make db-backup FILE=backup_$(date +%Y%m%d).sql

# Database maintenance
make db-migrate-status
make db-migrate-history

# Clear logs
make clear-logs

# System health check
make health
```

---

## Troubleshooting

### Problem: Services tidak berjalan

**Symptoms:**
- API tidak accessible
- Database connection errors

**Solutions:**
```bash
# Check container status
docker ps

# Check logs
make logs

# Restart services
make restart

# Manual service check
docker compose ps
docker compose logs postgres
docker compose logs minio
```

### Problem: Document processing gagal

**Symptoms:**
- Document status stuck di "pending" atau "processing"
- Error messages di logs

**Solutions:**
```bash
# Check Celery worker status
make celery-stats

# Restart Celery worker
make celery-restart

# Check processing logs
make logs-celery

# Manual debug
curl -X GET "http://localhost:8000/api/v1/documents/1/status" \
  -H "X-API-Key: $API_KEY"
```

### Problem: Telegram bot tidak merespons

**Symptoms:**
- Bot online tapi tidak merespons pesan
- Webhook errors

**Solutions:**
```bash
# Check webhook configuration
curl -X GET "https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getWebhookInfo"

# Check Telegram integration health
curl -X GET "http://localhost:8000/api/v1/projects/1/platforms/telegram/health" \
  -H "X-API-Key: $API_KEY"

# Check backend logs
make logs-backend

# Verify ngrok tunnel (jika menggunakan ngrok)
ngrok http 8000
```

### Problem: API Key tidak valid

**Symptoms:**
- 401 Unauthorized errors
- AUTH_ERROR messages

**Solutions:**
```bash
# Verify API key exists
make apikey-list PROJECT_ID=1

# Generate new API key
curl -X POST "http://localhost:8000/api/v1/projects/1/api-keys" \
  -H "Content-Type: application/json" \
  -d '{"name":"New API Key"}'

# Check if key is active
curl -X GET "http://localhost:8000/api/v1/projects/1/api-keys/1" \
  -H "X-API-Key: $API_KEY"
```

### Problem: Chat responses lambat atau tidak ada

**Symptoms:**
- Timeout saat chat
- Empty responses

**Solutions:**
```bash
# Check LLM API key validity
echo $GOOGLE_API_KEY

# Test LLM service
curl -X POST "http://localhost:8000/api/v1/projects/1/chat/health" \
  -H "X-API-Key: $API_KEY"

# Check document search
curl -X POST "http://localhost:8000/api/v1/documents/search" \
  -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "test query",
    "project_id": 1,
    "top_k": 5
  }'

# Optimize parameters
curl -X POST "http://localhost:8000/api/v1/projects/1/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $API_KEY" \
  -d '{
    "message": "Test",
    "top_k": 3,
    "max_tokens": 500
  }'
```

### Problem: Database issues

**Symptoms:**
- Connection refused errors
- Migration failures

**Solutions:**
```bash
# Check database container
docker exec -it rag-factory-db psql -U ragfactory -d rag_factory_db

# Reset database (WARNING: deletes all data)
make db-reset

# Recreate database
docker compose down postgres
docker volume rm rag-factory-postgres-data
docker compose up -d postgres
make db-migrate
```

### Problem: Storage/MinIO issues

**Symptoms:**
- File upload failures
- Storage connection errors

**Solutions:**
```bash
# Check MinIO health
curl http://localhost:9000/minio/health/live

# Access MinIO console
# http://localhost:9001 (minioadmin/minioadmin123)

# Check MinIO logs
make logs-minio

# Recreate MinIO
make minio-restart
```

---

## Quick Reference Commands

### Environment Setup
```bash
make setup                    # Complete automated setup
make up                      # Start all services
make down                    # Stop all services
make status                  # Check service status
make health                  # Health check
```

### Project Management
```bash
make project-create NAME="My Project" SLUG="my-project"
make project-list
make project-stats PROJECT_ID=1
```

### API Key Management
```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/api-keys" \
  -H "Content-Type: application/json" \
  -d '{"name":"My Key"}'
make apikey-list PROJECT_ID=1
```

### Document Management
```bash
curl -X POST "http://localhost:8000/api/v1/documents/upload?project_id=1" \
  -H "X-API-Key: $API_KEY" \
  -F "file=@document.pdf"
curl -X GET "http://localhost:8000/api/v1/documents/1/status" \
  -H "X-API-Key: $API_KEY"
```

### Chat Testing
```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $API_KEY" \
  -d '{"message":"Test message"}'
```

### Monitoring
```bash
make logs                    # View all logs
make logs-backend           # Backend logs only
make logs-celery            # Celery logs only
make top                    # Resource usage
make db-status              # Database statistics
```

---

## Success Verification

### 🎯 Final Checklist

Setelah mengikuti semua steps, pastikan:

- [ ] ✅ Semua Docker services berjalan (`make status`)
- [ ] ✅ Database migrations completed (`make db-migrate-status`)
- [ ] ✅ API health check passes (`curl /api/v1/health`)
- [ ] ✅ Project created dengan ID yang tersimpan
- [ ] ✅ API key generated dan disimpan dengan aman
- [ ] ✅ Documents uploaded dan processed successfully
- [ ] ✅ Chat via API berfungsi dengan responses
- [ ] ✅ Telegram bot dibuat dan configured
- [ ] ✅ Webhook ter-set dengan benar
- [ ] ✅ Chat via Telegram berfungsi
- [ ] ✅ Conversation history tersimpan

### 🚀 Selamat!

RAG Factory Anda sudah siap digunakan! Bot Telegram sekarang dapat:
- Menjawab pertanyaan berdasarkan dokumen yang diupload
- Menampilkan sumber informasi untuk setiap jawaban
- Menjaga context percakapan
- Menangani multiple users secara simultan

### 📚 Next Steps

1. **Upload lebih banyak dokumen** untuk meningkatkan knowledge base
2. **Fine-tune project configuration** untuk optimasi hasil
3. **Set up production deployment** dengan SSL dan monitoring
4. **Integrate dengan platform lain** (WhatsApp, web interface)
5. **Implement custom features** berdasarkan kebutuhan spesifik

**📞 Support:**
- Lihat dokumentasi lengkap di folder `backend/`
- Cek examples di folder `examples/`
- Buka issue di GitHub repository untuk pertanyaan

---

**Happy Building! 🎉**