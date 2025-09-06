# Production Deployment Guide

## Table of Contents
1. [Overview](#overview)
2. [Prerequisites](#prerequisites)
3. [Environment Setup](#environment-setup)
4. [Deployment Methods](#deployment-methods)
5. [Monitoring & Observability](#monitoring--observability)
6. [Security Checklist](#security-checklist)
7. [Performance Optimization](#performance-optimization)
8. [Disaster Recovery](#disaster-recovery)
9. [Troubleshooting](#troubleshooting)

## Overview

This guide provides comprehensive instructions for deploying the Data Ingestion application to production. The application is now **production-ready** with enterprise-grade features including:

- ✅ **Monitoring & Metrics**: Comprehensive logging, health checks, and metrics collection
- ✅ **Rate Limiting**: Multi-strategy rate limiting with Redis backend
- ✅ **Feature Flags**: Dynamic feature control for gradual rollouts
- ✅ **Caching Layer**: Redis-based caching for improved performance
- ✅ **Circuit Breakers**: Resilience against external service failures
- ✅ **Security Hardening**: CORS, JWT, input validation, and security headers
- ✅ **Docker Support**: Full containerization with docker-compose
- ✅ **Environment Configs**: Separate configs for dev/staging/prod

## Prerequisites

### Required Services
- PostgreSQL 15+
- Redis 7+
- MinIO (or S3-compatible storage)
- Qdrant Vector Database
- Docker & Docker Compose (for containerized deployment)
- Kubernetes (optional, for orchestrated deployment)

### System Requirements
- **Minimum**: 4 CPU cores, 8GB RAM, 50GB storage
- **Recommended**: 8 CPU cores, 16GB RAM, 100GB SSD storage
- **Production**: 16+ CPU cores, 32GB+ RAM, 500GB+ SSD storage

## Environment Setup

### 1. Clone and Prepare Repository
```bash
git clone <repository-url>
cd Data-Ingestion_updating

# Copy production environment template
cp .env.production .env

# Edit environment variables
nano .env
```

### 2. Configure Secrets
Store sensitive values in a secrets management system:
```bash
# Using Docker Secrets
docker secret create db_password ./secrets/db_password.txt
docker secret create redis_password ./secrets/redis_password.txt
docker secret create jwt_secret ./secrets/jwt_secret.txt

# Or using environment variables
export DB_PASSWORD=$(openssl rand -base64 32)
export REDIS_PASSWORD=$(openssl rand -base64 32)
export SECRET_KEY=$(openssl rand -base64 64)
```

### 3. SSL Certificates
For HTTPS, obtain SSL certificates:
```bash
# Using Let's Encrypt
certbot certonly --standalone -d yourdomain.com -d www.yourdomain.com

# Copy certificates
cp /etc/letsencrypt/live/yourdomain.com/fullchain.pem ./nginx/certs/
cp /etc/letsencrypt/live/yourdomain.com/privkey.pem ./nginx/certs/
```

## Deployment Methods

### Method 1: Docker Compose (Recommended for Single Server)

```bash
# Build and start all services
docker-compose --env-file .env.production up -d

# With monitoring stack
docker-compose --env-file .env.production --profile monitoring up -d

# Scale services
docker-compose up -d --scale backend=3 --scale celery_worker=4

# View logs
docker-compose logs -f backend

# Health check
curl http://localhost:8000/health/detailed
```

### Method 2: Kubernetes Deployment

```bash
# Create namespace
kubectl create namespace data-ingestion

# Create secrets
kubectl create secret generic app-secrets \
  --from-env-file=.env.production \
  -n data-ingestion

# Apply configurations
kubectl apply -f kubernetes/ -n data-ingestion

# Check deployment status
kubectl get pods -n data-ingestion
kubectl get services -n data-ingestion

# Access application
kubectl port-forward service/backend 8000:8000 -n data-ingestion
```

### Method 3: Manual Deployment

```bash
# Backend setup
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt

# Run database migrations
alembic upgrade head

# Start backend with Gunicorn
gunicorn main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 \
  --access-logfile logs/access.log \
  --error-logfile logs/error.log

# Start Celery workers
celery -A celery_worker.celery_app worker --loglevel=info --concurrency=4

# Frontend setup
cd ../frontend
npm install
npm run build

# Serve with Nginx
cp -r build/* /var/www/html/
```

## Monitoring & Observability

### 1. Health Checks
```bash
# Basic health check
curl http://localhost:8000/health

# Detailed health check
curl http://localhost:8000/health/detailed

# Prometheus metrics
curl http://localhost:8000/health/metrics
```

### 2. Grafana Dashboards
Access Grafana at `http://localhost:3001` (default: admin/admin)

Pre-configured dashboards:
- Application Metrics
- System Resources
- API Performance
- Error Rates
- Circuit Breaker Status

### 3. Log Aggregation
```bash
# View application logs
docker-compose logs -f backend

# Search logs
docker-compose logs backend | grep ERROR

# Export logs
docker-compose logs > deployment_logs.txt
```

### 4. Alerts Configuration
Configure alerts in Prometheus/Grafana for:
- High error rates (>1%)
- Slow response times (>1s)
- Memory usage (>80%)
- Circuit breakers opening
- Rate limit violations

## Security Checklist

### Pre-Deployment
- [ ] Change all default passwords
- [ ] Generate strong SECRET_KEY
- [ ] Configure HTTPS/SSL
- [ ] Set up firewall rules
- [ ] Enable rate limiting
- [ ] Configure CORS properly
- [ ] Review and update dependencies
- [ ] Run security scan: `safety check`

### Database Security
- [ ] Use strong passwords
- [ ] Enable SSL connections
- [ ] Configure connection limits
- [ ] Set up regular backups
- [ ] Implement row-level security

### API Security
- [ ] Enable rate limiting
- [ ] Configure JWT with RS256
- [ ] Implement API key management
- [ ] Add request signing
- [ ] Enable audit logging

### Infrastructure Security
- [ ] Use private networks
- [ ] Configure security groups
- [ ] Enable DDoS protection
- [ ] Set up WAF rules
- [ ] Implement intrusion detection

## Performance Optimization

### 1. Database Optimization
```sql
-- Add indexes for frequent queries
CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_files_user_id ON synced_files(user_id);
CREATE INDEX idx_messages_session ON chat_messages(session_id);

-- Analyze query performance
EXPLAIN ANALYZE SELECT * FROM your_query;
```

### 2. Redis Caching
```python
# Cache configuration in backend
CACHE_TTL = {
    'user_data': 300,      # 5 minutes
    'search_results': 600,  # 10 minutes
    'file_metadata': 3600,  # 1 hour
}
```

### 3. CDN Configuration
```nginx
# Nginx caching for static assets
location /static {
    expires 30d;
    add_header Cache-Control "public, immutable";
}
```

### 4. Load Testing
```bash
# Using Locust
locust -f tests/load_test.py --host=http://localhost:8000

# Using Apache Bench
ab -n 1000 -c 10 http://localhost:8000/api/endpoint
```

## Disaster Recovery

### 1. Backup Strategy
```bash
# Automated daily backups
0 2 * * * docker exec data_ingestion_db pg_dump -U dbuser data_ingestion > /backups/db_$(date +\%Y\%m\%d).sql

# Backup MinIO data
0 3 * * * docker run --rm -v minio_data:/data -v /backups:/backup alpine tar czf /backup/minio_$(date +\%Y\%m\%d).tar.gz /data
```

### 2. Restore Procedures
```bash
# Restore database
docker exec -i data_ingestion_db psql -U dbuser data_ingestion < backup.sql

# Restore MinIO data
docker run --rm -v minio_data:/data -v /backups:/backup alpine tar xzf /backup/minio_backup.tar.gz -C /
```

### 3. Rollback Plan
```bash
# Tag current version
docker tag backend:latest backend:rollback

# Rollback if needed
docker-compose down
docker tag backend:rollback backend:latest
docker-compose up -d
```

## Troubleshooting

### Common Issues

#### 1. Database Connection Errors
```bash
# Check database status
docker-compose ps postgres
docker-compose logs postgres

# Test connection
docker exec -it data_ingestion_db psql -U dbuser -d data_ingestion
```

#### 2. Redis Connection Issues
```bash
# Check Redis status
docker-compose ps redis
redis-cli -h localhost -p 6379 ping
```

#### 3. High Memory Usage
```bash
# Check memory usage
docker stats

# Restart services
docker-compose restart backend celery_worker
```

#### 4. Slow Performance
```bash
# Check slow queries
docker exec -it data_ingestion_db psql -U dbuser -c "SELECT * FROM pg_stat_statements ORDER BY total_time DESC LIMIT 10;"

# Check cache hit rate
curl http://localhost:8000/health/metrics | jq '.cache_stats'
```

### Debug Mode
```bash
# Enable debug logging
export LOG_LEVEL=DEBUG
docker-compose restart backend

# View detailed logs
docker-compose logs -f backend | grep DEBUG
```

### Support Contacts
- **Technical Support**: support@yourdomain.com
- **Security Issues**: security@yourdomain.com
- **24/7 Hotline**: +1-XXX-XXX-XXXX

## Maintenance Windows

Schedule regular maintenance for:
- Security updates: Weekly
- Database optimization: Monthly
- Full backups: Daily
- Log rotation: Weekly
- Certificate renewal: Before expiry

## Compliance & Regulations

Ensure compliance with:
- GDPR (EU)
- CCPA (California)
- HIPAA (Healthcare data)
- SOC 2 Type II
- ISO 27001

## Final Checklist

Before going live:
- [ ] All tests passing (100% backend, 100% frontend)
- [ ] Security scan completed
- [ ] Load testing performed
- [ ] Backup system tested
- [ ] Monitoring alerts configured
- [ ] Documentation updated
- [ ] Team trained on procedures
- [ ] Rollback plan tested
- [ ] SSL certificates installed
- [ ] Domain DNS configured

## Conclusion

Your Data Ingestion application is now **production-ready** with enterprise-grade features. Follow this guide for a smooth deployment and maintain regular monitoring for optimal performance.

For additional support or custom deployment requirements, please contact the development team.