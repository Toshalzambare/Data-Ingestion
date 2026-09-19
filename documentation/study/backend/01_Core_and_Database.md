# Backend Phase 5: Core Configuration & Database (Detailed)

This document provides an in-depth analysis of the foundational backend files, explaining every class, function, and their specific roles in the system.

## 1. Centralized Configuration (`config.py`)

This file acts as the single source of truth for all application settings. It uses `pydantic-settings` to load, validate, and type-cast environment variables.

### Classes and Methods:
*   **`class Settings(BaseSettings)`**: The core configuration class. It defines the expected schema for environment variables (PostgreSQL, Redis, MinIO, Qdrant, various LLM providers, OAuth keys, and SMTP).
    *   **`@computed_field` properties**: These properties dynamically construct connection strings on the fly. 
        *   `database_url` / `async_database_url`: Builds the Postgres connection string.
        *   `redis_url`, `celery_broker_url`, `celery_result_backend`: Builds the Redis URLs for caching and Celery.
        *   `qdrant_url`: Formats the Qdrant database URL.
        *   `ollama_api_url`: Formats the local Ollama LLM endpoint.
        *   `cors_origins_list`: Parses the comma-separated CORS string into a Python list.
    *   **Helper Methods**:
        *   `get_llm_api_key()`: Returns the correct API key based on the currently selected `llm_provider` (OpenAI, Anthropic, Google, or Ollama).
        *   `get_llm_model()`: Returns the configured model name for the selected provider.
*   **`get_settings()`**: A globally accessible function wrapped in `@lru_cache()`. This ensures that the `.env` files are only parsed once at startup, and subsequent calls return the cached `Settings` object, improving performance.
*   **`reload_settings()`**: A utility function that clears the LRU cache and reloads settings. Useful for dynamic config updates without restarting the server.
*   **`print_settings_summary()`**: A debugging function that prints a formatted console table of the current configuration (hiding sensitive passwords).

## 2. Database Connection (`database.py`)

This file handles the low-level connection to the PostgreSQL database using SQLAlchemy.

### Components:
*   **`engine = create_engine(...)`**: Initializes the SQLAlchemy engine. Crucially, it configures a connection pool optimized for Celery workers (background tasks). It sets `pool_size=50` and `max_overflow=100`, allowing the app to handle many concurrent database connections without crashing. It also uses `pool_pre_ping=True` to test connections before using them, preventing errors if the database restarts.
*   **`SessionLocal = sessionmaker(...)`**: A factory for creating new database sessions.
*   **`Base = declarative_base()`**: The base class that all ORM models inherit from.
*   **`create_db_and_tables()`**: Called on application startup. It takes the `Base` metadata and ensures all tables exist in the PostgreSQL database.
*   **`get_db()`**: A FastAPI dependency function (generator). It yields a new `SessionLocal` instance for a single HTTP request and guarantees the session is closed in a `finally` block when the request completes, preventing connection leaks.

## 3. Database Schema (`models.py`)

This file contains the SQLAlchemy ORM models, defining the exact structure of the PostgreSQL database tables.

### Tables and their Purpose:
*   **`SystemSettings`**: Stores dynamic, system-wide configuration overrides (key/value pairs) in the database for production environments.
*   **`User`**: Stores user accounts. It handles both traditional email/password logins (`hashed_password`) and OAuth logins. It tracks `sync_status` to determine if a user's background jobs are currently running.
*   **`Connector`**: A critical table for integrations. It stores OAuth tokens (`encrypted_access_token`, `encrypted_refresh_token`) per user for specific services like `google_drive`, `onedrive`, and `gmail`. It also tracks service-specific metadata like `delta_token` to efficiently fetch only new changes since the last sync.
*   **`IngestionRule`**: Stores user-defined rules for file ingestion (e.g., "Exclude folders named 'Archive'").
*   **`SyncedFile`**: A master list of all file IDs that a user has explicitly chosen to sync from their cloud drives.
*   **`PendingUpdate`**: A staging table. When the background tasks detect a change in Google Drive or OneDrive (e.g., a file was modified), a record is created here. The user must review these in the UI before the system applies the changes.
*   **`IndexedFile`**: Tracks the exact state of files ingested into the Qdrant vector database. It stores the `source_type` (manual, Google Drive, URL), the file size, the `chunk_count` (how many text chunks were sent to Qdrant), and the `minio_path` (where the raw file is stored in MinIO).
*   **`ChatSession`, `ChatMessage`, `ChatCitation`**: Core tables for the AI features. They store the conversation history. `ChatCitation` is specifically used to link an LLM's answer back to the exact source document, storing a `chunk_content` preview and highlight coordinates.
*   **`FocusSession`, `FocusTemplate`**: Supports the "Focus Mode" feature, allowing users to restrict the LLM's context to a specific subset of files.
*   **`ShareLink`, `ShareAccessLog`, `ShareComment`**: Manages the feature that allows users to create public, read-only (or commentable) links to specific chat sessions.

## 4. FastAPI Entry Point (`main.py`)

This is the massive orchestrator file that stitches everything together and exposes the API.

### Core Architecture:
*   **Initialization**: It initializes the FastAPI `app`, the `qdrant_client`, the `minio_client`, and the `redis_client` using the values from `config.py`. It also pre-loads local machine learning models (`SentenceTransformer` and `CLIPModel`) for vector embeddings.
*   **`on_startup()` Event**: When the server boots, it calls `init_qdrant()` to ensure vector collections exist and `create_db_and_tables()` to ensure SQL tables exist.
*   **`refresh_session_middleware`**: A custom HTTP middleware. On every request, it intercepts the `session_token` cookie. If the token is valid, it generates a brand new token with an expiration pushed out by 2 hours and attaches it to the response. This implements a "sliding session" so active users are never randomly logged out.

### Key API Endpoints & Functions:
*   **`/sync/stop`**: A critical control endpoint. It updates the user's `sync_status` to 'cancelling' in the database. It then uses Celery's `control.revoke()` to aggressively terminate any running background tasks for that user (by task ID or by scanning all active tasks). Finally, it clears the Redis progress tracker.
*   **`/drive/check-updates` & `/onedrive/check-updates`**: Called when a user opens the integration UI. It checks if the user has a valid OAuth `Connector`. If so, it triggers the `delta_drive_sync_task` or `delta_onedrive_sync_task` Celery workers to silently fetch new changes in the background.
*   **`/google/notifications`**: A Webhook receiver. Google Drive sends POST requests here whenever a user's file changes. The function looks up the user by `x_goog_channel_id` and triggers a background delta sync.
*   **`/progress/stream` (Server-Sent Events)**: Uses `redis_client.pubsub()`. It subscribes to a Redis channel named `progress:{user_email}`. It runs in an infinite `while True` loop, yielding messages directly to the frontend HTTP connection. This allows the UI to show real-time progress bars for ingestion without polling.

*(Note: AI, RAG, and core ingestion routes are delegated to other files which will be covered in immense detail in upcoming phases).*
