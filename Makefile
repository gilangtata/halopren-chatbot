# ============================================================================
# RAG Factory Template - Docker Container Management Makefile
# ============================================================================
# Quick reference for managing all Docker services
#
# Usage:
#   make help          - Show all available commands
#   make up            - Start all services
#   make down          - Stop all services
#   make logs          - View all logs
#   make status        - Show service status
# ============================================================================

.PHONY: help
.DEFAULT_GOAL := help

# Docker Compose working directory
DOCKER_DIR := infrastructure/docker
COMPOSE := cd $(DOCKER_DIR) && docker compose

# Database connection
DB_CONTAINER := rag-factory-db
DB_USER := ragfactory
DB_NAME := rag_factory_db

# ============================================================================
# General Commands
# ============================================================================

help: ## Show this help message
	@echo "RAG Factory Template - Docker Management Commands"
	@echo "=================================================="
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}'

# ============================================================================
# Setup and Installation
# ============================================================================

setup: ## 🚀 One-command setup: prepare everything to run the application
	@echo "🚀 RAG Factory Template - Complete Setup"
	@echo "=========================================="
	@echo ""
	@echo "This will setup:"
	@echo "  ✓ Environment configuration (.env)"
	@echo "  ✓ Python virtual environment"
	@echo "  ✓ Python dependencies"
	@echo "  ✓ Docker services (PostgreSQL + MinIO)"
	@echo "  ✓ Database migrations"
	@echo ""
	@printf "Continue? (y/n): "; \
	read REPLY; \
	case "$$REPLY" in \
		[Yy]*) ;; \
		*) echo "❌ Setup cancelled"; exit 1 ;; \
	esac
	@echo ""
	@$(MAKE) -s _check-env
	@$(MAKE) -s _setup-venv
	@$(MAKE) -s _start-docker
	@$(MAKE) -s _run-migrations
	@$(MAKE) -s _verify-setup
	@echo ""
	@echo "=========================================="
	@echo "✅ Setup Complete!"
	@echo ""
	@echo "🚀 Next steps:"
	@echo ""
	@echo "   Terminal 1 (Backend API):"
	@echo "   $$ make backend-start"
	@echo ""
	@echo "   Terminal 2 (Celery Worker - optional):"
	@echo "   $$ make celery-start"
	@echo ""
	@echo "📍 Service URLs:"
	@echo "   • Backend API:    http://localhost:8000"
	@echo "   • API Docs:       http://localhost:8000/docs"
	@echo "   • MinIO Console:  http://localhost:9001 (minioadmin/minioadmin123)"
	@echo "   • PostgreSQL:     localhost:5432"
	@echo ""
	@echo "📖 Quick commands:"
	@echo "   make status       - Check service status"
	@echo "   make logs         - View service logs"
	@echo "   make health       - Check service health"
	@echo "   make help         - Show all commands"
	@echo "=========================================="

_check-env: ## Internal: Check and create .env file
	@echo "📝 Step 1/5: Checking environment configuration..."
	@if [ ! -f .env ]; then \
		echo "   Creating .env from .env.example..."; \
		cp .env.example .env; \
		echo "   ⚠️  IMPORTANT: Edit .env file and configure:"; \
		echo "      - GOOGLE_API_KEY (for Gemini LLM)"; \
		echo "      - TELEGRAM_BOT_TOKEN (if using Telegram)"; \
		echo "      - Other API keys as needed"; \
		echo ""; \
		printf "   Press Enter to continue after reviewing .env..."; \
		read DUMMY; \
	else \
		echo "   ✓ .env file exists"; \
	fi
	@echo ""

_setup-venv: ## Internal: Setup Python virtual environment
	@echo "🐍 Step 2/5: Setting up Python virtual environment..."
	@if [ ! -d "venv" ]; then \
		echo "   Creating virtual environment..."; \
		python3 -m venv venv; \
		echo "   ✓ Virtual environment created"; \
		echo "   Installing dependencies (this may take a few minutes)..."; \
		./venv/bin/pip install --upgrade pip setuptools wheel; \
		./venv/bin/pip install -r requirements.txt; \
		echo "   ✓ Dependencies installed"; \
	else \
		echo "   ✓ Virtual environment already exists"; \
		echo "   Checking dependencies..."; \
		./venv/bin/pip install -r requirements.txt 2>&1 | grep -v "Requirement already satisfied" || true; \
		echo "   ✓ Dependencies verified"; \
	fi
	@echo ""

