# Knowledge Hub & Data Ingestion System

Welcome to the comprehensive documentation of the **Knowledge Hub & Data Ingestion System**. This document outlines the project overview, system architecture, core components, data ingestion & retrieval pipelines, technology stack, and instructions on how to run and scale the application (including Celery scaling).

---

## 1. Project Overview & Objectives

The **Knowledge Hub & Data Ingestion System** is a full-stack, AI-powered knowledge management platform. It allows users to connect, sync, and ingest data from multiple third-party sources (Google Drive, OneDrive, Gmail) as well as manual uploads (files, archives, and web URLs). 

Once ingested, the system:
1. **Stores raw files** in MinIO object storage.
2. **Extracts text content** from multiple file formats (PDF, DOCX, XLSX, IPYNB, MP4, etc.).
3. **Generates embeddings** for text and media using SentenceTransformers and CLIP.
4. **Extracts structured metadata** (Authors, Project Names, Key Topics) using a local LLM.
5. **Indexes vector embeddings** into a Qdrant vector database.
6. **Enables advanced RAG** (Retrieval-Augmented Generation) chat sessions where users can search, query, and chat with their knowledge base in "General" or file-level "Research/Focus" modes.

---

## 2. System Architecture

The application is structured as a containerized microservices architecture. It consists of the following components:

```mermaid
graph TD
    Client[Web Browser / React Frontend] <--> Nginx[Nginx Reverse Proxy]
    Nginx <--> Backend[FastAPI Backend]
    
    Backend --> PostgreSQL[(PostgreSQL)]
    Backend --> Redis[(Redis Cache / Message Broker)]
    Backend --> MinIO[(MinIO Object Storage)]
    Backend --> Qdrant[(Qdrant Vector DB)]
    Backend --> Ollama[Ollama Local LLM]
    
    CeleryWorker[Celery Worker] <--> Redis
    CeleryWorker --> PostgreSQL
    CeleryWorker --> MinIO
    CeleryWorker --> Qdrant
    CeleryWorker --> Ollama
    
    CeleryBeat[Celery Beat Scheduler] --> Redis
```

### Core Services
1. **Reverse Proxy (Nginx)**: Acts as the entry point for all client traffic, serving the compiled React frontend on `/` and proxying API calls to the FastAPI backend on `/api` and WebSockets on `/ws`.
2. **Frontend (React)**: A single-page application (SPA) built using React. It includes user dashboard management, connections explorers (Google Drive, OneDrive, Gmail), real-time sync progress status, and a rich, citation-enabled chat interface.
3. **Backend API (FastAPI)**: Implements REST API routes, handles session-based JWT authentication, monitors sync statuses, manages focus templates, and exposes streaming RAG endpoints.
4. **Background Tasks (Celery & Celery Beat)**: Handles heavy asynchronous processing (large file syncs, folder crawlers, transcribing media, embedding calculations, LLM-based metadata parsing) to ensure the main API remains responsive.
5. **Relational Database (PostgreSQL)**: Stores system data including Users, Synced Files, Pending Updates, Connectors (tokens for OneDrive/Gmail/Drive), Chat Sessions, Chat Messages, Citations, Share Links, and Focus Sessions.
6. **In-Memory Store (Redis)**: Acts as Celery's message broker and result backend, handles API rate-limiting, and distributes real-time ingestion progress updates via Pub/Sub.
7. **Object Storage (MinIO)**: Stores uploaded or synced raw files (PDFs, images, video recordings, transcripts, exported ZIP files) in secure buckets.
8. **Vector Database (Qdrant)**: Houses dense vector representations of text chunks (embedded via `all-MiniLM-L6-v2`) and media frames (embedded via OpenAI CLIP) to allow semantic search.
9. **Local Inference (Ollama)**: Runs local LLM models (such as `llama3` or `mistral`) to extract document metadata and generate context-rich answers to user questions during RAG sessions.

---

## 3. Technology Stack & Dependencies

