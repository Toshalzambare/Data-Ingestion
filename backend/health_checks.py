"""
Health Check Endpoints for Production Monitoring

Provides various health check endpoints for different monitoring needs.
Uses centralized configuration from config.py
"""

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import text
from database import SessionLocal
import redis.asyncio as redis
import psutil
import time
from datetime import datetime
from typing import Dict, Any, List
import asyncio
from minio import Minio
import qdrant_client

# Import centralized configuration
from config import settings

# Try to import metrics_collector (may not be initialized in all environments)
try:
    from monitoring import metrics_collector
    METRICS_AVAILABLE = True
except ImportError:
    METRICS_AVAILABLE = False
    metrics_collector = None

router = APIRouter(prefix="/health", tags=["health"])

# Health check statuses
class HealthStatus:
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"

async def get_db() -> Session:
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

async def check_database_health(db: Session) -> Dict[str, Any]:
    """Check database connectivity and performance"""
    try:
        start_time = time.time()
        # Execute a simple query
        result = db.execute(text("SELECT 1"))
        query_time = time.time() - start_time
        
        # Check connection pool
        connection_count = db.execute(
            text("SELECT count(*) FROM pg_stat_activity")
        ).scalar()
        
        return {
            "status": HealthStatus.HEALTHY,
            "response_time_ms": query_time * 1000,
            "active_connections": connection_count,
            "max_connections": 100,  # This should come from config
            "details": "Database is responsive"
        }
    except Exception as e:
        return {
            "status": HealthStatus.UNHEALTHY,
            "error": str(e),
            "details": "Database connection failed"
        }

async def check_redis_health() -> Dict[str, Any]:
    """Check Redis connectivity and performance"""
    try:
        redis_client = await redis.from_url(settings.redis_url)
        
        start_time = time.time()
        await redis_client.ping()
        ping_time = time.time() - start_time
        
        # Get Redis info
        info = await redis_client.info()
        
        await redis_client.close()
        
        return {
            "status": HealthStatus.HEALTHY,
            "response_time_ms": ping_time * 1000,
            "used_memory_mb": info.get('used_memory', 0) / (1024 * 1024),
            "connected_clients": info.get('connected_clients', 0),
            "details": "Redis is responsive"
        }
    except Exception as e:
        return {
            "status": HealthStatus.UNHEALTHY,
            "error": str(e),
            "details": "Redis connection failed"
        }

async def check_minio_health() -> Dict[str, Any]:
    """Check MinIO object storage health"""
    try:
        minio_client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure
        )
        
        # List buckets to test connectivity
        start_time = time.time()
        buckets = minio_client.list_buckets()
        response_time = time.time() - start_time
        
        return {
            "status": HealthStatus.HEALTHY,
            "response_time_ms": response_time * 1000,
            "bucket_count": len(buckets),
            "details": "MinIO is accessible"
        }
    except Exception as e:
        return {
            "status": HealthStatus.DEGRADED,
            "error": str(e),
            "details": "MinIO connection issues - file uploads may fail"
        }

async def check_qdrant_health() -> Dict[str, Any]:
    """Check Qdrant vector database health"""
    try:
        qdrant = qdrant_client.QdrantClient(url=settings.qdrant_url)

        start_time = time.time()
        collections = qdrant.get_collections()
        response_time = time.time() - start_time

        collection_names = [c.name for c in collections.collections]

        return {
            "status": HealthStatus.HEALTHY,
            "response_time_ms": response_time * 1000,
            "collection_count": len(collections.collections),
            "collections": collection_names,
            "details": "Qdrant is accessible"
        }
    except Exception as e:
        return {
            "status": HealthStatus.UNHEALTHY,
            "error": str(e),
            "details": "Qdrant connection failed - search will not work"
        }

async def check_llm_health() -> Dict[str, Any]:
    """Check LLM provider health by making a test query"""
    try:
        from llm_services import get_llm_response, get_provider

        provider = get_provider()
        provider_name = settings.llm_provider

        start_time = time.time()
        # Make a minimal test query
        response = get_llm_response("Reply with 'OK' only.", is_json=False)
        response_time = time.time() - start_time

        if "Error" in response or not response:
            return {
                "status": HealthStatus.UNHEALTHY,
                "provider": provider_name,
                "error": response,
                "details": "LLM responded with error"
            }

        return {
            "status": HealthStatus.HEALTHY,
            "provider": provider_name,
            "model": settings.get_llm_model(),
            "response_time_ms": response_time * 1000,
            "details": "LLM is responding correctly"
        }
    except Exception as e:
        return {
            "status": HealthStatus.UNHEALTHY,
            "provider": settings.llm_provider,
            "error": str(e),
            "details": "LLM health check failed - chat will not work"
        }

def get_system_health() -> Dict[str, Any]:
    """Get system resource health metrics"""
    cpu_percent = psutil.cpu_percent(interval=1)
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage('/')
    
    # Determine overall system health
    if cpu_percent > 90 or memory.percent > 90 or disk.percent > 95:
        status = HealthStatus.UNHEALTHY
    elif cpu_percent > 75 or memory.percent > 75 or disk.percent > 85:
        status = HealthStatus.DEGRADED
    else:
        status = HealthStatus.HEALTHY
    
    return {
        "status": status,
        "cpu": {
            "percent": cpu_percent,
            "count": psutil.cpu_count()
        },
        "memory": {
            "percent": memory.percent,
            "available_gb": memory.available / (1024**3),
            "total_gb": memory.total / (1024**3)
        },
        "disk": {
            "percent": disk.percent,
            "free_gb": disk.free / (1024**3),
            "total_gb": disk.total / (1024**3)
        },
        "network": {
            "connections": len(psutil.net_connections())
        }
    }

