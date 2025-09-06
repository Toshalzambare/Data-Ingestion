"""
Circuit Breaker Pattern for External Service Resilience
Prevents cascading failures when external services are down
"""

import time
import asyncio
from typing import Callable, Any, Optional, Dict, List
from enum import Enum
from datetime import datetime, timedelta
from functools import wraps
import logging
from collections import deque
import statistics

logger = logging.getLogger(__name__)

class CircuitState(Enum):
    """Circuit breaker states"""
    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Service is down, failing fast
    HALF_OPEN = "half_open"  # Testing if service recovered

class CircuitBreaker:
    """Implements the circuit breaker pattern"""
    
    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        expected_exception: type = Exception,
        success_threshold: int = 2,
        timeout: Optional[float] = None
    ):
        """
        Initialize circuit breaker
        
        Args:
            name: Name of the service/circuit
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Seconds to wait before trying half-open
            expected_exception: Exception type to catch
            success_threshold: Successes needed to close circuit from half-open
            timeout: Optional timeout for calls in seconds
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception
        self.success_threshold = success_threshold
        self.timeout = timeout
        
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time = None
        self.last_state_change = datetime.utcnow()
        
        # Metrics
        self.call_count = 0
        self.failure_rate = 0.0
        self.response_times = deque(maxlen=100)
        self.error_log = deque(maxlen=50)
    
    def _record_success(self, response_time: float):
        """Record a successful call"""
        self.call_count += 1
        self.response_times.append(response_time)
        
        if self.state == CircuitState.HALF_OPEN:
            self.success_count += 1
            if self.success_count >= self.success_threshold:
                self._close_circuit()
        elif self.state == CircuitState.CLOSED:
            self.failure_count = max(0, self.failure_count - 1)
    
    def _record_failure(self, error: Exception):
        """Record a failed call"""
        self.call_count += 1
        self.failure_count += 1
        self.last_failure_time = datetime.utcnow()
        
        # Log error
        self.error_log.append({
            'timestamp': self.last_failure_time.isoformat(),
            'error': str(error),
            'type': type(error).__name__
        })
        
        if self.state == CircuitState.CLOSED:
            if self.failure_count >= self.failure_threshold:
                self._open_circuit()
        elif self.state == CircuitState.HALF_OPEN:
            self._open_circuit()
    
    def _open_circuit(self):
        """Open the circuit (fail fast mode)"""
        self.state = CircuitState.OPEN
        self.last_state_change = datetime.utcnow()
        self.success_count = 0
        logger.warning(f"Circuit '{self.name}' opened due to failures")
    
    def _close_circuit(self):
        """Close the circuit (normal operation)"""
        self.state = CircuitState.CLOSED
        self.last_state_change = datetime.utcnow()
        self.failure_count = 0
        self.success_count = 0
        logger.info(f"Circuit '{self.name}' closed, service recovered")
    
    def _half_open_circuit(self):
        """Put circuit in half-open state (testing recovery)"""
        self.state = CircuitState.HALF_OPEN
        self.last_state_change = datetime.utcnow()
        self.success_count = 0
        logger.info(f"Circuit '{self.name}' half-open, testing recovery")
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to try reset"""
        if self.last_failure_time is None:
            return False
        
        time_since_failure = (datetime.utcnow() - self.last_failure_time).total_seconds()
        return time_since_failure >= self.recovery_timeout
    
    async def call_async(self, func: Callable, *args, **kwargs) -> Any:
        """Execute async function with circuit breaker protection"""
        # Check circuit state
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self._half_open_circuit()
            else:
                raise CircuitBreakerError(f"Circuit '{self.name}' is open")
        
        start_time = time.time()
        
        try:
            # Apply timeout if configured
            if self.timeout:
                result = await asyncio.wait_for(
                    func(*args, **kwargs),
                    timeout=self.timeout
                )
            else:
                result = await func(*args, **kwargs)
            
            # Record success
            response_time = time.time() - start_time
            self._record_success(response_time)
            
            return result
            
        except self.expected_exception as e:
            # Record failure
            self._record_failure(e)
            raise
        except asyncio.TimeoutError as e:
            # Timeout is also a failure
            self._record_failure(e)
            raise CircuitBreakerError(f"Call to '{self.name}' timed out after {self.timeout}s")
    
    def call_sync(self, func: Callable, *args, **kwargs) -> Any:
        """Execute sync function with circuit breaker protection"""
        # Check circuit state
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self._half_open_circuit()
            else:
                raise CircuitBreakerError(f"Circuit '{self.name}' is open")
        
        start_time = time.time()
        
        try:
            result = func(*args, **kwargs)
            
            # Record success
            response_time = time.time() - start_time
            self._record_success(response_time)
            
            return result
            
        except self.expected_exception as e:
            # Record failure
            self._record_failure(e)
            raise
    
    def get_status(self) -> Dict[str, Any]:
        """Get current circuit breaker status"""
        avg_response_time = (
            statistics.mean(self.response_times)
            if self.response_times else 0
        )
        
        # Calculate failure rate
        if self.call_count > 0:
            self.failure_rate = (self.failure_count / self.call_count) * 100
        
        return {
            'name': self.name,
            'state': self.state.value,
            'failure_count': self.failure_count,
            'success_count': self.success_count,
            'call_count': self.call_count,
            'failure_rate': round(self.failure_rate, 2),
            'avg_response_time_ms': round(avg_response_time * 1000, 2),
            'last_failure': self.last_failure_time.isoformat() if self.last_failure_time else None,
            'last_state_change': self.last_state_change.isoformat(),
            'recent_errors': list(self.error_log)[-5:]
        }
    
    def reset(self):
        """Manually reset the circuit breaker"""
        self._close_circuit()
        self.failure_count = 0
        self.success_count = 0
        self.call_count = 0
        self.response_times.clear()
        self.error_log.clear()
        logger.info(f"Circuit '{self.name}' manually reset")