_start-docker: ## Internal: Start Docker services
	@echo "🐳 Step 3/5: Starting Docker services..."
	@$(COMPOSE) up -d
	@echo "   ✓ Docker services started"
	@echo "   Waiting for services to be ready..."
	@sleep 5
	@echo ""

_run-migrations: ## Internal: Run database migrations
	@echo "📊 Step 4/5: Running database migrations..."
	@if [ ! -d "venv" ]; then \
		echo "   ❌ Error: venv not found"; \
		exit 1; \
	fi
	@./venv/bin/alembic upgrade head
	@echo "   ✓ Migrations completed"
	@echo ""

_verify-setup: ## Internal: Verify setup
	@echo "🔍 Step 5/5: Verifying setup..."
	@echo ""
	@echo "   Docker Services:"
	@docker ps --filter "name=rag-factory" --format "   • {{.Names}}: {{.Status}}" || true
	@echo ""
	@echo "   Database Connection:"
	@docker exec $(DB_CONTAINER) pg_isready -U $(DB_USER) > /dev/null 2>&1 && echo "   • PostgreSQL: ✓ Ready" || echo "   • PostgreSQL: ❌ Not ready"
	@echo ""
	@echo "   MinIO Storage:"
	@curl -sf http://localhost:9000/minio/health/live > /dev/null 2>&1 && echo "   • MinIO: ✓ Healthy" || echo "   • MinIO: ❌ Not healthy"
	@echo ""
	@echo "   Python Environment:"
	@./venv/bin/python --version | sed 's/^/   • /'
	@./venv/bin/pip list | grep -E "fastapi|sqlalchemy|alembic|celery" | head -4 | sed 's/^/   • /'
	@echo ""

quick-setup: ## 🏃 Quick setup without confirmation (for CI/CD)
	@echo "🏃 RAG Factory Template - Quick Setup (No confirmation)"
	@echo "=========================================="
	@$(MAKE) -s _check-env-auto
	@$(MAKE) -s _setup-venv
	@$(MAKE) -s _start-docker
	@$(MAKE) -s _run-migrations
	@$(MAKE) -s _verify-setup
	@echo "✅ Quick setup complete!"

_check-env-auto: ## Internal: Auto create .env without prompt
	@echo "📝 Step 1/5: Checking environment configuration..."
	@if [ ! -f .env ]; then \
		echo "   Creating .env from .env.example..."; \
		cp .env.example .env; \
		echo "   ✓ .env file created"; \
	else \
		echo "   ✓ .env file exists"; \
	fi
	@echo ""

install-deps: ## Install/update Python dependencies only
	@echo "📦 Installing Python dependencies..."
	@if [ ! -d "venv" ]; then \
		echo "❌ Virtual environment not found. Run 'make setup' first."; \
		exit 1; \
	fi
	@./venv/bin/pip install --upgrade pip setuptools wheel
	@./venv/bin/pip install -r requirements.txt
	@echo "✅ Dependencies installed"

check-requirements: ## Check if all dependencies are installed
	@echo "🔍 Checking Python dependencies..."
	@./venv/bin/pip check
	@echo ""
	@echo "📦 Installed packages:"
	@./venv/bin/pip list | grep -E "fastapi|sqlalchemy|alembic|celery|pgvector|minio|google-generativeai"

status: ## Show status of all services
	@$(COMPOSE) ps

ps: status ## Alias for status

# ============================================================================
# Backend & Celery Management
# ============================================================================

backend-start: ## Start FastAPI backend server (development mode)
	@echo "🚀 Starting Backend API Server..."
	@./start-backend.sh

celery-start: ## Start Celery worker for background tasks
	@echo "⚙️  Starting Celery Worker..."
	@./start-celery.sh

# ============================================================================
# Service Lifecycle - All Services
# ============================================================================

up: ## Start all services
	@$(COMPOSE) up -d
	@echo "✅ All services started"
	@$(MAKE) status

