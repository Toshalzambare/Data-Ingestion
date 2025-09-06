"""
Production Monitoring Infrastructure
Provides comprehensive logging, metrics, and error tracking
"""

import time
import logging
import sys
import traceback
import json
from datetime import datetime
from typing import Dict, Any, Optional, Callable
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
import psutil
import asyncio
from collections import defaultdict
from threading import Lock
import uuid

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('app.log', encoding='utf-8')
    ]
)

logger = logging.getLogger(__name__)

class MetricsCollector:
    """Collects and stores application metrics"""
    
    def __init__(self):
        self.metrics = defaultdict(list)
        self.counters = defaultdict(int)
        self.lock = Lock()
        self.start_time = time.time()
        
    def record_request(self, method: str, path: str, status_code: int, duration: float):
        """Record HTTP request metrics"""
        with self.lock:
            self.metrics['requests'].append({
                'method': method,
                'path': path,
                'status_code': status_code,
                'duration': duration,
                'timestamp': datetime.utcnow().isoformat()
            })
            
            # Keep only last 1000 requests in memory
            if len(self.metrics['requests']) > 1000:
                self.metrics['requests'] = self.metrics['requests'][-1000:]
            
            # Update counters
            self.counters['total_requests'] += 1
            self.counters[f'status_{status_code}'] += 1
            self.counters[f'method_{method}'] += 1
    
    def record_error(self, error_type: str, error_message: str, stack_trace: str):
        """Record application errors"""
        with self.lock:
            self.metrics['errors'].append({
                'type': error_type,
                'message': error_message,
                'stack_trace': stack_trace,
                'timestamp': datetime.utcnow().isoformat()
            })
            
            # Keep only last 100 errors
            if len(self.metrics['errors']) > 100:
                self.metrics['errors'] = self.metrics['errors'][-100:]
            
            self.counters['total_errors'] += 1
            self.counters[f'error_{error_type}'] += 1
    
    def record_db_query(self, query_type: str, duration: float):
        """Record database query metrics"""
        with self.lock:
            self.metrics['db_queries'].append({
                'type': query_type,
                'duration': duration,
                'timestamp': datetime.utcnow().isoformat()
            })
            
            if len(self.metrics['db_queries']) > 500:
                self.metrics['db_queries'] = self.metrics['db_queries'][-500:]
            
            self.counters['total_db_queries'] += 1
    
    def record_external_api_call(self, service: str, endpoint: str, duration: float, success: bool):
        """Record external API call metrics"""
        with self.lock:
            self.metrics['external_api_calls'].append({
                'service': service,
                'endpoint': endpoint,
                'duration': duration,
                'success': success,
                'timestamp': datetime.utcnow().isoformat()
            })
            
            if len(self.metrics['external_api_calls']) > 500:
                self.metrics['external_api_calls'] = self.metrics['external_api_calls'][-500:]
            
            self.counters['total_external_calls'] += 1
            if not success:
                self.counters['failed_external_calls'] += 1
    
    def get_system_metrics(self) -> Dict[str, Any]:
        """Get current system resource metrics"""
        return {
            'cpu_percent': psutil.cpu_percent(interval=1),
            'memory_percent': psutil.virtual_memory().percent,
            'disk_usage': psutil.disk_usage('/').percent,
            'active_connections': len(psutil.net_connections()),
            'uptime_seconds': time.time() - self.start_time
        }
    
    def get_metrics_summary(self) -> Dict[str, Any]:
        """Get comprehensive metrics summary"""
        with self.lock:
            # Calculate request statistics
            recent_requests = self.metrics['requests'][-100:] if self.metrics['requests'] else []
            avg_response_time = (
                sum(r['duration'] for r in recent_requests) / len(recent_requests)
                if recent_requests else 0
            )
            
            # Calculate error rate
            error_rate = (
                self.counters['total_errors'] / self.counters['total_requests'] * 100
                if self.counters['total_requests'] > 0 else 0
            )
            
            return {
                'counters': dict(self.counters),
                'system': self.get_system_metrics(),
                'statistics': {
                    'avg_response_time_ms': avg_response_time * 1000,
                    'error_rate_percent': error_rate,
                    'requests_per_minute': self._calculate_rpm(),
                    'active_users': self._estimate_active_users()
                },
                'recent_errors': self.metrics['errors'][-10:],
                'timestamp': datetime.utcnow().isoformat()
            }
    
    def _calculate_rpm(self) -> float:
        """Calculate requests per minute"""
        uptime_minutes = (time.time() - self.start_time) / 60
        if uptime_minutes > 0:
            return self.counters['total_requests'] / uptime_minutes
        return 0
    
    def _estimate_active_users(self) -> int:
        """Estimate number of active users based on recent requests"""
        # This is a simplified estimation
        recent_requests = self.metrics['requests'][-100:]
        unique_sessions = set()
        for req in recent_requests:
            # In production, you'd track actual session IDs
            unique_sessions.add(req.get('session_id', 'unknown'))
        return len(unique_sessions)

# Global metrics collector instance
metrics_collector = MetricsCollector()