### Backend (Python/FastAPI)
- **Framework**: FastAPI (asynchronous ASGI web framework).
- **ORM / Database Migrations**: SQLAlchemy & Alembic.
- **Task Queue**: Celery (integrated with Redis for message brokering).
- **Text Loader & Splitter**: LangChain Community loaders (PyPDF, Docx2txt, NotebookLoader for Jupyter notebooks, UnstructuredFileLoader, CSVLoader, etc.) and `RecursiveCharacterTextSplitter`.
- **Embeddings & AI**:
  - `sentence-transformers` (`all-MiniLM-L6-v2` for generating 384-dimensional text embeddings).
  - `transformers` & `torch` (`openai/clip-vit-base-patch32` for 512-dimensional image/media embeddings).
  - `whisper` (OpenAI Whisper for audio transcription).
  - `opencv-python` (`cv2` for video frame extraction).
- **APIs and Clients**:
  - `google-api-python-client` & `google-auth` (for Google Drive & Gmail indexing).
  - `msal` (Microsoft Authentication Library for OneDrive).
  - `qdrant-client` (for vector storage/retrieval).
  - `minio` (for S3-compatible file storage).
  - `redis` (for caching and Pub/Sub).

### Frontend (React/JS)
- **Framework**: React 19 (React-scripts 5).
- **Routing**: React Router DOM (v7).
- **Real-time Event Streaming**: `@microsoft/fetch-event-source` (handles Server-Sent Events with credentials).
- **Styling**: Vanilla CSS with interactive responsive layouts.

---

## 4. How the System Works (Key Pipelines)

### A. Authentication & Session Flow
1. Users log in via email/password or using OAuth (Google/Microsoft).
2. The backend generates a JWT session token and sets it in the user's browser as a secure, HTTP-only cookie (`session_token`).
3. An active session middleware (`refresh_session_middleware`) intercepts every request and automatically extends the cookie's lifespan by 2 hours if active, enabling seamless session refresh.

### B. Selection-Based Synchronization Flow
```
[User Selects Files in Frontend]
                │
                ▼
[API: /onedrive/update-selection or /drive/update-selection]
                │
                ▼
[FastAPI queues background 'sync_selection_task']
                │
                ▼
[Celery checks database state and resolves additions & deletions]
        ├── Deletions: deletes from MinIO, Qdrant, and Postgres.
        └── Additions: queries APIs, downloads files, and processes them.
```
- **Prioritization Engine**: The Google Drive sync task sorts the queue based on file categories. Low-latency text files (like `.md` and `.txt`) are prioritized first, while heavy media files (like `.mp4` and `.avi`) are processed last, using a weighted task calculation scheme.

### C. File Ingestion Pipeline
1. **Storage**: The downloaded or manual file is placed in a categorized path inside the MinIO `documents` bucket:
   - Google Drive: `{user_email}/google_drive/{file_id}/{file_name}`
   - OneDrive: `{user_email}/onedrive/{file_id}/{file_name}`
   - Gmail: `{user_email}/gmail/{message_id}/{file_name}`
   - Manual uploads: `{user_email}/manual_uploads/{file_name}`
2. **Text Extraction**: The appropriate LangChain document loader extracts text content.
3. **Media Processing**:
   - **Images**: Embedded using CLIP and written to `sources_media` in Qdrant.
   - **Videos**: Keyframes are extracted at 30-frame intervals and processed through CLIP. The audio is extracted and transcribed via Whisper.
4. **Metadata Extraction**: The system slices the first 4,000 characters of text and queries Ollama (with `is_json=True` response parameter) to extract structured JSON metadata (Authors, ProjectNames, KeyTopics).
5. **Vector Indexing**: Text is split into 1,000-character chunks with 100-character overlaps. Chunks are embedded via SentenceTransformers and saved in `sources_text` Qdrant collection with rich metadata.
6. **Real-time Progress SSE**: Updates are published to Redis channel `progress:{user_email}` and streamed to the frontend in real time using Server-Sent Events (SSE).