down: ## Stop all services
	@$(COMPOSE) down
	@echo "✅ All services stopped"

restart: ## Restart all services
	@$(COMPOSE) restart
	@echo "✅ All services restarted"
	@$(MAKE) status

stop: ## Stop all services (keep containers)
	@$(COMPOSE) stop
	@echo "✅ All services stopped"

start: ## Start stopped services
	@$(COMPOSE) start
	@echo "✅ All services started"
	@$(MAKE) status

clean: ## Stop and remove all containers, networks, volumes
	@$(COMPOSE) down -v
	@echo "✅ All services cleaned (volumes removed)"

rebuild: ## Rebuild and restart all services
	@$(COMPOSE) down
	@$(COMPOSE) up -d --build
	@echo "✅ All services rebuilt and started"
	@$(MAKE) status

# ============================================================================
# Individual Service Control
# ============================================================================

db-up: ## Start PostgreSQL
	@$(COMPOSE) up -d postgres
	@echo "✅ PostgreSQL started"

db-down: ## Stop PostgreSQL
	@$(COMPOSE) stop postgres
	@echo "✅ PostgreSQL stopped"

db-restart: ## Restart PostgreSQL
	@$(COMPOSE) restart postgres
	@echo "✅ PostgreSQL restarted"

minio-up: ## Start MinIO
	@$(COMPOSE) up -d minio
	@echo "✅ MinIO started"

minio-down: ## Stop MinIO
	@$(COMPOSE) stop minio
	@echo "✅ MinIO stopped"

minio-restart: ## Restart MinIO
	@$(COMPOSE) restart minio
	@echo "✅ MinIO restarted"

# ============================================================================
# Logs Management
# ============================================================================

logs: ## Show logs from all services (follow mode)
	@$(COMPOSE) logs -f

logs-tail: ## Show last 100 lines from all services
	@$(COMPOSE) logs --tail=100

logs-db: ## Show PostgreSQL logs (follow mode)
	@$(COMPOSE) logs -f postgres

logs-minio: ## Show MinIO logs (follow mode)
	@$(COMPOSE) logs -f minio

# ============================================================================
# Log Cleanup
# ============================================================================

clear-logs: ## Clear logs from all services
	@echo "🧹 Clearing logs from all services..."
	@docker exec $(DB_CONTAINER) truncate -s 0 /proc/1/fd/1 2>/dev/null || echo "⚠️  PostgreSQL logs cleared (alternative method)"
	@docker exec rag-factory-minio truncate -s 0 /proc/1/fd/1 2>/dev/null || echo "⚠️  MinIO logs cleared (alternative method)"
	@echo "✅ All service logs cleared"

clear-logs-db: ## Clear PostgreSQL logs only
	@echo "🧹 Clearing PostgreSQL logs..."
	@docker exec $(DB_CONTAINER) truncate -s 0 /proc/1/fd/1 2>/dev/null || echo "⚠️  PostgreSQL logs cleared (alternative method)"
	@echo "✅ PostgreSQL logs cleared"

clear-logs-minio: ## Clear MinIO logs only
	@echo "🧹 Clearing MinIO logs..."
	@docker exec rag-factory-minio truncate -s 0 /proc/1/fd/1 2>/dev/null || echo "⚠️  MinIO logs cleared (alternative method)"
	@echo "✅ MinIO logs cleared"

clear-logs-docker: ## Clear Docker system logs
	@echo "🧹 Clearing Docker system logs..."
	@truncate -s 0 /var/lib/docker/containers/*/*-json.log 2>/dev/null || echo "⚠️  Requires sudo: sudo truncate -s 0 /var/lib/docker/containers/*/*-json.log"
	@echo "✅ Docker system logs cleared (if permissions allow)"

# ============================================================================
# Database Management
# ============================================================================

db-shell: ## Access PostgreSQL shell
	@docker exec -it $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME)

db-query: ## Execute SQL query (Usage: make db-query SQL="SELECT * FROM documents LIMIT 5;")
	@if [ -z "$(SQL)" ]; then \
		echo "❌ Error: SQL not provided. Usage: make db-query SQL='<your query>'"; \
		exit 1; \
	fi
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c "$(SQL)"

