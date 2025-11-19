#!/bin/bash
# ============================================================================
# RAG API Factory - Celery Worker Startup Script
# ============================================================================
# Starts Celery workers for background task processing
# ============================================================================

set -e

echo "⚙️  RAG API Factory - Starting Celery Worker"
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

# Check database (Celery uses Postgres as broker)
echo "📊 Checking database connection..."
if docker exec rag-factory-db pg_isready -U ragfactory -d rag_factory_db > /dev/null 2>&1; then
    echo "✓ Database is ready (Celery broker)"
else
    echo "❌ Database is not accessible!"
    echo "   Start it with: cd infrastructure/docker && docker compose up -d"
    exit 1
fi
echo ""

# Check MinIO (needed for document processing)
echo "💾 Checking MinIO..."
if curl -s http://localhost:9000/minio/health/live > /dev/null 2>&1; then
    echo "✓ MinIO is ready"
else
    echo "⚠️  MinIO is not accessible!"
    echo "   Document processing will fail without storage"
    echo "   Start it with: cd infrastructure/docker && docker compose up -d"
fi
echo ""

# Start Celery worker
echo "============================================"
echo "🚀 Starting Celery worker (Memory Optimized)..."
echo ""
echo "   📍 Broker: PostgreSQL (database-backed)"
echo "   🔢 Concurrency: 1 worker (reduced for memory)"
echo "   📦 Queues: default, priority, low_priority"
echo "   💾 Max Memory per Child: 2GB"
echo "   🔄 Max Tasks per Child: 10 (prevents memory leaks)"
echo ""
echo "   Press Ctrl+C to stop"
echo "============================================"
echo ""

# Run Celery worker with memory optimization
# Reduced concurrency to 1 to prevent OOM issues with PDF processing
# Added max-tasks-per-child to recycle workers and prevent memory leaks
celery -A app.celery_app worker \
    --loglevel=INFO \
    --concurrency=1 \
    --pool=threads \
    --max-tasks-per-child=10 \
    --max-memory-per-child=2000000 \
    --queues=default,priority,low_priority
