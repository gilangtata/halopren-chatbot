#!/bin/bash
# ============================================================================
# RAG API Factory - Development Environment Startup Script
# ============================================================================
# Starts all development services: Docker containers + migrations
# ============================================================================

set -e

echo "🚀 RAG API Factory - Development Environment"
echo "============================================="
echo ""

# Start Docker services
echo "🐳 Starting Docker services (Postgres + MinIO)..."
cd infrastructure/docker
docker compose up -d
cd ../..
echo "✓ Docker services started"
echo ""

# Wait for services to be ready
echo "⏳ Waiting for services to be ready..."
sleep 5
echo ""

# Check if venv exists
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found!"
    echo "   Run: make setup"
    exit 1
else
    echo "✓ Virtual environment exists"
fi
echo ""

# Activate venv
echo "🔌 Activating virtual environment..."
source venv/bin/activate
echo "✓ Virtual environment activated"
echo ""

# Run migrations
echo "📊 Running database migrations..."
alembic upgrade head
echo "✓ Migrations completed"
echo ""

# Check container status
echo "============================================="
echo "📊 Service Status:"
echo "============================================="
docker ps --filter "name=rag-factory" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
echo ""

echo "============================================="
echo "✅ Development environment is ready!"
echo ""
echo "🚀 To start the application:"
echo ""
echo "   Terminal 1 (Backend):"
echo "   $ ./start-backend.sh"
echo ""
echo "   Terminal 2 (Celery - optional):"
echo "   $ ./start-celery.sh"
echo ""
echo "📍 Service URLs:"
echo "   • Backend API:    http://localhost:8000"
echo "   • API Docs:       http://localhost:8000/docs"
echo "   • MinIO Console:  http://localhost:9001"
echo "     - User: minioadmin"
echo "     - Pass: minioadmin123"
echo ""
echo "🛑 To stop services:"
echo "   $ cd infrastructure/docker && docker compose down"
echo "============================================="