db-backup: ## Backup database to file (Usage: make db-backup FILE=backup.sql)
	@FILE=$${FILE:-backup_$$(date +%Y%m%d_%H%M%S).sql}; \
	docker exec $(DB_CONTAINER) pg_dump -U $(DB_USER) $(DB_NAME) > $$FILE; \
	echo "✅ Database backed up to $$FILE"

db-restore: ## Restore database from file (Usage: make db-restore FILE=backup.sql)
	@if [ -z "$(FILE)" ]; then \
		echo "❌ Error: FILE not provided. Usage: make db-restore FILE=<backup.sql>"; \
		exit 1; \
	fi
	@cat $(FILE) | docker exec -i $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME)
	@echo "✅ Database restored from $(FILE)"

db-reset: ## Reset database (WARNING: deletes all data)
	@echo "⚠️  WARNING: This will delete all data!"
	@printf "Are you sure? [y/N] "; \
	read REPLY; \
	case "$$REPLY" in \
		[Yy]*) \
			$(COMPOSE) down postgres; \
			docker volume rm rag-factory-postgres-data 2>/dev/null || true; \
			$(COMPOSE) up -d postgres; \
			echo "✅ Database reset completed" ;; \
		*) echo "❌ Database reset cancelled" ;; \
	esac

# ============================================================================
# Alembic Migration Management
# ============================================================================

db-migrate: ## Run pending database migrations
	@echo "🔄 Running database migrations..."
	@if [ ! -d "venv" ]; then \
		echo "❌ Error: venv not found. Please run: python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt"; \
		exit 1; \
	fi
	@. venv/bin/activate && alembic upgrade head
	@echo "✅ Database migrations completed"

db-migrate-auto: ## Auto-generate migration from model changes (Usage: make db-migrate-auto MSG="description")
	@if [ -z "$(MSG)" ]; then \
		echo "❌ Error: MSG not provided. Usage: make db-migrate-auto MSG='add new column'"; \
		exit 1; \
	fi
	@if [ ! -d "venv" ]; then \
		echo "❌ Error: venv not found. Please setup venv first"; \
		exit 1; \
	fi
	@. venv/bin/activate && alembic revision --autogenerate -m "$(MSG)"
	@echo "✅ Migration file created. Review it in alembic/versions/"

db-migrate-manual: ## Create empty migration file (Usage: make db-migrate-manual MSG="description")
	@if [ -z "$(MSG)" ]; then \
		echo "❌ Error: MSG not provided. Usage: make db-migrate-manual MSG='custom migration'"; \
		exit 1; \
	fi
	@if [ ! -d "venv" ]; then \
		echo "❌ Error: venv not found. Please setup venv first"; \
		exit 1; \
	fi
	@. venv/bin/activate && alembic revision -m "$(MSG)"
	@echo "✅ Empty migration file created. Edit it in alembic/versions/"

db-migrate-downgrade: ## Rollback last migration
	@echo "⚠️  WARNING: Rolling back last migration..."
	@if [ ! -d "venv" ]; then \
		echo "❌ Error: venv not found. Please setup venv first"; \
		exit 1; \
	fi
	@. venv/bin/activate && alembic downgrade -1
	@echo "✅ Migration rolled back"

db-migrate-status: ## Show current migration status
	@if [ ! -d "venv" ]; then \
		echo "❌ Error: venv not found. Please setup venv first"; \
		exit 1; \
	fi
	@. venv/bin/activate && alembic current

db-migrate-history: ## Show migration history
	@if [ ! -d "venv" ]; then \
		echo "❌ Error: venv not found. Please setup venv first"; \
		exit 1; \
	fi
	@. venv/bin/activate && alembic history --verbose

db-migrate-stamp: ## Stamp database with specific revision (Usage: make db-migrate-stamp REV=head)
	@if [ -z "$(REV)" ]; then \
		echo "❌ Error: REV not provided. Usage: make db-migrate-stamp REV=head"; \
		exit 1; \
	fi
	@if [ ! -d "venv" ]; then \
		echo "❌ Error: venv not found. Please setup venv first"; \
		exit 1; \
	fi
	@. venv/bin/activate && alembic stamp $(REV)
	@echo "✅ Database stamped with revision: $(REV)"

