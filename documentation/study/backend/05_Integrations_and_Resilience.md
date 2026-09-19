# Backend Phase 9: Cloud Integrations & System Resilience (Microscopic Detail)

This document explains the final layer of the backend architecture: how it connects to third-party APIs (Google Drive, Microsoft OneDrive) using highly efficient Delta Syncs, and how it protects itself from crashes using Circuit Breakers and Rate Limiting.

---

## 1. Cloud Connectors (`google_services.py` & `onedrive_services.py`)

The system doesn't just download files once; it maintains a real-time, bi-directional understanding of the user's cloud storage state.

### A. Authentication & Credential Management
*   Both Google and OneDrive use OAuth 2.0.
*   When a user connects an account, the frontend sends an Authorization Code to the backend. The backend exchanges this for an Access Token and a Refresh Token.
*   **Security:** The Refresh Token is immediately encrypted using Fernet symmetric encryption and stored in the `Connector` table.
*   **On-the-fly decryption:** Whenever the system needs to hit an API (e.g., `_get_credentials_for_user`), it pulls the encrypted token, decrypts it in RAM, and instantiates the `googleapiclient` or raw `requests` (for Microsoft Graph).

### B. The Delta Sync Engine
*   **The Problem:** Scanning a user's entire Google Drive (which could have 100,000 files) every 5 minutes to see what changed is incredibly slow and would result in massive API rate limit bans.
*   **The Solution (Delta Sync):** Both Google Drive (`service.changes().list`) and Microsoft Graph (`/me/drive/root/delta`) support Delta APIs.
*   **How it Works:**
    1.  **Initial Sync:** The backend makes a request to get the *current state*. The API returns a special string called a `change_token` or `delta_token`. The backend saves this token to the `User` or `Connector` table.
    2.  **Subsequent Syncs:** The background Celery task `delta_drive_sync_task` runs periodically or on-login. It sends the saved `change_token` back to the API.
    3.  **The Diff:** The cloud provider instantly replies with *only* the files that have been created, modified, or trashed since that exact token was issued.
*   **Handling Remote Deletions:** If a user deletes a file on Google Drive, the delta API returns `trashed: true`. The backend intercepts this, checks if the file exists in the `SyncedFile` table, and if so, creates a `PendingUpdate(change_type='deleted')`. This ensures we don't hold onto dead data.

---

## 2. System Resilience: The Circuit Breaker (`circuit_breaker.py`)

When third-party APIs go down (e.g., OpenAI servers crash), a naive backend will continuously try to hit the API, forcing the user to wait 30 seconds for a timeout error on every single request. The Circuit Breaker pattern solves this.

### State Machine Implementation
*   **`CLOSED` (Normal):** Requests flow through normally.
*   **`OPEN` (Failing Fast):** If an API fails `X` times in a row (e.g., OpenAI fails 5 times), the circuit "opens". Any further requests to the LLM immediately throw a `CircuitBreakerError` locally without even attempting the network request. This protects our backend threads and provides instant feedback to the user.
*   **`HALF_OPEN` (Testing Recovery):** After a `recovery_timeout` (e.g., 60 seconds), the circuit allows *one* test request through. If it succeeds, the circuit closes. If it fails, it opens again.

### Configured Breakers
The `CircuitBreakerManager` configures different tolerances:
*   `google_drive`: Opens after 3 failures, waits 60s.
*   `openai`: Opens after 5 failures, waits 120s.
*   `qdrant`: Opens after 5 failures, waits 30s.

---

## 3. API Protection: Rate Limiting (`rate_limiting.py`)

To prevent abuse, scraping, or accidental DDoS from a runaway frontend script, the backend implements a highly sophisticated FastAPI Middleware that intercepts every single HTTP request.

### The Three Algorithms
The system implements three distinct algorithms in Redis to handle different types of traffic:
1.  **Token Bucket (`TokenBucketStrategy`):**
    *   *Usage:* `/auth/login` (5 per min)
    *   *Why:* Allows sudden short bursts of traffic but strictly limits sustained traffic.
2.  **Sliding Window (`SlidingWindowStrategy`):**
    *   *Usage:* `/chat` (30 per min), `/search` (60 per min)
    *   *Why:* The most precise algorithm. It stores exact timestamps in a Redis Sorted Set (`ZSET`). It prevents the "reset boundary" exploit where a user sends 100 requests at 1:59 and 100 at 2:00.
3.  **Leaky Bucket (`LeakyBucketStrategy`):**
    *   *Usage:* `/upload`, `/ingest`
    *   *Why:* Forces requests to be processed at a perfectly smooth, consistent rate. Excellent for heavy file uploads to prevent CPU spiking.

### Multi-Tier Architecture & Fallbacks
*   **Tiers:** It multiplies the base rate limit based on the user's subscription (`request.state.user_tier`). 'Premium' users get a 5.0x multiplier.
*   **The Fallback:** If the Redis server crashes, the rate limiter intercepts the exception and silently fails over to a local RAM-based `defaultdict` implementation (`check_rate_limit_local`). The backend continues functioning perfectly, ensuring maximum uptime.
