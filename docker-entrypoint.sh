#!/bin/bash
set -e

echo "=========================================="
echo "Starting RAG Factory backend initialization"
echo "=========================================="

# Wait for database to be ready
echo "Waiting for PostgreSQL to be ready..."
MAX_RETRIES=30
RETRY_COUNT=0

until python -c "import psycopg2; psycopg2.connect(host='${POSTGRES_SERVER}', port='${POSTGRES_PORT}', user='${POSTGRES_USER}', password='${POSTGRES_PASSWORD}', dbname='${POSTGRES_DB}')" 2>/dev/null; do
  RETRY_COUNT=$((RETRY_COUNT+1))
  if [ $RETRY_COUNT -ge $MAX_RETRIES ]; then
    echo "ERROR: PostgreSQL is not available after $MAX_RETRIES attempts"
    exit 1
  fi
  echo "PostgreSQL is unavailable - sleeping (attempt $RETRY_COUNT/$MAX_RETRIES)"
  sleep 2
done
echo "PostgreSQL is ready!"

# Run Alembic migrations
echo "Running Alembic migrations..."
alembic upgrade head
echo "Migrations completed successfully!"

echo "=========================================="
echo "Starting FastAPI application..."
echo "=========================================="

# Start the FastAPI application (without --reload in production)
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
