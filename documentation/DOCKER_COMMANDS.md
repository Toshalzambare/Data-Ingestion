# RAG Knowledge Hub - Docker Commands Reference

Quick reference for managing and debugging the RAG Knowledge Hub Docker deployment.

---

## Table of Contents
1. [Service Management](#service-management)
2. [Viewing Logs](#viewing-logs)
3. [PostgreSQL Database](#postgresql-database)
4. [Redis Cache](#redis-cache)
5. [Qdrant Vector Database](#qdrant-vector-database)
6. [MinIO Object Storage](#minio-object-storage)
7. [Backend API](#backend-api)
8. [Celery Workers](#celery-workers)
9. [Nginx & Frontend](#nginx--frontend)
10. [Troubleshooting](#troubleshooting)

---

## Service Management

### Check Status of All Services
```bash
docker compose -f docker-compose.prod.yml ps -a
```

### Start All Services
```bash
docker compose -f docker-compose.prod.yml up -d
```

### Stop All Services
```bash
docker compose -f docker-compose.prod.yml down
```

### Restart a Specific Service
```bash
docker compose -f docker-compose.prod.yml restart <service_name>
# Examples:
docker compose -f docker-compose.prod.yml restart backend
docker compose -f docker-compose.prod.yml restart nginx
docker compose -f docker-compose.prod.yml restart celery_worker
```

### Recreate a Service (picks up new env vars)
```bash
docker compose -f docker-compose.prod.yml up -d --force-recreate <service_name>
# Example:
docker compose -f docker-compose.prod.yml up -d --force-recreate backend
```

### Rebuild and Restart a Service
```bash
docker compose -f docker-compose.prod.yml up -d --build <service_name>
# Example:
docker compose -f docker-compose.prod.yml up -d --build frontend
```

### View Resource Usage
```bash
docker stats
```

---

## Viewing Logs

### View Logs for Any Service
```bash
# Last 50 lines
docker compose -f docker-compose.prod.yml logs <service_name> --tail=50

# Follow logs in real-time
docker compose -f docker-compose.prod.yml logs -f <service_name>

# All logs with timestamps
docker compose -f docker-compose.prod.yml logs -t <service_name>
```

### View All Logs (All Services)
```bash
docker compose -f docker-compose.prod.yml logs -f
```

### Service-Specific Log Commands
```bash
# Backend API logs
docker compose -f docker-compose.prod.yml logs backend --tail=100

# Celery Worker logs
docker compose -f docker-compose.prod.yml logs celery_worker --tail=100

# Celery Beat logs
docker compose -f docker-compose.prod.yml logs celery_beat --tail=50

# Frontend logs
docker compose -f docker-compose.prod.yml logs frontend --tail=50

# Nginx logs
docker compose -f docker-compose.prod.yml logs nginx --tail=50

# PostgreSQL logs
docker compose -f docker-compose.prod.yml logs postgres --tail=50

# Redis logs
docker compose -f docker-compose.prod.yml logs redis --tail=50

# Qdrant logs
docker compose -f docker-compose.prod.yml logs qdrant --tail=50

# MinIO logs
docker compose -f docker-compose.prod.yml logs minio --tail=50
```

---

## PostgreSQL Database

### Connect to PostgreSQL Shell
```bash
docker exec -it rag_postgres psql -U postgres -d data_ingestion
```

### List All Databases
```bash
docker exec rag_postgres psql -U postgres -c "\l"
```

### List All Tables
```bash
docker exec rag_postgres psql -U postgres -d data_ingestion -c "\dt"
```

### Describe a Table Structure
```bash
docker exec rag_postgres psql -U postgres -d data_ingestion -c "\d users"
docker exec rag_postgres psql -U postgres -d data_ingestion -c "\d synced_files"
docker exec rag_postgres psql -U postgres -d data_ingestion -c "\d chat_sessions"
```

### Query Users
```bash
# List all users
docker exec rag_postgres psql -U postgres -d data_ingestion -c "SELECT id, email, username, name, email_verified, created_at FROM users;"

# Count users
docker exec rag_postgres psql -U postgres -d data_ingestion -c "SELECT COUNT(*) FROM users;"

# Verify a user's email manually
docker exec rag_postgres psql -U postgres -d data_ingestion -c "UPDATE users SET email_verified = true WHERE email = 'user@example.com';"
```

### Query Synced Files
```bash
# List recent synced files
docker exec rag_postgres psql -U postgres -d data_ingestion -c "SELECT id, file_name, source_type, user_email, created_at FROM synced_files ORDER BY created_at DESC LIMIT 20;"

# Count files per user
docker exec rag_postgres psql -U postgres -d data_ingestion -c "SELECT user_email, COUNT(*) as file_count FROM synced_files GROUP BY user_email;"
```

### Query Chat Sessions
```bash
# List recent chat sessions
docker exec rag_postgres psql -U postgres -d data_ingestion -c "SELECT id, title, mode, user_email, created_at FROM chat_sessions ORDER BY created_at DESC LIMIT 10;"
```

### Query Connectors (Google Drive, OneDrive)
```bash
docker exec rag_postgres psql -U postgres -d data_ingestion -c "SELECT id, user_id, service_name, sync_status, created_at FROM connectors;"
```

### Backup Database
```bash
docker exec rag_postgres pg_dump -U postgres data_ingestion > backup_$(date +%Y%m%d).sql
```

### Restore Database
```bash
cat backup.sql | docker exec -i rag_postgres psql -U postgres -d data_ingestion
```

---

## Redis Cache

### Connect to Redis CLI
```bash
docker exec -it rag_redis redis-cli -a <REDIS_PASSWORD>
```

### Check Redis Info
```bash
docker exec rag_redis redis-cli -a <REDIS_PASSWORD> INFO
```

### List All Keys
```bash
docker exec rag_redis redis-cli -a <REDIS_PASSWORD> KEYS "*"
```

### Check Memory Usage
```bash
docker exec rag_redis redis-cli -a <REDIS_PASSWORD> INFO memory
```

### Clear All Cache
```bash
docker exec rag_redis redis-cli -a <REDIS_PASSWORD> FLUSHALL
```

### Check Celery Queues
```bash
docker exec rag_redis redis-cli -a <REDIS_PASSWORD> LLEN celery
```

---

## Qdrant Vector Database

### Check Qdrant Health
```bash
curl http://localhost:6333/health
# Or from inside Docker network:
docker exec rag_backend curl -s http://qdrant:6333/health
```

### List Collections
```bash
docker exec rag_backend curl -s http://qdrant:6333/collections | python -m json.tool
```

### Get Collection Info
```bash
docker exec rag_backend curl -s http://qdrant:6333/collections/<collection_name> | python -m json.tool
```

### Count Vectors in Collection
```bash
docker exec rag_backend curl -s http://qdrant:6333/collections/<collection_name> | python -c "import sys,json; print(json.load(sys.stdin)['result']['points_count'])"
```

---

## MinIO Object Storage

### Access MinIO Console
Open in browser: http://localhost:9001 (if port exposed)

### List Buckets
```bash
docker exec rag_minio mc ls local/
```

### Check MinIO Health
```bash
curl http://localhost:9000/minio/health/live
# Or from inside Docker network:
docker exec rag_backend curl -s http://minio:9000/minio/health/live
```

---

## Backend API

### Check Backend Health
```bash
curl http://localhost:8000/health
```

### Test API Endpoint
```bash
# Health check
curl http://localhost:8000/health

# Auth endpoints
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username_or_email": "user@example.com", "password": "password"}'
```

### Access Backend Shell
```bash
docker exec -it rag_backend /bin/bash
```

### Check Backend Environment Variables
```bash
docker exec rag_backend env | grep -E "(POSTGRES|REDIS|MINIO|QDRANT|CORS)"
```

---

## Celery Workers

### Check Celery Worker Status
```bash
docker exec rag_celery_worker celery -A celery_worker.celery_app inspect active
```

### List Registered Tasks
```bash
docker exec rag_celery_worker celery -A celery_worker.celery_app inspect registered
```

### Check Scheduled Tasks (Beat)
```bash
docker compose -f docker-compose.prod.yml logs celery_beat --tail=50
```

### Purge All Pending Tasks
```bash
docker exec rag_celery_worker celery -A celery_worker.celery_app purge -f
```

---

## Nginx & Frontend

### Test Nginx Configuration
```bash
docker exec rag_nginx nginx -t
```

### Reload Nginx Configuration
```bash
docker exec rag_nginx nginx -s reload
```

### Check Nginx Access Logs
```bash
docker exec rag_nginx cat /var/log/nginx/access.log | tail -50
```

### Check Nginx Error Logs
```bash
docker exec rag_nginx cat /var/log/nginx/error.log | tail -50
```

### Test Frontend Health
```bash
curl http://localhost:80/health
```

---

## Troubleshooting

### Check Container Health Status
```bash
docker inspect --format='{{.State.Health.Status}}' <container_name>
# Example:
docker inspect --format='{{.State.Health.Status}}' rag_backend
```

### View Health Check Logs
```bash
docker inspect --format='{{json .State.Health}}' <container_name> | python -m json.tool
```

### Check Container Resource Limits
```bash
docker stats --no-stream
```

### View Container Environment Variables
```bash
docker exec <container_name> env
```

### Access Container Shell
```bash
docker exec -it <container_name> /bin/sh
# Or for containers with bash:
docker exec -it <container_name> /bin/bash
```

### Check Network Connectivity Between Services
```bash
# From backend, ping other services
docker exec rag_backend ping -c 3 postgres
docker exec rag_backend ping -c 3 redis
docker exec rag_backend ping -c 3 qdrant
docker exec rag_backend ping -c 3 minio
```

### Check Port Bindings
```bash
docker compose -f docker-compose.prod.yml ps --format "table {{.Name}}\t{{.Status}}\t{{.Ports}}"
```

### Remove Orphan Containers
```bash
docker compose -f docker-compose.prod.yml down --remove-orphans
```

### Clean Up Docker Resources
```bash
# Remove unused images
docker image prune -f

# Remove unused volumes (CAUTION: may delete data)
docker volume prune -f

# Remove all stopped containers
docker container prune -f

# Full cleanup (CAUTION)
docker system prune -f
```

### View Docker Disk Usage
```bash
docker system df
```

---

## Quick Reference - Service Names

| Service | Container Name | Internal Port | External Port |
|---------|---------------|---------------|---------------|
| PostgreSQL | rag_postgres | 5432 | - |
| Redis | rag_redis | 6379 | - |
| MinIO | rag_minio | 9000, 9001 | - |
| Qdrant | rag_qdrant | 6333, 6334 | - |
| Backend | rag_backend | 8000 | 8000 |
| Celery Worker | rag_celery_worker | - | - |
| Celery Beat | rag_celery_beat | - | - |
| Frontend | rag_frontend | 80 | - |
| Nginx | rag_nginx | 80, 443 | 80, 443 |

---

## Common Issues & Solutions

### 1. CORS Errors
Check CORS_ORIGINS in `.env` file includes your frontend origin:
```bash
CORS_ORIGINS=http://localhost,http://localhost:3000,http://localhost:80,http://localhost:8000
```
Then recreate backend:
```bash
docker compose -f docker-compose.prod.yml up -d --force-recreate backend
```

### 2. Database Connection Issues
```bash
# Check if postgres is healthy
docker compose -f docker-compose.prod.yml ps postgres

# Check postgres logs
docker compose -f docker-compose.prod.yml logs postgres --tail=50
```

### 3. Celery Tasks Not Running
```bash
# Check worker logs
docker compose -f docker-compose.prod.yml logs celery_worker --tail=100

# Check if Redis is accessible
docker exec rag_celery_worker ping -c 3 redis
```

### 4. Frontend Shows Blank Page
```bash
# Check frontend logs
docker compose -f docker-compose.prod.yml logs frontend --tail=50

# Check nginx logs
docker compose -f docker-compose.prod.yml logs nginx --tail=50
```

### 5. Health Check Failures
```bash
# Check detailed health status
docker inspect --format='{{json .State.Health}}' <container_name> | python -m json.tool
```

---

*Generated for RAG Knowledge Hub Docker Deployment*
