# Backend Phase 10: Advanced Features & Telemetry (Microscopic Detail)

To ensure you are fully prepared for any curveball questions in your interview, this document covers the final set of advanced backend utilities. These files represent enterprise-grade features that interviewers love to hear about: Caching, Real-time Progress Tracking, Production Monitoring, and Feature Flags.

---

## 1. Feature Flags System (`feature_flags.py`)

A Feature Flag system allows you to deploy code to production but keep the feature turned off (or only turned on for 10% of users) until you are ready.

### How it works:
*   **Storage:** Stores configurations in Redis with a local memory fallback.
*   **The `FeatureFlag` Model:** Every flag has a `FeatureFlagType`. The system supports several advanced routing strategies:
    *   `BOOLEAN`: Simple On/Off switch.
    *   `PERCENTAGE`: E.g., roll out the new chat UI to only 50% of users. It uses `MD5(user_id + flag_name) % 100` to ensure that the *same* user always gets the *same* experience (consistent hashing).
    *   `USER_LIST`: Only enable for specific beta testers.
    *   `USER_ATTRIBUTE`: Only enable if `user.tier == 'premium'`.
    *   `TIME_BASED`: Only active during specific hours (e.g., peak load).
    *   `AB_TEST`: Divides users into "control" vs "experiment" buckets.
*   **The Decorator (`@feature_flag_required`):** You can protect an entire FastAPI route just by decorating it. If the flag evaluates to false for that user, it throws an `HTTPException(403)`.

---

## 2. Real-time Progress Tracking (`progress_tracker.py`)

When a user uploads a folder with 50 PDFs, the system uses Celery background tasks to process them. But how does the frontend show a loading bar?

### The Architecture:
*   **The Problem:** We have multiple Celery worker threads running on completely different CPU cores (or even different servers), all processing parts of the same upload simultaneously.
*   **The Solution:** Redis is used as a centralized, thread-safe counter.
*   **Atomic Operations:** The `update_task_progress` function uses a `redis_client.pipeline()`. A pipeline bundles multiple Redis commands (`hset`, `hincrby`) and executes them atomically. This prevents Race Conditions where two threads try to update the progress at the exact same millisecond.
*   **Weighted Progress:** It doesn't just calculate `completed_tasks / total_tasks`. It calculates `completed_weight / total_weight` (because a 10MB Video takes longer than a 10KB Text file, so it contributes more to the overall progress bar).

---

## 3. Production Monitoring Middleware (`monitoring.py`)

This file is responsible for Telemetry—giving you visibility into the server's health.

### The `MonitoringMiddleware`
*   It intercepts every single HTTP request via FastAPI's `BaseHTTPMiddleware`.
*   It generates a unique `request_id` (UUID) and injects it into the `request.state`.
*   It starts a timer (`time.time()`), waits for the endpoint to finish, and calculates the exact duration.
*   If a request takes >1.0 seconds, it logs a specific warning.

### The `MetricsCollector`
*   A thread-safe Singleton (protected by `threading.Lock`) that holds a rolling window of metrics in memory (e.g., the last 1000 requests, last 100 errors).
*   It integrates with the `psutil` library to capture hardware metrics: `cpu_percent`, `memory_percent`, `disk_usage`, and active network connections.
*   It calculates analytical data like Requests Per Minute (RPM) and Error Rates.

### Decorator Telemetry (`@PerformanceMonitor.monitor_function`)
*   You can attach this decorator to any heavy Python function. It will automatically time the execution and log it.

---

## 4. The Caching Layer (`cache_manager.py`)

Caching prevents the database from being hammered by identical requests.

### The Implementation
*   **Hybrid Storage:** It connects to Redis via `redis.asyncio`, but if Redis crashes, it silently falls back to a standard Python dictionary `local_cache = {}`, ensuring the app stays alive.
*   **Serialization:** It attempts to use `json.dumps()` for fast string conversion. If the object is too complex (like a Python class instance), it falls back to binary `pickle.dumps()`.
*   **Key Generation:** The `_generate_cache_key` function takes any arguments passed to a function and hashes them using `MD5`. So calling `get_user(id=5)` generates a unique cache key for that specific ID.
*   **The `@cached` Decorator:** You wrap a function with `@cached(ttl=300)`. When called, the decorator intercepts it, checks Redis for the MD5 hash of the arguments, and returns the cached data if it exists. Otherwise, it runs the function and stores the result in Redis for 300 seconds.
