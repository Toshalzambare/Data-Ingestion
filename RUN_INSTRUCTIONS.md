# 🚀 Data Ingestion System - Complete Setup & Run Instructions

## 📋 Table of Contents
1. [System Requirements](#system-requirements)
2. [Quick Start](#quick-start)
3. [Detailed Setup Instructions](#detailed-setup-instructions)
4. [Running the Application](#running-the-application)
5. [Docker Deployment](#docker-deployment)
6. [Production Deployment](#production-deployment)
7. [Troubleshooting](#troubleshooting)
8. [Common Commands Reference](#common-commands-reference)

---

## 🖥️ System Requirements

### Minimum Requirements
- **OS**: Windows 10/11, Ubuntu 20.04+, macOS 11+
- **Python**: 3.10 or higher
- **Node.js**: 18.0 or higher
- **RAM**: 8GB minimum (16GB recommended)
- **Storage**: 20GB free space
- **CPU**: 4 cores minimum

### Required Services
- PostgreSQL 14+
- Redis 7.0+
- MinIO (Object Storage)
- Qdrant (Vector Database)
- Ollama (Local LLM) - Optional

---

## ⚡ Quick Start

### For Development (Windows)
```bash
# Clone the repository
git clone <repository-url>
cd Data-Ingestion_updating

# Backend setup
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# Frontend setup (new terminal)
cd frontend
npm install
npm start
```

### For Docker
```bash
docker-compose up -d
```

---

## 📝 Detailed Setup Instructions

### Step 1: Install Prerequisites

#### Windows
```powershell
# Install Python 3.10+
# Download from https://www.python.org/downloads/

# Install Node.js
# Download from https://nodejs.org/

# Install PostgreSQL
# Download from https://www.postgresql.org/download/windows/

# Install Redis (using WSL or Docker)
wsl --install
# In WSL:
sudo apt update
sudo apt install redis-server
```

#### Linux/Ubuntu
```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Python
sudo apt install python3.10 python3.10-venv python3-pip -y

# Install Node.js
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install nodejs -y

# Install PostgreSQL
sudo apt install postgresql postgresql-contrib -y

# Install Redis
sudo apt install redis-server -y
```

#### macOS
```bash
# Install Homebrew if not installed
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Install dependencies
brew install python@3.10 node postgresql redis
```

### Step 2: Clone Repository
```bash
git clone <repository-url>
cd Data-Ingestion_updating
```

### Step 3: Configure Environment Variables

Create `.env` file in the backend directory:
```bash
cd backend
```

Create `.env` file with:
```env
# Database Configuration
DATABASE_URL=postgresql://postgres:password@localhost/data_ingestion
POSTGRES_USER=postgres
POSTGRES_PASSWORD=password
POSTGRES_DB=data_ingestion

# Redis Configuration
REDIS_URL=redis://localhost:6379
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0

# Security Keys
SECRET_KEY=your-secret-key-change-this-in-production
JWT_SECRET_KEY=your-jwt-secret-key-change-this

# MinIO Configuration
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET_NAME=data-ingestion

# Qdrant Configuration
QDRANT_HOST=localhost
QDRANT_PORT=6333
QDRANT_COLLECTION=documents

# Google OAuth (Optional)
GOOGLE_CLIENT_ID=your-google-client-id
GOOGLE_CLIENT_SECRET=your-google-client-secret

# Microsoft OAuth (Optional)
MICROSOFT_CLIENT_ID=your-microsoft-client-id
MICROSOFT_CLIENT_SECRET=your-microsoft-client-secret

# LLM Configuration
GOOGLE_API_KEY=your-google-api-key
OLLAMA_BASE_URL=http://localhost:11434

# Application Settings
FRONTEND_URL=http://localhost:3000
BACKEND_URL=http://localhost:8000
ENVIRONMENT=development
```

### Step 4: Setup Database

#### Create PostgreSQL Database
```sql
# Connect to PostgreSQL
psql -U postgres

# Create database
CREATE DATABASE data_ingestion;

# Create user (optional)
CREATE USER app_user WITH PASSWORD 'secure_password';
GRANT ALL PRIVILEGES ON DATABASE data_ingestion TO app_user;

# Exit
\q
```

### Step 5: Install Python Dependencies
```bash
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
.\venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run database migrations
alembic upgrade head
```

### Step 6: Install Frontend Dependencies
```bash
cd ../frontend
npm install
```

### Step 7: Start External Services

#### Start PostgreSQL
```bash
# Windows (if installed as service)
# Already running

# Linux
sudo systemctl start postgresql

# macOS
brew services start postgresql
```

#### Start Redis
```bash
# Windows (WSL)
redis-server

# Linux
sudo systemctl start redis

# macOS
brew services start redis
```

#### Start MinIO
```bash
# Download MinIO
# Windows: https://min.io/download#/windows
# Linux/macOS: 
wget https://dl.min.io/server/minio/release/linux-amd64/minio
chmod +x minio

# Run MinIO
./minio server ./data --console-address ":9001"
# Access at http://localhost:9000 (API) and http://localhost:9001 (Console)
```

#### Start Qdrant
```bash
# Using Docker (recommended)
docker run -p 6333:6333 -v ./qdrant_storage:/qdrant/storage qdrant/qdrant

# Or download binary from https://github.com/qdrant/qdrant/releases
```

#### Start Ollama (Optional - for local LLM)
```bash
# Download from https://ollama.ai/download
# After installation:
ollama serve
ollama pull llama2  # or your preferred model
```

---

## 🎮 Running the Application

### Development Mode

#### Terminal 1: Backend API Server
```bash
cd backend
.\venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/macOS
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

#### Terminal 2: Celery Worker
```bash
cd backend
.\venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/macOS
celery -A celery_worker worker --loglevel=info --concurrency=4
```

#### Terminal 3: Celery Beat (Scheduled Tasks)
```bash
cd backend
.\venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/macOS
celery -A celery_worker beat --loglevel=info
```

#### Terminal 4: Frontend Development Server
```bash
cd frontend
npm start
```

### Access Points
- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Documentation**: http://localhost:8000/docs
- **MinIO Console**: http://localhost:9001
- **Qdrant Dashboard**: http://localhost:6333/dashboard

---

## 🐳 Docker Deployment

### Using Docker Compose (Recommended)

1. **Ensure Docker is installed**:
```bash
docker --version
docker-compose --version
```

2. **Build and start all services**:
```bash
# Development
docker-compose up -d

# Production
docker-compose -f docker-compose.prod.yml up -d
```

3. **Check services status**:
```bash
docker-compose ps
```

4. **View logs**:
```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f backend
```

5. **Stop services**:
```bash
docker-compose down

# With volume cleanup
docker-compose down -v
```

### Docker Commands Reference
```bash
# Build images
docker-compose build

# Start in background
docker-compose up -d

# Stop services
docker-compose stop

# Restart services
docker-compose restart

# Remove containers
docker-compose down

# View running containers
docker ps

# Enter container shell
docker exec -it data-ingestion-backend bash

# Check logs
docker logs data-ingestion-backend -f
```

---

## 🏭 Production Deployment

### Prerequisites for Production
1. **Domain name with SSL certificate**
2. **Production database (PostgreSQL)**
3. **Redis instance**
4. **Object storage (MinIO or S3)**
5. **Vector database (Qdrant)**
6. **Reverse proxy (Nginx)**

### Step 1: Server Setup
```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install required packages
sudo apt install nginx certbot python3-certbot-nginx git -y

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose
```

### Step 2: Configure Nginx
Create `/etc/nginx/sites-available/data-ingestion`:
```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://localhost:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_cache_bypass $http_upgrade;
    }

    location /api {
        proxy_pass http://localhost:8000;
        proxy_http_version 1.1;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /ws {
        proxy_pass http://localhost:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```

Enable site:
```bash
sudo ln -s /etc/nginx/sites-available/data-ingestion /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### Step 3: SSL Setup
```bash
sudo certbot --nginx -d your-domain.com
```

### Step 4: Production Environment Variables
Create `.env.production`:
```env
# Use production values for all variables
DATABASE_URL=postgresql://user:password@db-host/db-name
REDIS_URL=redis://redis-host:6379
SECRET_KEY=<generate-secure-key>
JWT_SECRET_KEY=<generate-secure-key>
ENVIRONMENT=production
```

### Step 5: Deploy with Docker
```bash
# Clone repository
git clone <repository-url> /opt/data-ingestion
cd /opt/data-ingestion

# Copy production env
cp .env.production backend/.env

# Start services
docker-compose -f docker-compose.prod.yml up -d

# Run migrations
docker-compose exec backend alembic upgrade head
```

### Step 6: Setup Monitoring
```bash
# Install monitoring stack
docker-compose -f docker-compose.monitoring.yml up -d
```

### Step 7: Configure Backups
```bash
# Create backup script
cat > /opt/backup.sh << 'EOF'
#!/bin/bash
# Database backup
docker-compose exec -T postgres pg_dump -U postgres data_ingestion > /backups/db_$(date +%Y%m%d).sql

# MinIO backup
docker-compose exec -T minio mc mirror minio/data-ingestion /backups/minio_$(date +%Y%m%d)
EOF

chmod +x /opt/backup.sh

# Add to crontab
crontab -e
# Add: 0 2 * * * /opt/backup.sh
```

---

## 🔧 Troubleshooting

### Common Issues and Solutions

#### 1. Database Connection Error
```bash
# Check PostgreSQL is running
sudo systemctl status postgresql

# Check connection
psql -U postgres -h localhost

# Fix: Update DATABASE_URL in .env
```

#### 2. Redis Connection Error
```bash
# Check Redis is running
redis-cli ping

# Fix: Start Redis
redis-server
```

#### 3. Port Already in Use
```bash
# Find process using port
# Windows:
netstat -ano | findstr :8000
# Linux/macOS:
lsof -i :8000

# Kill process
# Windows:
taskkill /PID <pid> /F
# Linux/macOS:
kill -9 <pid>
```

#### 4. Module Import Errors
```bash
# Ensure virtual environment is activated
# Reinstall requirements
pip install -r requirements.txt --upgrade
```

#### 5. Frontend Build Errors
```bash
# Clear npm cache
npm cache clean --force

# Remove node_modules and reinstall
rm -rf node_modules package-lock.json
npm install
```

#### 6. Celery Not Processing Tasks
```bash
# Check Celery worker is running
celery -A celery_worker status

# Restart Celery
celery -A celery_worker worker --loglevel=info --concurrency=4
```

#### 7. MinIO Access Error
```bash
# Check MinIO is running
curl http://localhost:9000/minio/health/live

# Create bucket if missing
mc alias set local http://localhost:9000 minioadmin minioadmin
mc mb local/data-ingestion
```

---

## 📚 Common Commands Reference

### Backend Commands
```bash
# Start API server
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# Run migrations
alembic upgrade head

# Create new migration
alembic revision --autogenerate -m "description"

# Rollback migration
alembic downgrade -1

# Start Celery worker
celery -A celery_worker worker --loglevel=info --concurrency=4

# Start Celery beat
celery -A celery_worker beat --loglevel=info

# Run tests
pytest

# Format code
black .

# Lint code
flake8
```

### Frontend Commands
```bash
# Install dependencies
npm install

# Start development server
npm start

# Build for production
npm run build

# Run tests
npm test

# Lint code
npm run lint

# Format code
npm run format
```

### Database Commands
```bash
# Connect to PostgreSQL
psql -U postgres -d data_ingestion

# Backup database
pg_dump -U postgres data_ingestion > backup.sql

# Restore database
psql -U postgres data_ingestion < backup.sql

# Check database size
SELECT pg_database_size('data_ingestion');
```

### Docker Commands
```bash
# View all containers
docker ps -a

# View logs
docker logs <container-name> -f

# Enter container
docker exec -it <container-name> bash

# Clean up unused resources
docker system prune -a

# Check resource usage
docker stats
```

### Service Health Checks
```bash
# Backend health
curl http://localhost:8000/health

# Frontend health
curl http://localhost:3000

# PostgreSQL health
pg_isready -h localhost -p 5432

# Redis health
redis-cli ping

# MinIO health
curl http://localhost:9000/minio/health/live

# Qdrant health
curl http://localhost:6333/
```

---

## 🔒 Security Checklist

- [ ] Change all default passwords
- [ ] Generate secure SECRET_KEY and JWT_SECRET_KEY
- [ ] Enable HTTPS in production
- [ ] Configure firewall rules
- [ ] Set up regular backups
- [ ] Enable monitoring and alerts
- [ ] Configure rate limiting
- [ ] Set up log rotation
- [ ] Regular security updates
- [ ] Use environment-specific configurations

---

## 📞 Support

For issues or questions:
1. Check the troubleshooting section
2. Review logs: `docker-compose logs`
3. Check system architecture: `SYSTEM_ARCHITECTURE.md`
4. Review API docs: http://localhost:8000/docs

---

## 📝 Notes

- Always use virtual environments for Python
- Keep `.env` files secure and never commit to git
- Regular backups are essential for production
- Monitor system resources and scale as needed
- Keep dependencies updated for security

---

**Last Updated**: 2025-09-06
**Version**: 1.0.0