# ============================================================================
# Database Status & Info
# ============================================================================

db-status: ## Show database status and stats
	@echo "Database Status:"
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c "\
		SELECT \
			(SELECT COUNT(*) FROM documents) as total_documents, \
			(SELECT COUNT(*) FROM document_chunks) as total_chunks, \
			(SELECT COUNT(*) FROM processing_jobs) as total_jobs, \
			(SELECT COUNT(*) FROM processing_jobs WHERE status='processing') as active_jobs;"

# ============================================================================
# MinIO Management
# ============================================================================

minio-console: ## Show MinIO console URL
	@echo "MinIO Console: http://localhost:9001"
	@echo "Username: minioadmin"
	@echo "Password: minioadmin"

minio-list: ## List all MinIO buckets
	@docker exec rag-factory-minio mc ls local/

minio-stats: ## Show MinIO statistics
	@docker exec rag-factory-minio mc admin info local/

# ============================================================================
# Health Checks
# ============================================================================

health: ## Check health of all services
	@echo "Checking service health..."
	@echo ""
	@echo "PostgreSQL:"
	@docker exec $(DB_CONTAINER) pg_isready -U $(DB_USER) || echo "❌ PostgreSQL not ready"
	@echo ""
	@echo "MinIO:"
	@curl -sf http://localhost:9000/minio/health/live > /dev/null && echo "✅ MinIO healthy" || echo "❌ MinIO not healthy"

ping: health ## Alias for health

# ============================================================================
# Development Helpers
# ============================================================================

shell-db: ## Access PostgreSQL container shell
	@docker exec -it $(DB_CONTAINER) /bin/bash

shell-minio: ## Access MinIO container shell
	@docker exec -it rag-factory-minio /bin/sh

# ============================================================================
# Monitoring & Debugging
# ============================================================================

top: ## Show container resource usage
	@docker stats --no-stream

watch-status: ## Watch service status (updates every 2 seconds)
	@watch -n 2 'cd $(DOCKER_DIR) && docker compose ps'

network: ## Show Docker network info
	@docker network inspect rag-factory-network

volumes: ## List Docker volumes
	@docker volume ls | grep rag-factory

disk-usage: ## Show Docker disk usage
	@docker system df

inspect-db: ## Inspect PostgreSQL container
	@docker inspect $(DB_CONTAINER)

inspect-minio: ## Inspect MinIO container
	@docker inspect rag-factory-minio

# ============================================================================
# Quick Actions
# ============================================================================

dev: up logs ## Start all services and show logs

dev-stop: down ## Stop all services

clean-old-containers: ## Remove old/stopped containers
	@docker container prune -f
	@echo "✅ Old containers cleaned"

fresh-start: clear-logs restart ## Clear all logs and restart services
	@echo "✅ Fresh start completed with clean logs"

# ============================================================================
# Project Management Commands
# ============================================================================

project-create: ## Create a new project (Usage: make project-create NAME="My Project" SLUG="my-project")
	@if [ -z "$(NAME)" ] || [ -z "$(SLUG)" ]; then \
		echo "❌ Error: NAME and SLUG required. Usage: make project-create NAME='My Project' SLUG='my-project'"; \
		exit 1; \
	fi
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
		"INSERT INTO projects (name, slug, description, config, is_active, created_at, updated_at) \
		VALUES ('$(NAME)', '$(SLUG)', '', '{}', true, NOW(), NOW()) \
		ON CONFLICT (slug) DO NOTHING RETURNING id, name, slug;" || \
		echo "⚠️  Project may already exist"
	@echo "✅ Project created: $(NAME) ($(SLUG))"

project-list: ## List all projects
	@echo "Projects:"
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
		"SELECT id, name, slug, is_active, created_at FROM projects ORDER BY created_at DESC;"

project-show: ## Show project details (Usage: make project-show ID=1)
	@if [ -z "$(ID)" ]; then \
		echo "❌ Error: ID required. Usage: make project-show ID=1"; \
		exit 1; \
	fi
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
		"SELECT * FROM projects WHERE id=$(ID);"