class MonitoringMiddleware(BaseHTTPMiddleware):
    """Middleware for request/response monitoring"""
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Generate request ID for tracking
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        
        # Start timing
        start_time = time.time()
        
        # Log request
        logger.info(f"Request {request_id}: {request.method} {request.url.path}")
        
        try:
            # Process request
            response = await call_next(request)
            
            # Calculate duration
            duration = time.time() - start_time
            
            # Record metrics
            metrics_collector.record_request(
                method=request.method,
                path=str(request.url.path),
                status_code=response.status_code,
                duration=duration
            )
            
            # Add custom headers
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Response-Time"] = f"{duration:.3f}"
            
            # Log response
            logger.info(
                f"Response {request_id}: {response.status_code} "
                f"({duration:.3f}s)"
            )
            
            # Log slow requests
            if duration > 1.0:  # Requests taking more than 1 second
                logger.warning(
                    f"Slow request detected: {request.method} {request.url.path} "
                    f"took {duration:.3f}s"
                )
            
            return response
            
        except Exception as e:
            # Calculate duration even for errors
            duration = time.time() - start_time
            
            # Record error
            error_type = type(e).__name__
            error_message = str(e)
            stack_trace = traceback.format_exc()
            
            metrics_collector.record_error(error_type, error_message, stack_trace)
            
            # Log error with full context
            logger.error(
                f"Request {request_id} failed after {duration:.3f}s: "
                f"{error_type}: {error_message}\n{stack_trace}"
            )
            
            # Re-raise the exception
            raise

class PerformanceMonitor:
    """Monitor and log performance metrics"""
    
    @staticmethod
    def monitor_function(func_name: str):
        """Decorator to monitor function performance"""
        def decorator(func):
            async def async_wrapper(*args, **kwargs):
                start_time = time.time()
                try:
                    result = await func(*args, **kwargs)
                    duration = time.time() - start_time
                    logger.debug(f"Function {func_name} completed in {duration:.3f}s")
                    return result
                except Exception as e:
                    duration = time.time() - start_time
                    logger.error(f"Function {func_name} failed after {duration:.3f}s: {e}")
                    raise
            
            def sync_wrapper(*args, **kwargs):
                start_time = time.time()
                try:
                    result = func(*args, **kwargs)
                    duration = time.time() - start_time
                    logger.debug(f"Function {func_name} completed in {duration:.3f}s")
                    return result
                except Exception as e:
                    duration = time.time() - start_time
                    logger.error(f"Function {func_name} failed after {duration:.3f}s: {e}")
                    raise
            
            if asyncio.iscoroutinefunction(func):
                return async_wrapper
            else:
                return sync_wrapper
        return decorator
    
    @staticmethod
    def log_db_query(query_type: str, start_time: float):
        """Log database query performance"""
        duration = time.time() - start_time
        metrics_collector.record_db_query(query_type, duration)
        if duration > 0.5:  # Log slow queries
            logger.warning(f"Slow DB query ({query_type}): {duration:.3f}s")
    
    @staticmethod
    def log_external_api_call(service: str, endpoint: str, start_time: float, success: bool = True):
        """Log external API call performance"""
        duration = time.time() - start_time
        metrics_collector.record_external_api_call(service, endpoint, duration, success)
        if duration > 2.0:  # Log slow API calls
            logger.warning(f"Slow API call to {service} ({endpoint}): {duration:.3f}s")

class ErrorTracker:
    """Advanced error tracking and reporting"""
    
    @staticmethod
    def track_error(error: Exception, context: Optional[Dict[str, Any]] = None):
        """Track and log errors with context"""
        error_info = {
            'type': type(error).__name__,
            'message': str(error),
            'stack_trace': traceback.format_exc(),
            'context': context or {},
            'timestamp': datetime.utcnow().isoformat()
        }
        
        # Log to file
        logger.error(f"Error tracked: {json.dumps(error_info, indent=2)}")
        
        # Record in metrics
        metrics_collector.record_error(
            error_info['type'],
            error_info['message'],
            error_info['stack_trace']
        )
        
        # In production, you would send this to Sentry or similar service
        # sentry_sdk.capture_exception(error)
        
        return error_info
    
    @staticmethod
    def create_error_report() -> Dict[str, Any]:
        """Create comprehensive error report"""
        with metrics_collector.lock:
            errors = metrics_collector.metrics['errors']
            
            if not errors:
                return {'message': 'No errors recorded', 'count': 0}
            
            # Group errors by type
            error_groups = defaultdict(list)
            for error in errors:
                error_groups[error['type']].append(error)
            
            return {
                'total_errors': len(errors),
                'error_types': list(error_groups.keys()),
                'most_common': max(error_groups.items(), key=lambda x: len(x[1]))[0],
                'recent_errors': errors[-5:],
                'error_distribution': {
                    error_type: len(instances)
                    for error_type, instances in error_groups.items()
                }
            }

# Export monitoring utilities
__all__ = [
    'MonitoringMiddleware',
    'PerformanceMonitor',
    'ErrorTracker',
    'metrics_collector',
    'logger'
]