# Cloud, Architecture & Deployment (Microscopic Detail)

This document explains the macroscopic architecture of the Knowledge Hub, specifically focusing on how the various microservices interact, how Docker is orchestrated, and how the production environment is secured via Nginx.

---

## 1. The Container Architecture (`docker-compose.yml`)

The entire application is completely containerized. Instead of having separate `docker-compose.yml` and `docker-compose.prod.yml` files which often drift out of sync, the system uses a single unified `docker-compose.yml` leveraging **Docker Compose Profiles**.

### The Profiles Mechanism
*   **`--profile dev`**: Spins up the development stack.
*   **`--profile prod`**: Spins up the production stack.

### Microservice Breakdown (The 7 Containers)

1.  **Postgres (`postgres:15-alpine`)**: The primary relational database. Stores user accounts, permissions, synced file states (`SyncedFile`), pending updates, and connector tokens.
2.  **Redis (`redis:7-alpine`)**: Handles three completely different jobs:
    *   **Celery Broker & Backend:** Stores the queues for background tasks.
    *   **Rate Limiting:** Stores the sliding window and token bucket states for API protection.
    *   **Pub/Sub (SSE):** Used to broadcast real-time progress events from Celery workers to the FastAPI SSE (`/progress/stream`) endpoint.
3.  **MinIO (`minio/minio:latest`)**: An S3-compatible object storage server. All raw files (PDFs, Images, Videos) are uploaded here before vectorization. This ensures we never lose the source data and can re-embed it later if we change ML models.
4.  **Qdrant (`qdrant/qdrant:latest`)**: The Vector Database. Stores the 384-dimensional and 512-dimensional arrays of floats representing text chunks and images, allowing for semantic cosine-similarity searches.
5.  **Backend (FastAPI)**: The main brain. Handles HTTP requests, talks to all the databases, and spawns background tasks.
6.  **Celery Worker & Beat**: The heavy lifters. `celery-worker` actually runs the Python code to download files and run ML models. `celery-beat` acts as a cron job scheduler to trigger things like "Check Google Drive for updates every hour".
7.  **Frontend (React)**: The user interface.

---

## 2. Development vs. Production Network Security

The `docker-compose.yml` handles network topology very differently depending on the profile.

### Development Mode (`dev`)
In dev mode, almost every container exposes its port directly to the host machine (your laptop):
*   Postgres: `5432:5432`
*   Redis: `6379:6379`
*   MinIO: `9000:9000`, `9001:9001` (Console)
*   Qdrant: `6333:6333`
*   Backend: `8000:8000`
*   Frontend: `3000:3000`

*Why?* Because as a developer, you need to use tools like DBeaver to connect to Postgres, or your browser to view the Qdrant dashboard directly.

### Production Mode (`prod`)
In production, **no internal ports are exposed**.
*   Postgres, Redis, MinIO, Qdrant, and the Backend do NOT have a `ports` section in the `docker-compose.yml`.
*   They communicate exclusively over an internal Docker bridge network (`rag-network`).
*   **The only exposed ports are 80 (HTTP) and 443 (HTTPS)** on a brand new container: `nginx`.

---

## 3. The Reverse Proxy (`nginx`)

In production, an Nginx Alpine container sits at the front of the network. It acts as a Reverse Proxy.

### How Traffic Flows in Production
1.  A user navigates to `https://yourdomain.com`. The request hits Nginx on port 443.
2.  Nginx terminates the SSL connection (decrypts the HTTPS traffic).
3.  Nginx looks at the URL path:
    *   If the request is for `https://yourdomain.com/api/...`, Nginx internally routes the traffic to the `backend-prod` container on port `8000`.
    *   If the request is for the main website, Nginx serves the compiled React static files (which were built into the `frontend-prod` container).
4.  If a hacker tries to directly access the Qdrant database (e.g., `http://your_server_ip:6333`), the server outright rejects the connection because Docker's firewall (iptables) blocks it. Qdrant is completely invisible to the outside world.

### Nginx Healthchecks
Nginx is configured with a healthcheck (`test: ["CMD", "nginx", "-t"]`). Docker Compose will continuously test if the Nginx configuration file is valid and the server is running. If it crashes, Docker will automatically attempt to restart it.