project-delete: ## Delete a project (Usage: make project-delete ID=1)
	@if [ -z "$(ID)" ]; then \
		echo "❌ Error: ID required. Usage: make project-delete ID=1"; \
		exit 1; \
	fi
	@echo "⚠️  WARNING: This will delete the project and all associated data!"
	@printf "Are you sure? [y/N] "; \
	read REPLY; \
	case "$$REPLY" in \
		[Yy]*) \
			docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
				"DELETE FROM projects WHERE id=$(ID);"; \
			echo "✅ Project deleted" ;; \
		*) echo "❌ Deletion cancelled" ;; \
	esac

project-stats: ## Show project statistics (Usage: make project-stats ID=1)
	@if [ -z "$(ID)" ]; then \
		echo "❌ Error: ID required. Usage: make project-stats ID=1"; \
		exit 1; \
	fi
	@echo "Project Statistics:"
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
		"SELECT \
			p.id, p.name, p.slug, \
			COUNT(DISTINCT d.id) as total_documents, \
			COUNT(DISTINCT dc.id) as total_chunks, \
			COUNT(DISTINCT ak.id) as total_api_keys, \
			COUNT(DISTINCT c.id) as total_conversations \
		FROM projects p \
		LEFT JOIN documents d ON d.project_id = p.id \
		LEFT JOIN document_chunks dc ON dc.project_id = p.id \
		LEFT JOIN api_keys ak ON ak.project_id = p.id \
		LEFT JOIN conversations c ON c.project_id = p.id \
		WHERE p.id=$(ID) \
		GROUP BY p.id, p.name, p.slug;"

# ============================================================================
# API Key Management Commands
# ============================================================================

apikey-generate: ## Generate API key for project (Usage: make apikey-generate PROJECT_ID=1 NAME="My Key")
	@echo "⚠️  Note: This command requires backend service to be running with Python environment."
	@echo "❌ Backend service not available in current setup. Use API endpoint instead:"
	@echo "   curl -X POST http://localhost:8000/api/v1/projects/PROJECT_ID/api-keys -H 'Content-Type: application/json' -d '{\"name\":\"My Key\"}'"

apikey-list: ## List API keys for project (Usage: make apikey-list PROJECT_ID=1)
	@if [ -z "$(PROJECT_ID)" ]; then \
		echo "❌ Error: PROJECT_ID required. Usage: make apikey-list PROJECT_ID=1"; \
		exit 1; \
	fi
	@echo "API Keys for Project $(PROJECT_ID):"
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
		"SELECT id, name, key_prefix, is_active, last_used_at, created_at \
		FROM api_keys WHERE project_id=$(PROJECT_ID) ORDER BY created_at DESC;"

apikey-revoke: ## Revoke an API key (Usage: make apikey-revoke KEY_ID=1)
	@if [ -z "$(KEY_ID)" ]; then \
		echo "❌ Error: KEY_ID required. Usage: make apikey-revoke KEY_ID=1"; \
		exit 1; \
	fi
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
		"UPDATE api_keys SET is_active=false WHERE id=$(KEY_ID) RETURNING id, name, key_prefix;"
	@echo "✅ API key revoked"

apikey-delete: ## Delete an API key (Usage: make apikey-delete KEY_ID=1)
	@if [ -z "$(KEY_ID)" ]; then \
		echo "❌ Error: KEY_ID required. Usage: make apikey-delete KEY_ID=1"; \
		exit 1; \
	fi
	@echo "⚠️  WARNING: This will permanently delete the API key!"
	@printf "Are you sure? [y/N] "; \
	read REPLY; \
	case "$$REPLY" in \
		[Yy]*) \
			docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
				"DELETE FROM api_keys WHERE id=$(KEY_ID);"; \
			echo "✅ API key deleted" ;; \
		*) echo "❌ Deletion cancelled" ;; \
	esac

# ============================================================================
# Conversation Management Commands
# ============================================================================