class CircuitBreakerError(Exception):
    """Raised when circuit breaker is open"""
    pass

class CircuitBreakerManager:
    """Manages multiple circuit breakers"""
    
    def __init__(self):
        self.breakers: Dict[str, CircuitBreaker] = {}
        
        # Create default circuit breakers for external services
        self._create_default_breakers()
    
    def _create_default_breakers(self):
        """Create default circuit breakers for known services"""
        # Google APIs
        self.breakers['google_drive'] = CircuitBreaker(
            name='google_drive',
            failure_threshold=3,
            recovery_timeout=60,
            timeout=30
        )
        
        self.breakers['google_auth'] = CircuitBreaker(
            name='google_auth',
            failure_threshold=5,
            recovery_timeout=30,
            timeout=10
        )
        
        # OneDrive
        self.breakers['onedrive'] = CircuitBreaker(
            name='onedrive',
            failure_threshold=3,
            recovery_timeout=60,
            timeout=30
        )
        
        # OpenAI/LLM services
        self.breakers['openai'] = CircuitBreaker(
            name='openai',
            failure_threshold=5,
            recovery_timeout=120,
            timeout=60
        )
        
        # Email services
        self.breakers['gmail'] = CircuitBreaker(
            name='gmail',
            failure_threshold=3,
            recovery_timeout=60,
            timeout=20
        )
        
        # MinIO
        self.breakers['minio'] = CircuitBreaker(
            name='minio',
            failure_threshold=5,
            recovery_timeout=30,
            timeout=30
        )
        
        # Qdrant
        self.breakers['qdrant'] = CircuitBreaker(
            name='qdrant',
            failure_threshold=5,
            recovery_timeout=30,
            timeout=10
        )
    
    def get_breaker(self, name: str) -> Optional[CircuitBreaker]:
        """Get a circuit breaker by name"""
        return self.breakers.get(name)
    
    def create_breaker(
        self,
        name: str,
        **kwargs
    ) -> CircuitBreaker:
        """Create a new circuit breaker"""
        breaker = CircuitBreaker(name=name, **kwargs)
        self.breakers[name] = breaker
        return breaker
    
    def get_all_status(self) -> Dict[str, Dict[str, Any]]:
        """Get status of all circuit breakers"""
        return {
            name: breaker.get_status()
            for name, breaker in self.breakers.items()
        }
    
    def get_health_summary(self) -> Dict[str, Any]:
        """Get overall health summary"""
        total = len(self.breakers)
        open_count = sum(
            1 for b in self.breakers.values()
            if b.state == CircuitState.OPEN
        )
        half_open_count = sum(
            1 for b in self.breakers.values()
            if b.state == CircuitState.HALF_OPEN
        )
        closed_count = sum(
            1 for b in self.breakers.values()
            if b.state == CircuitState.CLOSED
        )
        
        return {
            'total_circuits': total,
            'open': open_count,
            'half_open': half_open_count,
            'closed': closed_count,
            'health_percentage': (closed_count / total * 100) if total > 0 else 0,
            'degraded_services': [
                name for name, b in self.breakers.items()
                if b.state != CircuitState.CLOSED
            ]
        }
    
    def reset_all(self):
        """Reset all circuit breakers"""
        for breaker in self.breakers.values():
            breaker.reset()
        logger.info("All circuit breakers reset")

