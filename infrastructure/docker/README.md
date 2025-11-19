# Database & Storage Setup Guide

## Overview

The RAG Factory uses a simplified setup approach:

1. **PostgreSQL** - Database with pgvector extension (auto-created on first run)
2. **MinIO** - S3-compatible object storage (requires one-time bucket setup)
3. **Alembic Migrations** - Handles all database schema (run via `make db-migrate`)

## PostgreSQL Setup

PostgreSQL container uses the official `pgvector/pgvector:pg16` image which includes:
- PostgreSQL 16
- pgvector extension (for vector embeddings)
- pg_trgm extension (for text similarity)
- uuid-ossp extension (for UUID generation)

The database is created automatically when the container starts for the first time.

### Database Extensions

All required extensions are enabled via Alembic migrations (not init scripts).
Extensions will be created when you run migrations.

## Initial Setup

### 1. Start Docker Services
```bash
# From project root
make up

# Or manually:
cd infrastructure/docker && docker compose up -d
```

### 2. Run Database Migrations
```bash
# From project root (requires venv setup)
make db-migrate

# Or manually:
source venv/bin/activate
alembic upgrade head
```

### 3. Setup MinIO Bucket (One-time)

**Option A: Via Web UI (Recommended)**
1. Open MinIO Console: http://localhost:9001
2. Login with credentials from `.env`:
   - Username: `minioadmin` (MINIO_ACCESS_KEY)
   - Password: `minioadmin123` (MINIO_SECRET_KEY)
3. Click "Buckets" → "Create Bucket"
4. Enter bucket name: `documents` (matches MINIO_BUCKET in .env)
5. Click "Create"

**Option B: Via MinIO Client (mc)**
```bash
# Install mc client (if not installed)
docker exec rag-factory-minio mc alias set local http://localhost:9000 minioadmin minioadmin123

# Create bucket
docker exec rag-factory-minio mc mb local/documents

# Verify
docker exec rag-factory-minio mc ls local/
```

### 4. Verify Setup
```bash
# Check service status
make status

# Check database connection
make db-shell
# Then run: \dx (to see extensions)
# Then run: \dt (to see tables)
# Type: \q (to exit)

# Check MinIO health
curl http://localhost:9000/minio/health/live
```

## Database Migrations

### Run Migrations
```bash
# From project root (requires venv)
make db-migrate
```

### Create New Migration
```bash
# Auto-generate from model changes
make db-migrate-auto MSG="add new column"

# Or create empty migration file
make db-migrate-manual MSG="custom migration"
```

### View Migration Status
```bash
# Check current migration version
make db-migrate-status

# View migration history
make db-migrate-history
```

### Rollback Migration
```bash
# Rollback last migration
make db-migrate-downgrade
```

## Troubleshooting

### PostgreSQL Issues

**Database not ready:**
```bash
# Check PostgreSQL status
make health

# View PostgreSQL logs
make logs-db

# Restart PostgreSQL
make db-restart
```

**Extensions not found:**
```bash
# Check extensions
make db-query SQL="\dx"

# If missing, run migrations
make db-migrate
```

**Start fresh (WARNING: deletes all data):**
```bash
# Option 1: Reset database only
make db-reset

# Option 2: Reset everything
make reset-all
```

### MinIO Issues

**Bucket not found:**
```bash
# List buckets
docker exec rag-factory-minio mc ls local/

# Create bucket manually
docker exec rag-factory-minio mc mb local/documents

# Or use Web UI: http://localhost:9001
```

**MinIO not responding:**
```bash
# Check MinIO status
curl http://localhost:9000/minio/health/live

# View MinIO logs
make logs-minio

# Restart MinIO
make minio-restart
```

**Connection refused errors:**
- Ensure `MINIO_ENDPOINT=localhost:9000` in `.env`
- Verify MinIO is running: `make status`
- Check if port 9000 is available: `netstat -tulpn | grep 9000`

### Migration Issues

**Alembic version table not found:**
```bash
# Initialize alembic
source venv/bin/activate
alembic stamp head
```

**Migration conflicts:**
```bash
# Check migration status
make db-migrate-status

# View history
make db-migrate-history

# If needed, stamp to specific version
make db-migrate-stamp REV=head
```
