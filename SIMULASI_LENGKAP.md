# 🎯 Simulasi Lengkap RAG Factory - Dari Setup sampai Testing

## Persiapan Awal

### 1. API Keys yang Dibutuhkan

#### A. Google Gemini API Key (GRATIS)
1. Buka https://makersuite.google.com/app/apikey
2. Login dengan Google account
3. Klik "Create API Key"
4. Copy API key yang dihasilkan

#### B. Telegram Bot Token (GRATIS)
1. Buka Telegram, cari @BotFather
2. Kirim pesan `/newbot`
3. Ikuti instruksi (nama bot dan username)
4. Copy token yang diberikan (format: `1234567890:ABCdefGHI...`)

### 2. Dokumen untuk Testing
Siapkan 1-2 file dokumen (PDF, DOCX, atau TXT) yang berisi informasi yang ingin Anda jadikan knowledge base.

---

## 📝 Langkah 1: Setup Environment

### 1.1 Copy dan Edit File .env

```bash
# Copy template
cp .env.example .env

# Edit file .env dengan text editor favorit Anda
# Atau gunakan notepad di Windows:
notepad .env
```

### 1.2 Konfigurasi Minimal di .env

Edit bagian berikut di file `.env`:

```env
# ============================================================================
# LLM Configuration - WAJIB DIISI!
# ============================================================================
LLM_PROVIDER=gemini
GOOGLE_API_KEY=PASTE_GEMINI_API_KEY_ANDA_DISINI

# ============================================================================
# Database Configuration
# ============================================================================
POSTGRES_SERVER=postgres
POSTGRES_PORT=5432
POSTGRES_USER=raguser
POSTGRES_PASSWORD=changeme123
POSTGRES_DB=rag_factory

# ============================================================================
# Storage Configuration (MinIO untuk development)
# ============================================================================
STORAGE_BACKEND=minio
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin123
MINIO_BUCKET=documents
MINIO_SECURE=false

# ============================================================================
# Multi-Agent Configuration
# ============================================================================
ENABLE_MULTI_AGENT=true

# ============================================================================
# Telegram Bot - ISI NANTI SETELAH DAPAT TOKEN
# ============================================================================
TELEGRAM_BOT_TOKEN=
```

**CATATAN:** Telegram bot token akan diisi nanti setelah kita setup project.

---

## 🐳 Langkah 2: Start Container

### 2.1 Build dan Start Services

```bash
# Masuk ke folder docker
cd infrastructure/docker

# Start semua services (termasuk MinIO untuk development)
docker compose --profile development up -d

# Tunggu sampai semua services ready (sekitar 1-2 menit)
```

### 2.2 Verifikasi Services Running

```bash
# Cek status containers
docker compose ps

# Semua services harus status "Up" atau "healthy"
```

### 2.3 Cek Health Endpoint

```bash
# Windows CMD
curl http://localhost:8000/api/v1/health

# Atau buka di browser:
# http://localhost:8000/api/v1/health
```

**Expected Response:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "services": {
    "database": {"status": "connected"},
    "storage": {"status": "connected", "backend": "minio"},
    "celery": {"status": "running"},
    "llm": {"status": "available", "provider": "gemini"}
  }
}
```

---

## 📦 Langkah 3: Buat Project

### 3.1 Buat Project Baru

```bash
curl -X POST "http://localhost:8000/api/v1/projects" ^
  -H "Content-Type: application/json" ^
  -d "{\"name\": \"Customer Support Bot\", \"description\": \"Bot untuk testing RAG\"}"
```

**Response:**
```json
{
  "id": 1,
  "name": "Customer Support Bot",
  "slug": "customer-support-bot",
  "description": "Bot untuk testing RAG",
  "is_active": true,
  "created_at": "2025-11-13T..."
}
```

**📝 SIMPAN:** `id` project (contoh: `1`)

### 3.2 Generate API Key

```bash
curl -X POST "http://localhost:8000/api/v1/projects/1/api-keys" ^
  -H "Content-Type: application/json" ^
  -d "{\"name\": \"Testing Key\"}"