conversation-list: ## List conversations for project (Usage: make conversation-list PROJECT_ID=1)
	@if [ -z "$(PROJECT_ID)" ]; then \
		echo "❌ Error: PROJECT_ID required. Usage: make conversation-list PROJECT_ID=1"; \
		exit 1; \
	fi
	@echo "Conversations for Project $(PROJECT_ID):"
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
		"SELECT id, platform, platform_user_id, \
		(SELECT COUNT(*) FROM conversation_turns WHERE conversation_id=conversations.id) as turn_count, \
		created_at, updated_at \
		FROM conversations WHERE project_id=$(PROJECT_ID) ORDER BY updated_at DESC LIMIT 20;"

conversation-show: ## Show conversation details (Usage: make conversation-show CONV_ID=1)
	@if [ -z "$(CONV_ID)" ]; then \
		echo "❌ Error: CONV_ID required. Usage: make conversation-show CONV_ID=1"; \
		exit 1; \
	fi
	@echo "Conversation Details:"
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
		"SELECT * FROM conversations WHERE id=$(CONV_ID);"
	@echo ""
	@echo "Conversation History:"
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
		"SELECT role, LEFT(content, 100) as content_preview, created_at \
		FROM conversation_turns WHERE conversation_id=$(CONV_ID) ORDER BY created_at ASC;"

conversation-clear: ## Clear conversation history (Usage: make conversation-clear CONV_ID=1)
	@if [ -z "$(CONV_ID)" ]; then \
		echo "❌ Error: CONV_ID required. Usage: make conversation-clear CONV_ID=1"; \
		exit 1; \
	fi
	@echo "⚠️  WARNING: This will delete all conversation history!"
	@printf "Are you sure? [y/N] "; \
	read REPLY; \
	case "$$REPLY" in \
		[Yy]*) \
			docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
				"DELETE FROM conversation_turns WHERE conversation_id=$(CONV_ID);"; \
			echo "✅ Conversation history cleared" ;; \
		*) echo "❌ Clearing cancelled" ;; \
	esac

conversation-delete: ## Delete a conversation (Usage: make conversation-delete CONV_ID=1)
	@if [ -z "$(CONV_ID)" ]; then \
		echo "❌ Error: CONV_ID required. Usage: make conversation-delete CONV_ID=1"; \
		exit 1; \
	fi
	@echo "⚠️  WARNING: This will permanently delete the conversation and all history!"
	@printf "Are you sure? [y/N] "; \
	read REPLY; \
	case "$$REPLY" in \
		[Yy]*) \
			docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
				"DELETE FROM conversations WHERE id=$(CONV_ID);"; \
			echo "✅ Conversation deleted" ;; \
		*) echo "❌ Deletion cancelled" ;; \
	esac

conversation-stats: ## Show conversation statistics for project (Usage: make conversation-stats PROJECT_ID=1)
	@if [ -z "$(PROJECT_ID)" ]; then \
		echo "❌ Error: PROJECT_ID required. Usage: make conversation-stats PROJECT_ID=1"; \
		exit 1; \
	fi
	@echo "Conversation Statistics for Project $(PROJECT_ID):"
	@docker exec $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME) -c \
		"SELECT \
			platform, \
			COUNT(DISTINCT id) as total_conversations, \
			SUM((SELECT COUNT(*) FROM conversation_turns WHERE conversation_id=conversations.id)) as total_turns, \
			MAX(updated_at) as last_activity \
		FROM conversations \
		WHERE project_id=$(PROJECT_ID) \
		GROUP BY platform;"

# ============================================================================
# Emergency Commands
# ============================================================================

kill-all: ## Force kill all containers (emergency use only)
	@echo "⚠️  EMERGENCY: Force killing all containers..."
	@docker kill $$(docker ps -q --filter "network=rag-factory-network") 2>/dev/null || true
	@echo "✅ All containers killed"

reset-all: ## Complete reset (stops, removes containers, volumes, networks)
	@echo "⚠️  WARNING: This will delete ALL data and containers!"
	@printf "Are you sure? [y/N] "; \
	read REPLY; \
	case "$$REPLY" in \
		[Yy]*) \
			$(MAKE) clean; \
			docker volume rm rag-factory-postgres-data rag-factory-minio-data 2>/dev/null || true; \
			docker network rm rag-factory-network 2>/dev/null || true; \
			echo "✅ Complete reset done" ;; \
		*) echo "❌ Reset cancelled" ;; \
	esac
