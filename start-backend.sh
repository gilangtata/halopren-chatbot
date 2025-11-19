#!/bin/bash
# ============================================================================
# RAG API Factory - Development Server Startup Script
# ============================================================================
# Starts the FastAPI backend server with uvicorn in DEVELOPMENT mode
# For production, use ./start-production.sh or systemd service
# ============================================================================

set -e

echo "🌐 RAG API Factory - Starting Backend Server"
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

# Check MinIO (optional)
echo "💾 Checking MinIO..."
if curl -s http://localhost:9000/minio/health/live > /dev/null 2>&1; then
    echo "✓ MinIO is ready"
else
    echo "⚠️  MinIO is not accessible (optional)"
fi
echo ""

# Start server
echo "============================================"
echo "🚀 Starting Development Server..."
echo ""
echo "   Mode:     DEVELOPMENT"
echo "   Auto-reload: Enabled"
echo ""
echo "   📍 URL:      http://localhost:8000"
echo "   📖 API Docs: http://localhost:8000/docs"
echo "   🔍 Health:   http://localhost:8000/health"
echo ""
echo "   ⚠️  For production, use: ./start-production.sh"
echo ""
echo "   Press Ctrl+C to stop"
echo "============================================"
echo ""

# Run uvicorn with reload for development
uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --reload \
    --log-level info
