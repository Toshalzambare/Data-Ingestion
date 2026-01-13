# RAG Knowledge Hub - Deployment Guide

## Directory Structure

```
/opt/rag-knowledge-hub/           # Standard production path (Linux)
C:\Apps\rag-knowledge-hub\        # Standard production path (Windows)
├── docker-compose.yml            # Main compose file
├── .env                          # Environment config (copy from env/)
├── env/
│   ├── development.env           # Dev config template
│   └── production.env            # Prod config template
├── data/                         # Persistent data (auto-created)
│   ├── postgres/
│   ├── redis/
│   ├── minio/
│   └── qdrant/
├── logs/                         # Application logs
├── nginx/
│   └── nginx.conf                # Nginx configuration
└── ssl/                          # SSL certificates (production)
    ├── cert.pem
    └── key.pem
```

---

## Quick Start

### 1. Clone and Setup

```bash
# Clone repository
git clone <your-repo-url> rag-knowledge-hub
cd rag-knowledge-hub

# Create deployment directory
mkdir -p deploy/env data/{postgres,redis,minio,qdrant} logs ssl
```

### 2. Configure Environment

```bash
# For Development
cp deploy/env/development.env .env

# For Production
cp deploy/env/production.env .env
# Then edit .env with your actual secrets and domain
```

### 3. Run

```bash
# Development (with hot reload, exposed ports)
docker-compose --profile dev up -d

# Production (optimized, nginx reverse proxy)
docker-compose --profile prod up -d
```

---

## Development Setup

### Prerequisites
- Docker & Docker Compose
- 8GB RAM minimum
- Ports: 3000, 8000, 5432, 6379, 9000, 9001, 6333

### Steps

1. **Copy development config:**
   ```bash
   cp deploy/env/development.env .env
   ```

2. **Start services:**
   ```bash
   docker-compose --profile dev up -d
   ```

3. **Initialize database:**
   ```bash
   docker-compose exec backend alembic upgrade head
   ```

4. **Access:**
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - API Docs: http://localhost:8000/docs
   - MinIO Console: http://localhost:9001
   - Qdrant Dashboard: http://localhost:6333/dashboard

### Development Commands

```bash
# View logs
docker-compose logs -f backend

# Restart backend after code changes
docker-compose restart backend

# Run database migrations
docker-compose exec backend alembic upgrade head

# Create new migration
docker-compose exec backend alembic revision --autogenerate -m "description"

# Access backend shell
docker-compose exec backend bash

# Stop all services
docker-compose --profile dev down
```

---

## Production Setup

### Prerequisites
- Linux server (Ubuntu 22.04 recommended)
- Docker & Docker Compose
- Domain name with DNS configured
- SSL certificate (Let's Encrypt or commercial)
- 16GB RAM recommended
- Ports: 80, 443 (only nginx exposed)

### Steps

1. **Setup directory:**
   ```bash
   sudo mkdir -p /opt/rag-knowledge-hub
   cd /opt/rag-knowledge-hub
   git clone <your-repo-url> .
   ```

2. **Copy and edit production config:**
   ```bash
   cp deploy/env/production.env .env
   nano .env  # Edit with your actual values
   ```

3. **Setup SSL certificates:**
   ```bash
   # Option A: Let's Encrypt (recommended)
   sudo apt install certbot
   sudo certbot certonly --standalone -d yourdomain.com -d api.yourdomain.com
   sudo cp /etc/letsencrypt/live/yourdomain.com/fullchain.pem ssl/cert.pem
   sudo cp /etc/letsencrypt/live/yourdomain.com/privkey.pem ssl/key.pem

   # Option B: Self-signed (testing only)
   openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
     -keyout ssl/key.pem -out ssl/cert.pem
   ```

4. **Start services:**
   ```bash
   docker-compose --profile prod up -d
   ```

5. **Initialize database:**
   ```bash
   docker-compose exec backend alembic upgrade head
   ```

6. **Verify:**
   ```bash
   # Check all services are healthy
   docker-compose ps

   # Check logs
   docker-compose logs -f
   ```

### Production Commands

```bash
# Update application
git pull
docker-compose --profile prod build
docker-compose --profile prod up -d

# View logs
docker-compose logs -f --tail=100

# Backup database
docker-compose exec postgres pg_dump -U postgres data_ingestion > backup.sql

# Restore database
docker-compose exec -T postgres psql -U postgres data_ingestion < backup.sql

# Scale workers
docker-compose --profile prod up -d --scale celery_worker=4

# Stop all services
docker-compose --profile prod down

# Stop and remove volumes (WARNING: deletes all data)
docker-compose --profile prod down -v
```

---

## Configuration Reference

### Required Secrets (must change in production)

| Variable | Description | How to Generate |
|----------|-------------|-----------------|
| `POSTGRES_PASSWORD` | Database password | `openssl rand -base64 32` |
| `REDIS_PASSWORD` | Redis password | `openssl rand -base64 32` |
| `MINIO_ACCESS_KEY` | MinIO access key | `openssl rand -base64 16` |
| `MINIO_SECRET_KEY` | MinIO secret key | `openssl rand -base64 32` |
| `JWT_SECRET_KEY` | JWT signing key | `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `ENCRYPTION_KEY` | Fernet encryption key | `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `SESSION_SECRET_KEY` | Session signing key | `python -c "import secrets; print(secrets.token_urlsafe(32))"` |

### OAuth Setup

**Google OAuth:**
1. Go to https://console.cloud.google.com/apis/credentials
2. Create OAuth 2.0 Client ID
3. Add authorized redirect URIs:
   - `https://yourdomain.com/auth/google/callback`
   - `https://yourdomain.com/auth/connectors/callback`
4. Copy Client ID and Secret to `.env`

**Microsoft OAuth:**
1. Go to https://portal.azure.com/#blade/Microsoft_AAD_RegisteredApps
2. Register new application
3. Add redirect URI: `https://yourdomain.com/auth/microsoft/callback`
4. Copy Application ID and Secret to `.env`

---

## Troubleshooting

### Common Issues

**Services won't start:**
```bash
# Check for port conflicts
sudo lsof -i :5432  # postgres
sudo lsof -i :6379  # redis

# Check Docker logs
docker-compose logs postgres
docker-compose logs backend
```

**Database connection errors:**
```bash
# Verify postgres is healthy
docker-compose exec postgres pg_isready

# Check connection string
docker-compose exec backend python -c "from config import settings; print(settings.database_url)"
```

**Permission errors on volumes:**
```bash
sudo chown -R 1000:1000 data/
```

**Out of memory:**
```bash
# Check memory usage
docker stats

# Reduce workers in .env
WORKERS=2
CELERY_WORKERS=2
```

### Health Checks

```bash
# Backend health
curl http://localhost:8000/health

# All services status
docker-compose ps
```

---

## Security Checklist (Production)

- [ ] Changed all default passwords
- [ ] SSL certificates installed
- [ ] Firewall configured (only 80/443 open)
- [ ] `.env` file permissions set to 600
- [ ] Regular backups configured
- [ ] Log rotation configured
- [ ] OAuth redirect URIs use HTTPS
- [ ] CORS_ORIGINS set to your domain only
