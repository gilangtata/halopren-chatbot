#!/bin/bash
# ============================================================================
# RAG API Factory - Production Server Startup Script
# ============================================================================
# Starts the FastAPI backend server with uvicorn in PRODUCTION mode
# Designed to run behind a reverse proxy (Nginx/Caddy)
# ============================================================================

set -e

echo "🌐 RAG API Factory - Starting Production Server"
echo "============================================"
echo ""

# Check if venv exists
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found!"
    echo "   Run: make setup"
    exit 1
fi

# Activate venv
echo "🔌 Activating virtual environment..."
source venv/bin/activate
echo "✓ Virtual environment activated"
echo ""

# Check .env file
if [ ! -f ".env" ]; then
    echo "❌ .env file not found!"
    echo "   Copy from .env.example and configure it"
    exit 1
fi

# Load environment
source .env

# Validate production settings
echo "🔍 Validating production configuration..."
if [ "${ENVIRONMENT:-development}" != "production" ]; then
    echo "⚠️  WARNING: ENVIRONMENT is not set to 'production' in .env"
    read -p "   Continue anyway? (y/n): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

if [ "${DEBUG:-true}" = "true" ]; then
    echo "⚠️  WARNING: DEBUG is enabled in .env"
    echo "   Set DEBUG=false for production"
    read -p "   Continue anyway? (y/n): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

if [ -z "${SECRET_KEY}" ] || [ "${SECRET_KEY}" = "change-this-to-a-random-secret-key-in-production" ]; then
    echo "❌ ERROR: SECRET_KEY is not configured properly"
    echo "   Generate a secure key:"
    echo "   python3 -c 'import secrets; print(secrets.token_urlsafe(32))'"
    exit 1
fi

echo "✓ Configuration validated"
echo ""

# Check database connection
echo "📊 Checking database connection..."
if docker exec rag-factory-db pg_isready -U ragfactory -d rag_factory_db > /dev/null 2>&1; then
    echo "✓ Database is ready"
else
    echo "❌ Database is not accessible!"
    echo "   Start it with: cd infrastructure/docker && docker compose up -d"
    exit 1
fi
echo ""

# Check MinIO
echo "💾 Checking MinIO..."
if curl -s http://localhost:9000/minio/health/live > /dev/null 2>&1; then
    echo "✓ MinIO is ready"
else
    echo "⚠️  MinIO is not accessible (continuing...)"
fi
echo ""

# Get number of CPU cores for workers
WORKERS=${UVICORN_WORKERS:-$(nproc)}
if [ "$WORKERS" -gt 8 ]; then
    WORKERS=8  # Cap at 8 workers
fi

# Start server
echo "============================================"
echo "🚀 Starting Production Server..."
echo ""
echo "   Mode:     PRODUCTION"
echo "   Workers:  $WORKERS"
echo "   Host:     127.0.0.1 (localhost only)"
echo "   Port:     8000"
echo ""
echo "   ⚠️  Server binds to localhost only"
echo "   🌐 Access via reverse proxy (Nginx/Caddy)"
echo ""
echo "   Press Ctrl+C to stop"
echo "============================================"
echo ""

# Run uvicorn in production mode
exec uvicorn app.main:app \
    --host 127.0.0.1 \
    --port 8000 \
    --workers "$WORKERS" \
    --log-level warning \
    --no-access-log \
    --proxy-headers \
    --forwarded-allow-ips='*'