@router.get("/", status_code=status.HTTP_200_OK)
async def health_check():
    """Basic health check endpoint for load balancers"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment
    }

@router.get("/live", status_code=status.HTTP_200_OK)
async def liveness_check():
    """Kubernetes liveness probe endpoint"""
    return {"status": "alive", "timestamp": datetime.utcnow().isoformat()}

@router.get("/ready")
async def readiness_check(db: Session = Depends(get_db)):
    """Kubernetes readiness probe endpoint"""
    # Check if critical services are ready
    db_health = await check_database_health(db)
    redis_health = await check_redis_health()
    
    is_ready = (
        db_health["status"] == HealthStatus.HEALTHY and
        redis_health["status"] == HealthStatus.HEALTHY
    )
    
    if is_ready:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "ready",
                "timestamp": datetime.utcnow().isoformat()
            }
        )
    else:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "not_ready",
                "timestamp": datetime.utcnow().isoformat(),
                "details": {
                    "database": db_health["status"],
                    "redis": redis_health["status"]
                }
            }
        )

@router.get("/detailed")
async def detailed_health_check(db: Session = Depends(get_db)):
    """Comprehensive health check with all service statuses"""
    # Run all health checks concurrently
    results = await asyncio.gather(
        check_database_health(db),
        check_redis_health(),
        check_minio_health(),
        check_qdrant_health(),
        check_llm_health(),
        return_exceptions=True
    )

    # Process results
    db_health = results[0] if not isinstance(results[0], Exception) else {
        "status": HealthStatus.UNHEALTHY,
        "error": str(results[0])
    }
    redis_health = results[1] if not isinstance(results[1], Exception) else {
        "status": HealthStatus.UNHEALTHY,
        "error": str(results[1])
    }
    minio_health = results[2] if not isinstance(results[2], Exception) else {
        "status": HealthStatus.UNHEALTHY,
        "error": str(results[2])
    }
    qdrant_health = results[3] if not isinstance(results[3], Exception) else {
        "status": HealthStatus.UNHEALTHY,
        "error": str(results[3])
    }
    llm_health = results[4] if not isinstance(results[4], Exception) else {
        "status": HealthStatus.UNHEALTHY,
        "error": str(results[4])
    }

    system_health = get_system_health()

    # Determine overall health status - include qdrant and llm as critical
    all_statuses = [
        db_health["status"],
        redis_health["status"],
        qdrant_health["status"],
        llm_health["status"],
        system_health["status"]
    ]

    if HealthStatus.UNHEALTHY in all_statuses:
        overall_status = HealthStatus.UNHEALTHY
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    elif HealthStatus.DEGRADED in all_statuses:
        overall_status = HealthStatus.DEGRADED
        status_code = status.HTTP_200_OK
    else:
        overall_status = HealthStatus.HEALTHY
        status_code = status.HTTP_200_OK

    uptime = 0
    if METRICS_AVAILABLE and metrics_collector:
        uptime = time.time() - metrics_collector.start_time

    return JSONResponse(
        status_code=status_code,
        content={
            "status": overall_status,
            "timestamp": datetime.utcnow().isoformat(),
            "version": settings.app_version,
            "environment": settings.environment,
            "services": {
                "database": db_health,
                "redis": redis_health,
                "minio": minio_health,
                "qdrant": qdrant_health,
                "llm": llm_health
            },
            "system": system_health,
            "uptime_seconds": uptime
        }
    )

@router.get("/metrics")
async def metrics_endpoint():
    """Prometheus-compatible metrics endpoint"""
    if not METRICS_AVAILABLE or not metrics_collector:
        return JSONResponse(
            content={"error": "Metrics collector not available"},
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE
        )

    metrics = metrics_collector.get_metrics_summary()
    
    # Format metrics in Prometheus format
    prometheus_metrics = []
    
    # Add counter metrics
    for name, value in metrics['counters'].items():
        prometheus_metrics.append(f"app_{name} {value}")
    
    # Add system metrics
    for name, value in metrics['system'].items():
        if isinstance(value, (int, float)):
            prometheus_metrics.append(f"system_{name} {value}")
    
    # Add statistics
    for name, value in metrics['statistics'].items():
        if isinstance(value, (int, float)):
            prometheus_metrics.append(f"app_stat_{name} {value}")
    
    # Return as plain text for Prometheus
    return JSONResponse(
        content={
            "metrics": metrics,
            "prometheus_format": "\n".join(prometheus_metrics)
        },
        media_type="application/json"
    )

@router.get("/dependencies")
async def check_dependencies():
    """Check all external dependencies status"""
    dependencies = []
    
    # Check Google APIs
    try:
        import google.auth
        dependencies.append({
            "name": "Google APIs",
            "status": "available",
            "version": google.auth.__version__
        })
    except Exception as e:
        dependencies.append({
            "name": "Google APIs",
            "status": "unavailable",
            "error": str(e)
        })
    
    # Check OpenAI
    try:
        import openai
        dependencies.append({
            "name": "OpenAI",
            "status": "available",
            "version": openai.__version__
        })
    except Exception as e:
        dependencies.append({
            "name": "OpenAI",
            "status": "unavailable",
            "error": str(e)
        })
    
    # Check Celery workers
    try:
        from celery_worker import celery_app
        stats = celery_app.control.inspect().stats()
        worker_count = len(stats) if stats else 0
        dependencies.append({
            "name": "Celery Workers",
            "status": "available" if worker_count > 0 else "no_workers",
            "worker_count": worker_count
        })
    except Exception as e:
        dependencies.append({
            "name": "Celery Workers",
            "status": "error",
            "error": str(e)
        })
    
    return {
        "timestamp": datetime.utcnow().isoformat(),
        "dependencies": dependencies
    }

# Export router for inclusion in main app
__all__ = ['router']