```

**Response:**
```json
{
  "id": 1,
  "name": "Testing Key",
  "key": "rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234",
  "project_id": 1,
  "is_active": true
}
```

**📝 SIMPAN:** API key lengkap (contoh: `rag_abc123...`)

---

## 📄 Langkah 4: Upload Dokumen

### 4.1 Upload File via Postman

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/documents/upload?project_id=1`

**Headers:**
```
X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234
```

**Body:** 
- Type: `form-data`
- Key: `file`
- Value: Pilih file dokumen Anda (PDF/DOCX/TXT)

**Response:**
```json
{
  "id": 1,
  "filename": "1_1731408600_document.pdf",
  "original_filename": "document.pdf",
  "file_size": 1024000,
  "status": "pending",
  "project_id": 1
}
```

### 4.2 Cek Status Processing

```bash
curl -X GET "http://localhost:8000/api/v1/documents/1/status" ^
  -H "X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234"
```

**Tunggu sampai status = "completed"** (biasanya 30 detik - 2 menit tergantung ukuran file)

**Response saat selesai:**
```json
{
  "document_id": 1,
  "document_status": "completed",
  "overall_progress": 100.0,
  "is_completed": true,
  "has_errors": false
}
```

---

## 💬 Langkah 5: Test Chat API (via Postman)

### 5.1 Test Chat Sederhana

**Method:** POST  
**URL:** `http://localhost:8000/api/v1/projects/1/chat`

**Headers:**
```
Content-Type: application/json
X-API-Key: rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234
```

**Body (JSON):**
```json
{
  "message": "Apa isi dokumen yang saya upload?"
}
```

**Response:**
```json
{
  "response": "Berdasarkan dokumen yang Anda upload, ...",
  "conversation_id": "123e4567-e89b-12d3-a456-426614174000",
  "sources": [
    {
      "document_name": "document.pdf",
      "similarity_score": 0.89,
      "chunk_index": 5
    }
  ],
  "metadata": {
    "model": "gemini-pro",
    "num_sources": 1
  }
}
```

### 5.2 Test Chat dengan Context

**Body (JSON):**
```json
{
  "message": "Bisakah dijelaskan lebih detail?",
  "conversation_id": "123e4567-e89b-12d3-a456-426614174000"
}
```

---

## 🤖 Langkah 6: Setup Telegram Bot

### 6.1 Buat Bot di Telegram

1. Buka Telegram, cari **@BotFather**
2. Kirim: `/newbot`
3. Masukkan nama bot: `My RAG Bot`
4. Masukkan username: `my_rag_test_bot` (harus unik dan diakhiri `_bot`)
5. **Copy token** yang diberikan

### 6.2 Setup Bot Client

```bash
# Masuk ke folder telegram bot
cd examples/telegram-bot

# Install dependencies
pip install -r requirements.txt
```

### 6.3 Buat File .env untuk Bot

Buat file `.env` di folder `examples/telegram-bot/`:

```env
# Telegram Bot Configuration
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz

# RAG API Configuration
API_BASE_URL=http://localhost:8000
API_KEY=rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234
PROJECT_ID=1
```

**Ganti dengan:**
- `TELEGRAM_BOT_TOKEN`: Token dari BotFather
- `API_KEY`: API key yang Anda generate di Langkah 3.2
- `PROJECT_ID`: ID project Anda (biasanya `1`)

---

## 🎉 Langkah 7: Testing via Telegram Bot

### 7.1 Jalankan Bot

```bash
# Pastikan masih di folder examples/telegram-bot
python bot.py
```

**Output yang diharapkan:**
```
INFO - Starting Telegram bot...
INFO - API Base URL: http://localhost:8000
INFO - Project ID: 1
INFO - Bot started! Press Ctrl+C to stop.
```

### 7.2 Test di Telegram

1. **Buka Telegram**, cari bot Anda (contoh: `@my_rag_test_bot`)
2. **Klik Start** atau kirim `/start`
3. **Kirim pertanyaan** tentang dokumen yang Anda upload