### D. Reranked Retrieval-Augmented Generation (RAG)
1. **Query Decomposition**: The user asks a question. The system calls Ollama to decompose the question into multiple distinct sub-queries.
2. **Multi-Pronged Semantic Search**: Semantic vector searches are fired in Qdrant for each sub-query.
3. **Focused Context**: If the user is in "Research Mode" and selects specific files, only chunks belonging to those file IDs are retrieved.
4. **Reranking**: Candidate documents are scored and sorted.
5. **Answer Generation**: The system builds a structured prompt with the top text excerpts and queries Ollama.
6. **Source Citations**: The generated answer is streamed back to the user along with structured citation cards containing highlighted excerpts and file preview links.

---

## 5. Scaling Celery (Running with Multi Celery)

When dealing with large bulk email syncs or massive Google Drive folders, a single Celery worker process can become a bottleneck. The project is designed to scale horizontally to support high concurrency.

### Approach A: Containerized Scaling (Recommended)
The easiest way to scale Celery in a containerized environment is to use Docker Compose's `--scale` option to run multiple worker instances:

```bash
# Run the stack with 4 concurrent Celery worker containers
docker-compose up -d --scale celery_worker=4
```
All containers will connect to the same Redis instance (`redis://redis:6379/1`) and share database/vector/MinIO connections. Since task workloads are distributed automatically by Redis, this immediately scales your ingestion processing throughput by 4x.

### Approach B: Built-in `celery multi` CLI
If running directly on a server or host system without Docker, you can use the `celery multi` command to manage multiple worker instances in the background.

```bash
# Start 3 background worker instances (w1, w2, w3) using the app
celery multi start w1 w2 w3 -A celery_worker.celery_app worker --loglevel=INFO --concurrency=4

# Restart all background workers
celery multi restart w1 w2 w3 -A celery_worker.celery_app

# Stop all background workers cleanly
celery multi stop w1 w2 w3 -A celery_worker.celery_app
```

### Approach C: Celery Concurrency Types
Celery workers support multiple execution pools. You can optimize throughput based on the workload:
- **Prefork (Default)**: Best for CPU-bound tasks (e.g. CLIP image embeddings, Whisper transcriptions, LLM calculations).
  ```bash
  celery -A celery_worker.celery_app worker --concurrency=8
  ```
- **Gevent/Eventlet**: Best for network I/O-bound tasks (e.g. crawler downloading thousands of metadata files from Google Drive / OneDrive API).
  ```bash
  celery -A celery_worker.celery_app worker --pool=gevent --concurrency=100
  ```

---

## 6. How to Run (Step-by-Step Guide)

### Prerequisites
- Install **Docker Desktop** (or Docker Engine + Docker Compose).
- Stop any local services running on port `80`, `5432`, `6379`, `9000`, `6333`, or `11434` (e.g. native Postgres, Redis, or Ollama application).

### Step 1: Clone & Configure Environments
Copy the `.env.example` file and configure it:
```bash
cp .env.example .env
```
Fill in the credentials in `.env`, ensuring the database, redis, and service hostnames match their container names:
```ini
POSTGRES_HOST=postgres
DATABASE_URL=postgresql://myuser:mysecretpassword@postgres:5432/knowledge_hub
REDIS_URL=redis://:myredispassword@redis:6379/0
CELERY_BROKER_URL=redis://:myredispassword@redis:6379/1
CELERY_RESULT_BACKEND=redis://:myredispassword@redis:6379/2
MINIO_ENDPOINT=minio:9000
QDRANT_HOST=qdrant
OLLAMA_API_URL=http://ollama:11434/api/generate
```

### Step 2: Run using Docker Compose
For local development:
```bash
docker-compose up --build
```
This command builds the frontend and backend images, initializes volumes for PostgreSQL, Redis, MinIO, Qdrant, and Ollama, and starts Nginx routing traffic to the app.

For production:
```bash
docker-compose -f docker-compose.prod.yml up -d --build
```

### Step 3: Run Database Migrations
Run Alembic schema migrations in the backend container:
```bash
docker-compose exec backend alembic upgrade head
```

### Step 4: Pull the Ollama LLM Model
Download the local LLM model (e.g., `llama3:8b`) inside the Ollama container:
```bash
docker-compose exec ollama ollama pull llama3:8b
```

### Step 5: Access the Application
Open your browser and navigate to:
```
http://localhost
```
Nginx will route you to the React frontend dashboard. All API communications go through `http://localhost/api`.
