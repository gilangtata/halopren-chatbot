# System Requirements - RAG API Factory

Daftar lengkap kebutuhan sistem untuk development dan production deployment.

## 📋 Production VPS Requirements

### Hardware Minimum
- **OS**: Ubuntu 22.04 LTS atau 24.04 LTS (64-bit)
- **RAM**: 4GB minimum, 8GB recommended
- **CPU**: 2 vCPU minimum, 4 vCPU recommended
- **Disk**: 50GB minimum (SSD recommended untuk performance)
- **Network**: Public IP address dengan domain/subdomain

### Software Stack

#### 1. Python
**Versi yang Didukung:**
- ✅ Python 3.11 (Recommended untuk stability)
- ✅ Python 3.12 (Recommended untuk stability)
- ✅ Python 3.13 (Supported, latest features)

**Instalasi Ubuntu 22.04/24.04:**
```bash
# Python 3.11 (Recommended)
sudo apt install -y python3.11 python3.11-venv python3.11-dev

# Python 3.12
sudo apt install -y python3.12 python3.12-venv python3.12-dev

# Python 3.13 (Ubuntu 24.04+)
sudo apt install -y python3.13 python3.13-venv python3.13-dev
```

**Verifikasi:**
```bash
python3.11 --version  # Harus: Python 3.11.x
python3.12 --version  # Harus: Python 3.12.x
python3.13 --version  # Harus: Python 3.13.x
```

#### 2. Build Tools
```bash
sudo apt install -y build-essential pkg-config libpq-dev
```

**Package yang dibutuhkan:**
- `build-essential` - GCC compiler untuk compile extension modules
- `pkg-config` - Helper untuk compile/linking libraries
- `libpq-dev` - PostgreSQL development headers (untuk psycopg2)

#### 3. Docker & Docker Compose
```bash
# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# Install Docker Compose Plugin
sudo apt install -y docker-compose-plugin

# Verifikasi
docker --version          # Harus: Docker version 24.0+
docker compose version    # Harus: Docker Compose version v2.20+
```

#### 4. Nginx (Reverse Proxy)
```bash
sudo apt install -y nginx

# Verifikasi
nginx -v  # Harus: nginx version 1.18+
```

#### 5. SSL/TLS (Let's Encrypt)
```bash
sudo apt install -y certbot python3-certbot-nginx

# Verifikasi
certbot --version  # Harus: certbot 1.21+
```

#### 6. Supervisor (Optional - Process Management)
```bash
sudo apt install -y supervisor

# Verifikasi
supervisorctl version  # Harus: 4.0+
```

## 🖥️ Development Environment Requirements

### Minimum Requirements
- **OS**: Ubuntu 20.04+, macOS 12+, Windows 10/11 dengan WSL2
- **RAM**: 4GB minimum
- **CPU**: 2 cores minimum
- **Disk**: 20GB free space

### Software Requirements

#### 1. Python
- Python 3.11, 3.12, atau 3.13
- pip (included dengan Python)
- venv module (included dengan Python)

#### 2. Docker Desktop
- Docker Desktop 4.20+ (Windows/macOS)
- Docker Engine 24.0+ (Linux)

#### 3. Git
```bash
sudo apt install -y git
git --version  # Harus: git version 2.25+
```

#### 4. Text Editor / IDE
- VS Code (Recommended)
- PyCharm
- Vim/Neovim
- Atau editor pilihan Anda

## 📦 Python Dependencies

Semua Python dependencies ada di `requirements.txt`:

### Core Dependencies
- `fastapi==0.115.0` - Web framework
- `uvicorn[standard]==0.32.0` - ASGI server
- `sqlalchemy==2.0.35` - ORM
- `alembic==1.13.3` - Database migrations
- `celery==5.4.0` - Task queue
- `pydantic==2.9.2` - Data validation

### LLM Providers
- `google-generativeai==0.8.3` - Google Gemini
- `openai==1.54.5` - OpenAI
- `anthropic==0.39.0` - Anthropic Claude

### Vector & Document Processing
- `pgvector==0.3.5` - Vector database
- `sentence-transformers==3.2.1` - Embeddings
- `pdfplumber==0.11.4` - PDF processing
- `tiktoken==0.8.0` - Token counting