**Contoh percakapan:**
```
You: /start
Bot: 👋 Hello! I'm a RAG-powered assistant...

You: Apa isi dokumen yang saya upload?
Bot: Berdasarkan dokumen yang Anda upload, ...
     
     📚 Sources:
     1. document.pdf (89% match)

You: Bisakah dijelaskan lebih detail?
Bot: Tentu! Berikut penjelasan lebih detail...
```

### 7.3 Test Commands

- `/start` - Welcome message
- `/help` - Help information
- `/new` - Start new conversation (clear context)

---

## ✅ Checklist Testing

### Basic Functionality
- [ ] Container semua running (postgres, backend, celery, minio)
- [ ] Health endpoint return "healthy"
- [ ] Project berhasil dibuat
- [ ] API key berhasil di-generate
- [ ] Dokumen berhasil di-upload
- [ ] Document processing selesai (status = completed)
- [ ] Chat API return response yang relevan
- [ ] Chat dengan context berfungsi (conversation_id)

### Telegram Bot
- [ ] Bot berhasil dibuat di BotFather
- [ ] Bot client berhasil dijalankan
- [ ] Bot merespons `/start` command
- [ ] Bot menjawab pertanyaan dengan benar
- [ ] Bot menampilkan sources
- [ ] Bot mengingat context percakapan
- [ ] `/new` command clear context

---

## 🔍 Troubleshooting

### Problem: Health endpoint error

**Solusi:**
```bash
# Cek logs
cd infrastructure/docker
docker compose logs backend

# Restart services
docker compose restart
```

### Problem: Document processing stuck di "pending"

**Solusi:**
```bash
# Cek celery worker logs
docker compose logs celery-worker

# Restart celery
docker compose restart celery-worker
```

### Problem: Chat tidak return response

**Solusi:**
1. Pastikan Gemini API key valid
2. Cek logs backend: `docker compose logs backend`
3. Verifikasi dokumen sudah status "completed"
4. Test health: `curl http://localhost:8000/api/v1/health`

### Problem: Telegram bot tidak merespons

**Solusi:**
1. Pastikan bot client masih running
2. Cek token Telegram benar
3. Cek API_KEY dan PROJECT_ID benar di `.env`
4. Lihat logs di terminal bot client

---

## 📊 Monitoring

### Lihat Logs Real-time

```bash
# All services
docker compose logs -f

# Backend only
docker compose logs -f backend

# Celery only
docker compose logs -f celery-worker
```

### Cek Database

```bash
# Akses PostgreSQL
docker compose exec postgres psql -U raguser -d rag_factory

# Query projects
SELECT id, name, slug FROM projects;

# Query documents
SELECT id, original_filename, status FROM documents;

# Exit
\q
```

### Cek MinIO Storage

Buka browser: http://localhost:9001

Login:
- Username: `minioadmin`
- Password: `minioadmin123`

Lihat bucket `documents` untuk file yang di-upload.

---

## 🎯 Next Steps

Setelah simulasi berhasil, Anda bisa:

1. **Upload lebih banyak dokumen** untuk knowledge base yang lebih kaya
2. **Customize prompt template** di `backend/app/services/prompt_template.py`
3. **Deploy ke production** menggunakan panduan di `infrastructure/docker/DEPLOYMENT_GUIDE.md`
4. **Integrate dengan WhatsApp** (lihat `backend/PLATFORM_ADAPTERS.md`)
5. **Setup webhook** untuk Telegram (production mode)
6. **Add rate limiting** untuk production
7. **Monitor dengan logging** dan metrics

---

## 📚 Dokumentasi Tambahan

- [PETUNJUK_PENGGUNAAN.md](../PETUNJUK_PENGGUNAAN.md) - Panduan lengkap
- [Backend README](../backend/README.md) - Dokumentasi backend
- [Chat API Reference](../backend/CHAT_API_QUICK_REFERENCE.md) - API reference
- [Deployment Guide](../infrastructure/docker/DEPLOYMENT_GUIDE.md) - Deploy production

---

**Selamat mencoba! 🚀**

Jika ada pertanyaan atau masalah, cek troubleshooting section atau lihat logs untuk detail error.
