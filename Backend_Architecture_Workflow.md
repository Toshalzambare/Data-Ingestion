Knowledge Hub - Backend Architecture & Workflow (v2)
1. Introduction & Core Philosophy
This document outlines the refactored backend architecture for the Knowledge Hub. The system is designed as a secure, multi-tenant, service-oriented platform. It supports hybrid authentication, pluggable data connectors, and a sophisticated, dual-mode RAG chat pipeline. The architecture prioritizes security, modularity, and scalability, with a clear separation between the API layer, asynchronous workers, and data stores.

2. System Architecture & File Structure
The backend is logically organized into distinct services, reflected in the new file structure.

Core Application (main.py): The FastAPI application entry point, responsible for mounting routers and initializing the application.

Authentication (auth_routes.py, auth_service.py, password_utils.py, security.py): A dedicated module for handling all user registration, login (password & social), session management (JWTs), and password hashing.

Connectors (connector_service.py, google_services.py, onedrive_services.py, onedrive_routes.py, gmail_services.py): A pluggable system for managing connections and interactions with external data sources. Each service has its own module for API-specific logic.

Data Ingestion (ingest.py, celery_worker.py): The asynchronous pipeline for processing files. ingest.py contains the core logic, while celery_worker.py defines the background tasks.

RAG & AI (retrieval_v2.py, llm_services.py, model_management.py): The intelligence layer. retrieval_v2.py contains the advanced, dual-mode chat logic. llm_services.py interfaces with the chosen LLM, and model_management.py handles user-selectable models.

Database (database.py, models.py, alembic/): Defines the PostgreSQL connection, the SQLAlchemy models for all tables, and the Alembic migration scripts for schema versioning.

Features (share_links.py, export_service.py): Modules for specific application features like sharing and exporting chats.

3. Features & Workflows
3.1. Hybrid Authentication & User Management
This system provides a secure, independent user management system supporting both traditional and social logins.

User Flow & System Response:

User Registration: A user signs up via the frontend with a username, email, and password. The request hits auth_routes.py. The auth_service.py validates the data, uses password_utils.py to securely hash the password, and creates a new entry in the users table. An email verification link is then sent.

User Login: A user logs in with either their credentials or by clicking "Login with Google".

Behind the Scenes:

For password login, auth_service.py verifies the hashed password.

For Google login, the OAuth flow is handled, and the system finds or creates a user based on the Google email.

In both cases, upon success, the backend generates a secure JSON Web Token (JWT).

Session Management: This JWT is sent to the user's browser in a secure, HttpOnly cookie. For all subsequent requests, this cookie is automatically sent and validated by the auth_dependencies.py module to authorize the user.

3.2. The Pluggable Connectors System
This architecture allows users to grant permissions for specific services only when they choose to use them.

User Flow & System Response:

A user navigates to their "Profile & Connectors" page and clicks "Connect" on the OneDrive card.

The frontend redirects them to /auth/onedrive/login, handled by onedrive_routes.py.

The backend, using logic in onedrive_services.py, generates the Microsoft OAuth URL and redirects the user.

After the user grants permission, Microsoft redirects them back to our callback URL. The backend exchanges the authorization code for a refresh token.

The connector_service.py takes this token, encrypts it using functions from security.py, and saves it as a new record in the connectors table, linked to the user's ID.

The user is redirected back to the frontend, where the feature is now unlocked.

3.3. The Dual-Mode RAG Chat Pipeline (retrieval_v2.py)
This is the core intelligence of the application, now supporting selectable LLMs.

System Flow:

A request arrives at the chat endpoint in main.py. The payload includes the user's selected LLM from model_management.py.

The request is routed to retrieval_v2.py, which determines the user's intent:

General Chat: It executes the broad RAG pipeline across the entire knowledge base.

Research (Discovery): It executes the AI-Powered Multi-Step Search Strategy (Query Analysis -> HyDE -> Vector Search -> Re-ranking) to find relevant files.

Research (Focus Mode): It retrieves the FocusSession from the database and performs a direct RAG operation only on the files listed in that session.

The chosen LLM is invoked via llm_services.py to generate the final response.

The conversation and its citations are saved to the PostgreSQL database using the nested schema defined in models.py.

3.4. File Preview & Highlighting Service
System Flow:

The backend receives a GET request at /files/preview/{file_id}.

It determines the file's source (Google Drive, OneDrive, or local MinIO) from its metadata.

It calls the appropriate service (google_services.py or onedrive_services.py) to download the file's raw content.

It uses a document parsing library to extract the full plain text.

It performs a string search to find the character indices of the highlight_text query parameter within the full text.

It returns a JSON object containing the full text and the precise start/end location of the snippet.