### Storage
- `minio==7.2.9` - Object storage client
- `boto3==1.35.40` - AWS S3 client

## 🔧 System Configurations

### 1. File Descriptors (Production)
```bash
# Edit /etc/security/limits.conf
sudo nano /etc/security/limits.conf

# Add:
* soft nofile 65535
* hard nofile 65535
```

### 2. Network Settings
```bash
# Edit /etc/sysctl.conf
sudo nano /etc/sysctl.conf

# Add untuk high-traffic:
net.core.somaxconn = 1024
net.ipv4.tcp_max_syn_backlog = 2048
```

### 3. PostgreSQL Settings (Docker)
Konfigurasi di `infrastructure/docker/docker-compose.yml`:
- Max Connections: 100
- Shared Buffers: 256MB (adjust sesuai RAM)
- Work Mem: 4MB

### 4. MinIO Storage
- Default Bucket: Dibuat otomatis saat startup
- Disk Space: Minimum 20GB untuk document storage

## 🌐 Network & Firewall

### Port Requirements

**Production:**
- `22` - SSH (management)
- `80` - HTTP (redirect to HTTPS)
- `443` - HTTPS (public API)

**Development:**
- `8000` - FastAPI backend
- `5432` - PostgreSQL (localhost only)
- `9000` - MinIO API (localhost only)
- `9001` - MinIO Console (localhost only)

### Firewall Configuration
```bash
# Production
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

## 📊 Resource Planning

### Small Deployment (< 1000 users)
- **VPS**: 4GB RAM, 2 vCPU
- **Uvicorn Workers**: 2
- **Celery Workers**: 2
- **Storage**: 50GB

### Medium Deployment (1000-10000 users)
- **VPS**: 8GB RAM, 4 vCPU
- **Uvicorn Workers**: 4
- **Celery Workers**: 4
- **Storage**: 200GB

### Large Deployment (10000+ users)
- **VPS**: 16GB RAM, 8 vCPU
- **Uvicorn Workers**: 8
- **Celery Workers**: 6
- **Storage**: 500GB+
- Consider horizontal scaling dengan load balancer

## ✅ Pre-Deployment Checklist

### System Check
- [ ] OS updated: `sudo apt update && sudo apt upgrade`
- [ ] Python 3.11/3.12/3.13 installed
- [ ] Docker & Docker Compose installed
- [ ] Nginx installed
- [ ] SSL certificate obtained
- [ ] Firewall configured

### Application Check
- [ ] Repository cloned
- [ ] `.env` configured dengan production values
- [ ] Virtual environment created
- [ ] Dependencies installed
- [ ] Docker services running
- [ ] Database migrations completed
- [ ] Systemd services configured
- [ ] Nginx reverse proxy configured

### Security Check
- [ ] Strong SECRET_KEY generated
- [ ] API_KEY_SECRET generated
- [ ] Database password changed from default
- [ ] MinIO credentials changed from default
- [ ] DEBUG=false in production
- [ ] CORS origins configured correctly
- [ ] Rate limiting enabled
- [ ] SSL/TLS enabled

## 🔍 Verification Commands

### System Verification
```bash
# Python version
python3 --version

# Docker version
docker --version
docker compose version

# Nginx version
nginx -v

# Available memory
free -h

# Disk space
df -h

# CPU info
lscpu | grep "CPU(s)"
```

### Application Verification
```bash
# Backend service
sudo systemctl status rag-api-factory

# Docker services
docker compose ps

# Database connection
docker exec rag-factory-db pg_isready -U ragfactory

# MinIO health
curl http://localhost:9000/minio/health/live

# API health
curl https://api.yourdomain.com/health
```

## 📚 Related Documentation

- [DEPLOYMENT.md](DEPLOYMENT.md) - Step-by-step deployment guide
- [SETUP.md](SETUP.md) - Local development setup
- [README.md](README.md) - Project overview
- [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md) - Migration guide

## 🆘 Support

Jika ada masalah dengan system requirements:
1. Periksa versi software dengan verification commands di atas
2. Cek logs: `sudo journalctl -u rag-api-factory -n 50`
3. Buka issue di repository dengan detail system info

---

**Last Updated:** 2025-01-14
**Compatible with:** RAG API Factory v1.0.0+
