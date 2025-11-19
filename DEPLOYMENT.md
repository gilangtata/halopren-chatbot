# Deployment Guide - RAG API Factory

Panduan deployment RAG API Factory ke production VPS.

## 🎯 Overview

Guide ini membahas deployment production-ready dengan:
- ✅ Python 3.11/3.12/3.13 (supported versions)
- ✅ Docker untuk services (PostgreSQL, MinIO)
- ✅ Systemd untuk FastAPI backend
- ✅ Nginx sebagai reverse proxy
- ✅ SSL/TLS dengan Let's Encrypt
- ✅ Process monitoring dengan supervisor

## 📋 Prerequisites VPS

### Minimum Requirements
- **OS**: Ubuntu 22.04 LTS atau 24.04 LTS
- **RAM**: 4GB minimum (8GB recommended)
- **CPU**: 2 vCPU minimum
- **Disk**: 50GB minimum (SSD recommended)
- **Network**: Public IP address dengan domain/subdomain

### Software Requirements
- Python 3.11, 3.12, atau 3.13
- Docker & Docker Compose
- Nginx
- Supervisor (optional, untuk process management)

## 🚀 Deployment Steps

### 1. Persiapan Server

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Python 3.11/3.12/3.13 (pilih salah satu)
# Recommended: Python 3.11 atau 3.12 untuk stability
sudo apt install -y python3.11 python3.11-venv python3.11-dev
# atau
# sudo apt install -y python3.12 python3.12-venv python3.12-dev
# atau (Ubuntu 24.04+)
# sudo apt install -y python3.13 python3.13-venv python3.13-dev

# Install build essentials
sudo apt install -y build-essential pkg-config libpq-dev

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# Install Docker Compose
sudo apt install -y docker-compose-plugin

# Install Nginx
sudo apt install -y nginx

# Install Supervisor (optional)
sudo apt install -y supervisor

# Install certbot untuk SSL
sudo apt install -y certbot python3-certbot-nginx

# Re-login untuk apply docker group
exit  # then SSH again
```

### 2. Clone & Setup Application

```bash
# Create application directory
sudo mkdir -p /opt/rag-api-factory
sudo chown $USER:$USER /opt/rag-api-factory
cd /opt/rag-api-factory

# Clone repository
git clone <your-repo-url> .

# Setup environment
cp .env.example .env
nano .env  # Edit configuration
```

### 3. Configure Environment Variables

Edit `/opt/rag-api-factory/.env`:

```env
# Environment
ENVIRONMENT=production
DEBUG=false

# Database (PostgreSQL)
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=ragfactory
POSTGRES_PASSWORD=<strong-password>
POSTGRES_DB=ragfactory

# MinIO/S3
STORAGE_BACKEND=minio
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=<strong-password>
MINIO_SECURE=false  # true if using SSL

# LLM Provider
LLM_PROVIDER=gemini
GOOGLE_API_KEY=<your-gemini-api-key>
LLM_MODEL=gemini-2.5-flash

# Security
SECRET_KEY=<generate-secure-random-key>
API_KEY_SECRET=<generate-another-secure-key>

# CORS (adjust to your frontend domain)
CORS_ORIGINS=["https://yourdomain.com"]

# Rate Limiting
RATE_LIMIT_ENABLED=true
RATE_LIMIT_PER_MINUTE=60
```

**Generate secure keys**:
```bash
# Generate SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(32))"

# Generate API_KEY_SECRET
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

### 4. Setup Python Virtual Environment

```bash
cd /opt/rag-api-factory

# Create venv dengan Python 3.11
python3.11 -m venv venv

# Activate venv
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip setuptools wheel

# Install dependencies
pip install -r requirements.txt

# Verify installation
pip list | grep -E "fastapi|sqlalchemy|uvicorn"
```

### 5. Start Docker Services

```bash
cd /opt/rag-api-factory/infrastructure/docker

# Start services
docker compose up -d

# Verify services
docker compose ps

# Check logs
docker compose logs
```

