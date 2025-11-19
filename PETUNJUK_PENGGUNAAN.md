# Petunjuk Penggunaan RAG Factory Template

## Daftar Isi
1. [Pengenalan](#pengenalan)
2. [Instalasi dan Setup](#instalasi-dan-setup)
3. [Konfigurasi Awal](#konfigurasi-awal)
4. [Membuat Project](#membuat-project)
5. [Mengelola API Keys](#mengelola-api-keys)
6. [Upload Dokumen](#upload-dokumen)
7. [Menggunakan Chat API](#menggunakan-chat-api)
8. [Integrasi Platform](#integrasi-platform)
9. [Contoh Penggunaan](#contoh-penggunaan)
10. [Troubleshooting](#troubleshooting)

---

## Pengenalan

RAG Factory Template adalah platform Retrieval-Augmented Generation (RAG) yang memungkinkan Anda untuk:
- Membuat chatbot berbasis dokumen dengan AI
- Mengintegrasikan dengan berbagai platform (Telegram, WhatsApp, Web)
- Mengelola multiple projects dengan API keys terpisah
- Menggunakan berbagai LLM provider (Google Gemini, OpenAI, Anthropic Claude)
- Sistem multi-agent untuk respons yang lebih baik

**Tech Stack:**
- Backend: FastAPI (Python)
- Database: PostgreSQL 16+ dengan pgvector
- Task Queue: Celery dengan database backend (tanpa Redis)
- Storage: MinIO (development) atau S3-compatible (production)
- LLM: Google Gemini (default), OpenAI, atau Anthropic
- Embeddings: sentence-transformers (local) atau OpenAI

---

## Instalasi dan Setup

### Prasyarat
- Docker 20.10+ dan Docker Compose 2.0+
- (Opsional) Python 3.11+ untuk development tanpa Docker

### Instalasi dengan Docker (Recommended)

1. **Clone repository**
```bash
git clone <repository-url>
cd rag-factory-template
```

2. **Setup environment variables**
```bash
# Copy template
cp .env.example .env

# Edit with your values
nano .env
```

**IMPORTANT**: `.env.example` adalah single source of truth untuk semua konfigurasi.
Lihat [ENV_VARIABLES.md](ENV_VARIABLES.md) untuk dokumentasi lengkap.

**Konfigurasi minimal yang harus diisi:**
```env
# LLM Provider (minimal satu harus diisi)
GOOGLE_API_KEY=your_gemini_api_key_here
```

**Untuk development dengan venv:**
```env
POSTGRES_SERVER=localhost
MINIO_ENDPOINT=localhost:9000
```

**Untuk Docker:**
```env
POSTGRES_SERVER=postgres
MINIO_ENDPOINT=minio:9000
```

4. **Jalankan aplikasi**
```bash
# Start semua services
make up

# Atau manual
cd infrastructure/docker
docker compose up -d
```

5. **Akses aplikasi**
- API: http://localhost:8000
- API Docs (Swagger): http://localhost:8000/docs
- API Docs (ReDoc): http://localhost:8000/redoc
- MinIO Console: http://localhost:9001 (minioadmin/minioadmin123)
- Health Check: http://localhost:8000/api/v1/health

---

## Konfigurasi Awal

### 1. Verifikasi Instalasi

Cek status aplikasi:
```bash
curl http://localhost:8000/api/v1/health
```

Response yang diharapkan:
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

### 2. Cek Service Status

```bash
# Lihat status semua container
make status

# Lihat logs
make logs
```

---

## Membuat Project

### Langkah 1: Buat Project Baru

**Request:**
```bash
curl -X POST "http://localhost:8000/api/v1/projects" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Customer Support Bot",
    "description": "Bot untuk customer support produk kami",
    "config": {
      "chunk_size": 750,
      "chunk_overlap": 75,
      "embedding_model": "sentence-transformers/all-MiniLM-L6-v2"
    }
  }'
```

**Response:**
```json
{
  "id": 1,
  "name": "Customer Support Bot",
  "slug": "customer-support-bot",
  "description": "Bot untuk customer support produk kami",
  "config": {
    "chunk_size": 750,
    "chunk_overlap": 75,
    "embedding_model": "sentence-transformers/all-MiniLM-L6-v2"
  },
  "is_active": true,
  "created_at": "2025-11-12T10:00:00Z",
  "updated_at": "2025-11-12T10:00:00Z"
}
```

**Atau gunakan Makefile:**
```bash
make project-create NAME="Customer Support Bot" SLUG="customer-support-bot"
```

### Langkah 2: Simpan Project ID

Simpan `id` project (contoh: `1`) untuk digunakan selanjutnya.

### Langkah 3: Lihat Daftar Project

```bash
# Via API
curl -X GET "http://localhost:8000/api/v1/projects"

# Via Makefile
make project-list
```

---

## Mengelola API Keys

### Membuat API Key

Setiap project memerlukan API key untuk autentikasi:

**Request:**
```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/api-keys" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Production Key"
  }'
```

**Response:**
```json
{
  "id": 1,
  "name": "Production Key",
  "key": "rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234",
  "key_prefix": "rag_abc123",
  "project_id": 1,
  "is_active": true,
  "created_at": "2025-11-12T10:05:00Z"
}
```

⚠️ **PENTING**: Simpan API key dengan aman! Key hanya ditampilkan sekali saat pembuatan.

**Atau gunakan Makefile:**
```bash
make apikey-generate PROJECT_ID=1 NAME="Production Key"
```

### Melihat Daftar API Keys

```bash
# Via API
curl -X GET "http://localhost:8000/api/v1/projects/1/api-keys"

# Via Makefile
make apikey-list PROJECT_ID=1
```

### Menonaktifkan API Key

```bash
# Via Makefile
make apikey-revoke KEY_ID=1

# Atau hapus permanen
make apikey-delete KEY_ID=1
```

---

## Upload Dokumen

### Upload File Dokumen

RAG Factory mendukung berbagai format: PDF, DOCX, TXT, MD

**Request:**
```bash
curl -X POST "http://localhost:8000/api/v1/documents/upload?project_id=1" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -F "file=@/path/to/document.pdf"
```

**Response:**
```json
{
  "id": 1,
  "filename": "1_1731408600_document.pdf",
  "original_filename": "document.pdf",
  "file_size": 1024000,
  "mime_type": "application/pdf",
  "status": "pending",
  "project_id": 1,
  "uploaded_at": "2025-11-12T10:10:00Z"
}
```

**Catatan:** 
- Dokumen akan otomatis diproses setelah upload
- Processing meliputi: ekstraksi teks, chunking, embedding, dan indexing
- Status akan berubah dari `pending` → `processing` → `completed`

### Cek Status Processing

```bash
curl -X GET "http://localhost:8000/api/v1/documents/1/status" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"
```

**Response:**
```json
{
  "document_id": 1,
  "document_status": "completed",
  "jobs": [
    {
      "id": 1,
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

### Daftar Dokumen

```bash
# Semua dokumen dalam project
curl -X GET "http://localhost:8000/api/v1/documents?project_id=1" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"

# Filter by status
curl -X GET "http://localhost:8000/api/v1/documents?project_id=1&status=completed" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"
```

### Lihat Chunks Dokumen

```bash
curl -X GET "http://localhost:8000/api/v1/documents/1/chunks" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"
```

---

## Menggunakan Chat API

### Chat Sederhana

**Request:**
```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -d '{
    "message": "Apa itu RAG?"
  }'
```

**Response:**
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
    "model": "gemini-pro",
    "provider": "gemini",
    "num_sources": 1,
    "retrieval_time_ms": 125.5,
    "generation_time_ms": 850.2
  },
  "timestamp": "2025-11-12T10:30:00Z"
}
```

### Chat dengan Context (Lanjutan Percakapan)

```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -d '{
    "message": "Bisakah dijelaskan lebih detail?",
    "conversation_id": "123e4567-e89b-12d3-a456-426614174000"
  }'
```

### Streaming Response

```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -d '{
    "message": "Jelaskan tentang AI",
    "stream": true
  }'
```

**Response (Server-Sent Events):**
```
data: {"type":"token","content":"","conversation_id":"123e4567-e89b-12d3-a456-426614174000"}

data: {"type":"token","content":"AI atau"}

data: {"type":"token","content":" Artificial Intelligence"}

data: {"type":"metadata","sources":[...],"metadata":{...}}

data: {"type":"done"}
```

### Parameter Tambahan

```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234" \
  -d '{
    "message": "Jelaskan fitur utama",
    "top_k": 5,
    "similarity_threshold": 0.7,
    "temperature": 0.7,
    "max_tokens": 1000
  }'
```

### Cek Health Chat Service

```bash
curl -X GET "http://localhost:8000/api/v1/projects/1/chat/health" \
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"
```

---

## Integrasi Platform

### Telegram Bot

1. **Buat bot di Telegram** melalui @BotFather
2. **Dapatkan bot token**
3. **Konfigurasi Telegram di project**:

```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/platforms/telegram" \
  -H "Content-Type: application/json" \
  -d '{
    "bot_token": "1234567890:ABCdefGHIjklMNOpqrsTUVwxyz",
    "webhook_secret": "your-secret-token-optional"
  }'
```

**Response:**
```json
{
  "bot_token_preview": "1234567890...",
  "webhook_secret_configured": true,
  "webhook_url": "https://your-domain.com/api/v1/webhooks/telegram/1"
}
```

4. **Set webhook di Telegram**:

```bash
curl -X POST "https://api.telegram.org/bot<YOUR_BOT_TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://your-domain.com/api/v1/webhooks/telegram/1",
    "secret_token": "your-secret-token-optional"
  }'
```

5. **Gunakan bot** - Kirim pesan ke bot Telegram Anda!

### WhatsApp (via Meta Business API)

**Catatan:** WhatsApp adapter masih dalam pengembangan.

1. **Dapatkan credentials dari Meta Business**
2. **Konfigurasi WhatsApp di project**:

```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/platforms/whatsapp" \
  -H "Content-Type: application/json" \
  -d '{
    "phone_number_id": "your-phone-number-id",
    "access_token": "your-whatsapp-access-token",
    "verify_token": "your-verify-token"
  }'
```

### Lihat Semua Platform Configuration

```bash
curl -X GET "http://localhost:8000/api/v1/projects/1/platforms"
```

### Cek Health Platform

```bash
# Telegram
curl -X GET "http://localhost:8000/api/v1/projects/1/platforms/telegram/health"

# WhatsApp
curl -X GET "http://localhost:8000/api/v1/projects/1/platforms/whatsapp/health"
```

---

## Contoh Penggunaan

### 1. CLI Client (Python)

Lihat `examples/cli-client/README.md` untuk detail lengkap.

```bash
cd examples/cli-client
pip install -r requirements.txt
python rag_cli.py --api-key rag_live_xxx --project-id uuid-xxx
```

### 2. Web Chat Interface

Lihat `examples/web-chat/README.md` untuk detail lengkap.

```bash
cd examples/web-chat
# Edit index.html dengan API key dan project ID Anda
# Buka index.html di browser
```

### 3. Telegram Bot

Lihat `examples/telegram-bot/README.md` untuk detail lengkap.

```bash
cd examples/telegram-bot
pip install -r requirements.txt
python bot.py
```

---

## Troubleshooting

### Problem: API Key tidak valid

**Error:**
```json
{
  "error": "AUTH_ERROR",
  "message": "API key required"
}
```

**Solusi:**
- Pastikan API key benar dan aktif
- Cek format header: `X-API-Key: rag_abc123...` atau `Authorization: Bearer rag_abc123...`
- Verifikasi API key belum dihapus atau di-revoke
- Cek API key dengan: `make apikey-list PROJECT_ID=1`

### Problem: Document processing gagal

**Error:**
```json
{
  "document_status": "failed",
  "has_errors": true
}
```

**Solusi:**
- Pastikan format file didukung (PDF, DOCX, TXT, MD)
- Cek ukuran file tidak melebihi limit (default: 50MB)
- Pastikan file tidak corrupt
- Lihat logs Celery worker: `make logs-celery`
- Cek status processing: `curl http://localhost:8000/api/v1/documents/1/status`

### Problem: Chat response lambat

**Solusi:**
- Gunakan streaming mode dengan `"stream": true`
- Kurangi `top_k` (jumlah chunks yang diambil)
- Optimalkan jumlah dokumen yang di-index
- Pertimbangkan upgrade LLM model atau infrastructure
- Cek health: `curl http://localhost:8000/api/v1/projects/1/chat/health`

### Problem: Database connection error

**Solusi:**
```bash
# Restart services
make restart

# Cek logs
make logs-db

# Verify database
make db-shell

# Cek health
curl http://localhost:8000/api/v1/health
```

### Problem: MinIO/Storage error

**Solusi:**
```bash
# Restart MinIO
make minio-restart

# Cek logs
make logs-minio

# Akses MinIO console
# http://localhost:9001 (minioadmin/minioadmin123)
```

### Problem: Celery worker tidak berjalan

**Solusi:**
```bash
# Cek status worker
make celery-stats

# Restart worker
make celery-restart

# Lihat logs
make logs-celery

# Lihat active tasks
make celery-active
```

### Problem: Rate limit exceeded

**Error:**
```json
{
  "detail": "Rate limit exceeded"
}
```

**Solusi:**
- Tunggu beberapa saat sebelum request berikutnya
- Adjust rate limit di `backend/.env`:
  ```env
  RATE_LIMIT_PER_MINUTE=60
  RATE_LIMIT_UPLOAD_PER_HOUR=10
  ```
- Atau disable rate limiting (development only):
  ```env
  RATE_LIMIT_ENABLED=false
  ```

### Problem: LLM API error

**Error:**
```json
{
  "error": "EXTERNAL_SERVICE_ERROR",
  "message": "Failed to generate response: LLM service unavailable"
}
```

**Solusi:**
- Pastikan API key LLM sudah diset di `backend/.env`:
  ```env
  GOOGLE_API_KEY=your_key  # untuk Gemini
  OPENAI_API_KEY=your_key  # untuk OpenAI
  ANTHROPIC_API_KEY=your_key  # untuk Claude
  ```
- Cek provider yang digunakan: `LLM_PROVIDER=gemini`
- Verifikasi API key valid dan memiliki quota
- Cek health: `curl http://localhost:8000/api/v1/health`

---

## Tips dan Best Practices

### 1. Keamanan API Key
- Jangan commit API key ke version control
- Gunakan environment variables
- Rotate API key secara berkala dengan `make apikey-revoke` dan buat baru
- Gunakan API key berbeda untuk development dan production
- Prefix API key selalu `rag_` (48 karakter total)

### 2. Optimasi Dokumen
- Upload dokumen satu per satu atau gunakan batch upload
- Tunggu processing selesai sebelum query (cek status dengan `/documents/{id}/status`)
- Hapus dokumen yang tidak relevan untuk meningkatkan akurasi
- Update dokumen yang sudah outdated
- Gunakan format PDF atau DOCX untuk hasil terbaik

### 3. Konfigurasi Project
- Sesuaikan `chunk_size` dan `chunk_overlap` di project config:
  - Chunk size kecil (500-750): untuk dokumen teknis
  - Chunk size besar (1000-1500): untuk dokumen naratif
- Pilih embedding model sesuai kebutuhan:
  - `sentence-transformers/all-MiniLM-L6-v2`: cepat, 384 dimensi (default)
  - `sentence-transformers/all-mpnet-base-v2`: akurat, 768 dimensi
  - OpenAI embeddings: paling akurat, berbayar

### 4. Konfigurasi LLM
- Pilih provider sesuai kebutuhan:
  - **Gemini**: gratis (dengan quota), cepat, bagus untuk bahasa Indonesia
  - **OpenAI**: berbayar, sangat akurat, model terbaru
  - **Anthropic Claude**: berbayar, context window besar
- Sesuaikan temperature:
  - 0.0-0.3: faktual, konsisten
  - 0.7-1.0: kreatif, variatif
- Set `max_tokens` sesuai kebutuhan response

### 5. Multi-Agent System
- Enable untuk UX lebih baik: `ENABLE_MULTI_AGENT=true`
- Frontliner agent menangani pertanyaan sederhana
- Expert agent menangani pertanyaan kompleks dengan RAG
- Sesuaikan threshold di `.env`:
  ```env
  AMBIGUITY_THRESHOLD=0.7
  CLARIFICATION_MAX_ATTEMPTS=2
  ```

### 6. Monitoring dan Maintenance
- Cek health endpoint secara berkala: `curl http://localhost:8000/api/v1/health`
- Monitor logs: `make logs`
- Lihat statistik project: `make project-stats PROJECT_ID=1`
- Backup database: `make db-backup FILE=backup.sql`
- Clear logs berkala: `make clear-logs`

### 7. Performance
- Gunakan streaming mode untuk response real-time
- Adjust `top_k` (default 5) sesuai kebutuhan
- Set `similarity_threshold` (default 0.7) untuk filter hasil
- Monitor Celery worker: `make celery-stats`
- Scale worker jika perlu (edit `docker-compose.yml`)

---

## Perintah Makefile Berguna

```bash
# Service Management
make up              # Start semua services
make down            # Stop semua services
make restart         # Restart semua services
make logs            # Lihat logs semua services
make status          # Status semua services

# Project Management
make project-create NAME="My Project" SLUG="my-project"
make project-list
make project-stats PROJECT_ID=1

# API Key Management
make apikey-generate PROJECT_ID=1 NAME="My Key"
make apikey-list PROJECT_ID=1
make apikey-revoke KEY_ID=1

# Database
make db-shell        # Akses PostgreSQL shell
make db-backup FILE=backup.sql
make db-status       # Lihat statistik database

# Celery
make celery-stats    # Statistik worker
make celery-active   # Task yang sedang berjalan
make celery-purge    # Hapus semua pending tasks

# Logs
make logs-backend    # Logs backend
make logs-celery     # Logs celery worker
make logs-db         # Logs PostgreSQL
make clear-logs      # Clear semua logs

# Health & Monitoring
make health          # Cek health semua services
```

---

## Dukungan dan Dokumentasi Tambahan

### Dokumentasi Teknis
- [Backend README](backend/README.md) - Dokumentasi lengkap backend
- [Chat API Quick Reference](backend/CHAT_API_QUICK_REFERENCE.md) - Referensi Chat API
- [Database Schema](backend/DATABASE_SCHEMA.md) - Skema database
- [Deployment Guide](infrastructure/docker/DEPLOYMENT_GUIDE.md) - Panduan deployment

### Kustomisasi
- [Customization Guide](backend/CUSTOMIZATION_GUIDE.md) - Panduan kustomisasi
- [Platform Adapters](backend/PLATFORM_ADAPTERS.md) - Integrasi platform
- [Agent System](backend/AGENT_SYSTEM.md) - Sistem multi-agent

### Contoh Implementasi
- [CLI Client](examples/cli-client/README.md) - Client command-line
- [Web Chat](examples/web-chat/README.md) - Interface web chat
- [Telegram Bot](examples/telegram-bot/README.md) - Bot Telegram

### API Documentation
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- OpenAPI JSON: http://localhost:8000/openapi.json

---

## Kontak dan Support

Untuk pertanyaan, bug reports, atau feature requests:
- Buka issue di GitHub repository
- Lihat dokumentasi lengkap di folder `backend/` dan `infrastructure/`
- Cek examples di folder `examples/`
- Baca Makefile untuk perintah-perintah berguna

---

**Selamat menggunakan RAG Factory Template! 🚀**

**Stack yang Digunakan:**
- FastAPI + Python 3.11
- PostgreSQL 16 + pgvector
- Celery (database-backed, tanpa Redis)
- MinIO / S3-compatible storage
- Google Gemini / OpenAI / Anthropic
- sentence-transformers / OpenAI embeddings
- Docker + Docker Compose