# Global circuit breaker manager
circuit_manager = CircuitBreakerManager()

def with_circuit_breaker(
    name: str,
    failure_threshold: int = 5,
    recovery_timeout: int = 60,
    timeout: Optional[float] = None
):
    """Decorator to add circuit breaker protection to functions"""
    def decorator(func: Callable) -> Callable:
        # Get or create circuit breaker
        breaker = circuit_manager.get_breaker(name)
        if not breaker:
            breaker = circuit_manager.create_breaker(
                name=name,
                failure_threshold=failure_threshold,
                recovery_timeout=recovery_timeout,
                timeout=timeout
            )
        
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            return await breaker.call_async(func, *args, **kwargs)
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            return breaker.call_sync(func, *args, **kwargs)
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator

# Utility functions for common patterns
async def call_with_fallback(
    primary_func: Callable,
    fallback_func: Callable,
    circuit_name: str,
    *args,
    **kwargs
) -> Any:
    """Call primary function with fallback on circuit breaker open"""
    breaker = circuit_manager.get_breaker(circuit_name)
    if not breaker:
        breaker = circuit_manager.create_breaker(circuit_name)
    
    try:
        return await breaker.call_async(primary_func, *args, **kwargs)
    except CircuitBreakerError:
        logger.info(f"Circuit '{circuit_name}' open, using fallback")
        return await fallback_func(*args, **kwargs)

async def retry_with_circuit_breaker(
    func: Callable,
    circuit_name: str,
    max_retries: int = 3,
    backoff_factor: float = 2.0,
    *args,
    **kwargs
) -> Any:
    """Retry function with exponential backoff and circuit breaker"""
    breaker = circuit_manager.get_breaker(circuit_name)
    if not breaker:
        breaker = circuit_manager.create_breaker(circuit_name)
    
    last_exception = None
    
    for attempt in range(max_retries):
        try:
            return await breaker.call_async(func, *args, **kwargs)
        except CircuitBreakerError:
            # Circuit is open, no point retrying
            raise
        except Exception as e:
            last_exception = e
            if attempt < max_retries - 1:
                wait_time = backoff_factor ** attempt
                logger.warning(
                    f"Attempt {attempt + 1} failed for '{circuit_name}', "
                    f"retrying in {wait_time}s"
                )
                await asyncio.sleep(wait_time)
    
    # All retries failed
    if last_exception:
        raise last_exception

# Export utilities
__all__ = [
    'CircuitBreaker',
    'CircuitBreakerError',
    'CircuitBreakerManager',
    'circuit_manager',
    'with_circuit_breaker',
    'call_with_fallback',
    'retry_with_circuit_breaker',
    'CircuitState'
]