### 6. Run Database Migrations

```bash
cd /opt/rag-api-factory
source venv/bin/activate

# Run migrations
alembic upgrade head

# Verify
alembic current
```

### 7. Test Backend Locally

```bash
# Test run
uvicorn app.main:app --host 127.0.0.1 --port 8000

# In another terminal, test
curl http://127.0.0.1:8000/health

# If OK, stop test run (Ctrl+C)
```

### 8. Setup Systemd Service

Create `/etc/systemd/system/rag-api-factory.service`:

```ini
[Unit]
Description=RAG API Factory Backend
After=network.target docker.service
Requires=docker.service

[Service]
Type=simple
User=<your-user>
Group=<your-group>
WorkingDirectory=/opt/rag-api-factory
Environment="PATH=/opt/rag-api-factory/venv/bin"
EnvironmentFile=/opt/rag-api-factory/.env
ExecStart=/opt/rag-api-factory/venv/bin/uvicorn app.main:app \
    --host 127.0.0.1 \
    --port 8000 \
    --workers 4 \
    --log-level info

Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**Enable dan start service**:

```bash
# Replace <your-user> and <your-group>
sudo sed -i "s/<your-user>/$USER/g" /etc/systemd/system/rag-api-factory.service
sudo sed -i "s/<your-group>/$USER/g" /etc/systemd/system/rag-api-factory.service

# Reload systemd
sudo systemctl daemon-reload

# Enable service
sudo systemctl enable rag-api-factory

# Start service
sudo systemctl start rag-api-factory

# Check status
sudo systemctl status rag-api-factory

# View logs
sudo journalctl -u rag-api-factory -f
```

### 9. Setup Celery Worker (Optional)

Create `/etc/systemd/system/rag-celery.service`:

```ini
[Unit]
Description=RAG API Factory Celery Worker
After=network.target rag-api-factory.service

[Service]
Type=simple
User=<your-user>
Group=<your-group>
WorkingDirectory=/opt/rag-api-factory
Environment="PATH=/opt/rag-api-factory/venv/bin"
EnvironmentFile=/opt/rag-api-factory/.env
ExecStart=/opt/rag-api-factory/venv/bin/celery -A app.core.celery worker \
    --loglevel=info \
    --concurrency=2

Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
# Update user/group
sudo sed -i "s/<your-user>/$USER/g" /etc/systemd/system/rag-celery.service
sudo sed -i "s/<your-group>/$USER/g" /etc/systemd/system/rag-celery.service

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable rag-celery
sudo systemctl start rag-celery
sudo systemctl status rag-celery
```

### 10. Configure Nginx

Create `/etc/nginx/sites-available/rag-api-factory`:

```nginx
# Rate limiting
limit_req_zone $binary_remote_addr zone=api_limit:10m rate=10r/s;

upstream rag_backend {
    server 127.0.0.1:8000;
    keepalive 32;
}

server {
    listen 80;
    server_name api.yourdomain.com;  # Replace with your domain

    # Client body size (for document uploads)
    client_max_body_size 100M;

    # Timeouts
    proxy_connect_timeout 60s;
    proxy_send_timeout 60s;
    proxy_read_timeout 60s;

    # Security headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;

    location / {
        # Rate limiting
        limit_req zone=api_limit burst=20 nodelay;

        # Proxy settings
        proxy_pass http://rag_backend;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Disable buffering for streaming responses
        proxy_buffering off;
    }

    # Health check endpoint (no rate limit)
    location /health {
        proxy_pass http://rag_backend;
        access_log off;
    }
}
```

**Enable site**:

```bash
# Replace domain
sudo sed -i "s/api.yourdomain.com/YOUR_DOMAIN/g" /etc/nginx/sites-available/rag-api-factory

# Enable site
sudo ln -s /etc/nginx/sites-available/rag-api-factory /etc/nginx/sites-enabled/

# Test configuration
sudo nginx -t

# Reload nginx
sudo systemctl reload nginx
```

### 11. Setup SSL with Let's Encrypt

```bash
# Obtain certificate
sudo certbot --nginx -d api.yourdomain.com

# Test auto-renewal
sudo certbot renew --dry-run

# Certificate will auto-renew via cron
```

### 12. Configure Firewall

```bash
# Allow SSH
sudo ufw allow 22/tcp

# Allow HTTP/HTTPS
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp

# Enable firewall
sudo ufw --force enable

# Check status
sudo ufw status
```

## 🔒 Security Best Practices

### 1. Database Security

```bash
# Change default passwords
# Edit .env and docker-compose.yml

# Restrict PostgreSQL to localhost only
# In docker-compose.yml:
ports:
  - "127.0.0.1:5432:5432"
```

### 2. MinIO Security

```bash
# Change default credentials
# Edit .env:
MINIO_ACCESS_KEY=<strong-random-key>
MINIO_SECRET_KEY=<strong-random-secret>

# Restrict MinIO to localhost
# In docker-compose.yml:
ports:
  - "127.0.0.1:9000:9000"
```

### 3. API Security

```env
# Enable rate limiting
RATE_LIMIT_ENABLED=true
RATE_LIMIT_PER_MINUTE=60

# Strong secrets
SECRET_KEY=<64-char-random-string>
API_KEY_SECRET=<64-char-random-string>

# Disable debug
DEBUG=false
```

### 4. Keep System Updated

```bash
# Setup unattended upgrades
sudo apt install unattended-upgrades
sudo dpkg-reconfigure -plow unattended-upgrades
```

## 📊 Monitoring & Maintenance

### Check Service Status

```bash
# Backend API
sudo systemctl status rag-api-factory

# Celery worker
sudo systemctl status rag-celery

# Docker services
cd /opt/rag-api-factory/infrastructure/docker
docker compose ps

# Nginx
sudo systemctl status nginx
```

### View Logs

```bash
# Backend logs
sudo journalctl -u rag-api-factory -f

# Celery logs
sudo journalctl -u rag-celery -f

# Nginx access logs
sudo tail -f /var/log/nginx/access.log

# Nginx error logs
sudo tail -f /var/log/nginx/error.log

# Docker services
docker compose logs -f
```

### Backup Database

```bash
# Create backup directory
mkdir -p /opt/backups

# Backup PostgreSQL
docker exec -t rag-postgres pg_dump -U ragfactory ragfactory > \
    /opt/backups/ragfactory_$(date +%Y%m%d_%H%M%S).sql

# Compress backup
gzip /opt/backups/ragfactory_*.sql

# Setup automated backups (cron)
crontab -e
# Add: 0 2 * * * /opt/rag-api-factory/scripts/backup.sh
```

### Update Application

```bash
# Pull latest code
cd /opt/rag-api-factory
git pull

# Activate venv
source venv/bin/activate

# Update dependencies
pip install --upgrade -r requirements.txt

# Run migrations
alembic upgrade head

# Restart services
sudo systemctl restart rag-api-factory
sudo systemctl restart rag-celery
```

## 🚨 Troubleshooting

### Service Won't Start

```bash
# Check logs
sudo journalctl -u rag-api-factory -n 50

# Check Python path
which python
source venv/bin/activate && which python

# Test manually
cd /opt/rag-api-factory
source venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Database Connection Issues

```bash
# Check PostgreSQL is running
docker compose ps

# Check connection
docker exec -it rag-postgres psql -U ragfactory

# Check migrations
source venv/bin/activate
alembic current
alembic upgrade head
```

### High Memory Usage

```bash
# Check memory
free -h
docker stats

# Reduce Uvicorn workers in systemd service
# Change --workers 4 to --workers 2

# Restart service
sudo systemctl restart rag-api-factory
```

## 📚 Additional Resources

- [Setup Guide](SETUP.md) - Local development setup
- [Migration Guide](MIGRATION_GUIDE.md) - Migration from old version
- [API Documentation](http://api.yourdomain.com/docs) - After deployment

---

**Need Help?** Create an issue on GitHub repository.
