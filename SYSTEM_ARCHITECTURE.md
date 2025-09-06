# System Architecture Documentation

## Overview

This is a comprehensive data ingestion and AI-powered knowledge management system built with a modern microservices architecture. The system allows users to connect multiple data sources (Google Drive, OneDrive, Gmail), automatically ingest and process content, and interact with the data through intelligent chat interfaces.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        Frontend (React)                         │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐ │
│  │   General Chat  │  │ Research Mode   │  │ Drive Management│ │
│  │   Interface     │  │   Interface     │  │    Interface    │ │
│  └─────────────────┘  └─────────────────┘  └─────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                                │
                     ┌──────────▼──────────┐
                     │    Nginx Proxy     │ (Production)
                     │   Load Balancer    │
                     └──────────┬──────────┘
                                │
┌─────────────────────────────────────────────────────────────────┐
│                      Backend API (FastAPI)                      │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐ │
│  │  Authentication │  │  Data Ingestion │  │   AI/LLM        │ │
│  │     Routes      │  │     Routes      │  │   Services      │ │
│  └─────────────────┘  └─────────────────┘  └─────────────────┘ │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐ │
│  │   Chat Routes   │  │  Drive Services │  │ Progress        │ │
│  │   & Sessions    │  │   & Connectors  │  │ Tracking        │ │
│  └─────────────────┘  └─────────────────┘  └─────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                                │
                ┌───────────────┼───────────────┐
                │               │               │
    ┌───────────▼──┐    ┌──────▼─────┐    ┌───▼────────┐
    │ Celery Worker│    │   Redis    │    │PostgreSQL │
    │   (Tasks)    │    │  (Cache)   │    │ Database   │
    └──────────────┘    └────────────┘    └────────────┘
                │
        ┌───────┼───────┐
        │               │
   ┌────▼─────┐    ┌───▼──────┐
   │  Qdrant  │    │  MinIO   │
   │ (Vector  │    │(Object   │
   │Database) │    │Storage)  │
   └──────────┘    └──────────┘

    External Services:
   ┌─────────────┐  ┌─────────────┐  ┌─────────────┐
   │Google Drive │  │  OneDrive   │  │   Gmail     │
   │    API      │  │     API     │  │    API      │
   └─────────────┘  └─────────────┘  └─────────────┘
```

---

## Backend Architecture

### Core Components

#### 1. **main.py** - FastAPI Application Core
- **Purpose**: Central application entry point and API routing hub
- **Key Dependencies**: 
  - FastAPI, SQLAlchemy, Celery, Redis, Qdrant, MinIO
  - Google APIs, Authentication services, LLM services
- **Deployment Requirements**:
  - Environment variables for all service connections
  - SSL certificates for HTTPS in production
  - CORS configuration for frontend domains
- **Interactions**:
  - Orchestrates all API routes and middleware
  - Manages SSE (Server-Sent Events) for real-time progress updates
  - Handles authentication and user session management

#### 2. **database.py** - Database Layer
- **Purpose**: PostgreSQL database connection and session management
- **Key Dependencies**: SQLAlchemy, psycopg2-binary
- **Deployment Requirements**:
  - PostgreSQL server (containerized or hosted)
  - Connection pooling configuration for high concurrency
  - Database migration scripts (Alembic)
- **Interactions**:
  - Provides database sessions to all services
  - Manages connection pooling (50 connections + 100 overflow)

#### 3. **models.py** - Database Models
- **Purpose**: SQLAlchemy ORM models for all entities
- **Key Models**:
  - User, Connector, SyncedFile, PendingUpdate
  - ChatSession, ChatMessage, ChatCitation
  - ShareLink, FocusSession, SystemSettings
- **Deployment Requirements**:
  - Database schema migrations via Alembic
  - Index optimization for query performance
- **Interactions**:
  - Used by all services for data persistence

#### 4. **auth_service.py** - Authentication System
- **Purpose**: Handle user authentication, OAuth, and session management
- **Key Dependencies**: python-jose, cryptography, google-auth-oauthlib
- **Deployment Requirements**:
  - OAuth credentials for Google services
  - JWT secret keys (production-grade)
  - SSL for secure cookie transmission
- **Interactions**:
  - Integrates with Google OAuth for user authentication
  - Manages user sessions and API tokens

#### 5. **celery_worker.py** - Background Task Processing
- **Purpose**: Asynchronous task execution for heavy operations
- **Key Dependencies**: Celery, Redis
- **Deployment Requirements**:
  - Redis broker configuration
  - Separate worker processes (scalable)
  - Task monitoring and error handling
- **Tasks Include**:
  - File ingestion and processing
  - Drive synchronization
  - Email processing
  - Bulk operations

#### 6. **ingest.py** - Content Processing Engine
- **Purpose**: Process and vectorize various file types
- **Key Dependencies**: 
  - LangChain, transformers, sentence-transformers
  - Document parsers (docx, pdf, pptx, etc.)
- **Deployment Requirements**:
  - GPU support for ML models (optional but recommended)
  - Sufficient memory for large document processing
  - File storage for temporary processing
- **Supported Formats**:
  - Documents: PDF, DOCX, PPTX, TXT
  - Images: JPG, PNG, SVG
  - Archives: ZIP, RAR
  - Web content: HTML, URLs

#### 7. **google_services.py** - Google Integration
- **Purpose**: Google Drive and Gmail API integration
- **Key Dependencies**: google-api-python-client, google-auth
- **Deployment Requirements**:
  - Google Cloud Console project setup
  - OAuth 2.0 credentials configuration
  - Webhook endpoints for real-time updates
- **Capabilities**:
  - File listing, downloading, deletion
  - Delta sync for incremental updates
  - Real-time change notifications

#### 8. **onedrive_services.py** - Microsoft Integration
- **Purpose**: OneDrive API integration
- **Key Dependencies**: Microsoft Graph API
- **Deployment Requirements**:
  - Azure App Registration
  - Microsoft Graph API permissions
- **Capabilities**:
  - File synchronization
  - Delta change tracking
  - Folder management

#### 9. **retrieval.py & retrieval_v2.py** - AI Query Processing
- **Purpose**: Intelligent document search and retrieval
- **Key Dependencies**: Qdrant, sentence-transformers, OpenAI
- **Deployment Requirements**:
  - Vector database (Qdrant) configuration
  - LLM API keys (Google Gemini, OpenAI)
  - Sufficient compute for embeddings
- **Features**:
  - Semantic search across documents
  - Context-aware responses
  - File-focused research mode

#### 10. **llm_services.py** - Language Model Integration
- **Purpose**: Interface with various LLM providers
- **Key Dependencies**: google-generativeai, requests
- **Deployment Requirements**:
  - API keys for LLM services
  - Rate limiting configuration
  - Fallback model configuration
- **Supported Models**:
  - Google Gemini (primary)
  - OpenAI GPT (fallback)
  - Local Ollama models

### Data Storage Components

#### 11. **MinIO Object Storage**
- **Purpose**: Store raw files and processed content
- **Deployment Requirements**:
  - Persistent volume storage
  - Access key and secret key configuration
  - Network accessibility from backend services
- **Content Types**:
  - Original uploaded files
  - Processed document chunks
  - User profile images
  - Export files

#### 12. **Qdrant Vector Database**
- **Purpose**: Store document embeddings for semantic search
- **Deployment Requirements**:
  - Persistent storage for vector data
  - Memory allocation for vector operations
  - Network configuration for API access
- **Collections**:
  - `sources_text`: Text document embeddings
  - `sources_media`: Image/media embeddings

#### 13. **Redis Cache & Message Broker**
- **Purpose**: Caching, session storage, and Celery message broker
- **Deployment Requirements**:
  - Persistent storage configuration
  - Memory allocation for caching
  - Security configuration (password protection)
- **Use Cases**:
  - User session caching
  - Task queue management
  - Real-time progress tracking

---

## Frontend Architecture

### Core Components

#### 1. **App.js** - Main Application Container
- **Purpose**: Root component managing global state and routing
- **Key Dependencies**: React Router, Context API
- **Deployment Requirements**:
  - Environment variables for API endpoints
  - Build optimization for production
- **Features**:
  - Authentication state management
  - Global progress tracking
  - Multi-screen navigation

#### 2. **ChatApp.js** - Chat Interface Hub
- **Purpose**: Dual-mode chat interface (General + Research)
- **Key Dependencies**: React hooks, SSE client
- **Features**:
  - Tab-based interface switching
  - Real-time message streaming
  - Context persistence

#### 3. **Dashboard.js** - User Dashboard
- **Purpose**: Main landing page with system overview
- **Features**:
  - Connection status display
  - Recent activity overview
  - Quick access to main features

#### 4. **DriveManagement.js & OneDriveManagement.js** - File Management
- **Purpose**: Interface for managing connected cloud storage
- **Key Dependencies**: Tree view components, file selection UI
- **Features**:
  - Hierarchical file browsing
  - Batch selection and synchronization
  - Real-time sync status updates
  - Pending updates management

#### 5. **EmailExplorer.js** - Gmail Integration Interface
- **Purpose**: Manage Gmail content ingestion
- **Features**:
  - Email thread visualization
  - Selective email processing
  - Bulk operations interface

#### 6. **ConnectionsDashboard.js** - Service Connection Management
- **Purpose**: Manage external service connections
- **Features**:
  - OAuth connection flows
  - Service status monitoring
  - Connection health checks

### Chat System Components

#### 7. **GeneralChatView.js** - General Chat Interface
- **Purpose**: Standard Q&A chat interface
- **Features**:
  - Message threading
  - Citation display
  - Export capabilities

#### 8. **ResearchChatView.js** - Research Mode Interface
- **Purpose**: Document-focused research interface
- **Features**:
  - File selection for focused analysis
  - Document previews
  - Research session management

#### 9. **ChatHistorySidebar.js** - Chat Session Management
- **Purpose**: Manage and navigate chat sessions
- **Features**:
  - Session listing and search
  - Chat renaming and deletion
  - Focus mode indicators

### Utility Components

#### 10. **UserProfile.js** - User Account Management
- **Purpose**: User settings and service connections
- **Features**:
  - Profile management
  - Service authentication
  - Account settings

#### 11. **ShareViewer.js** - Shared Content Display
- **Purpose**: Display shared chat sessions
- **Features**:
  - Public chat viewing
  - Read-only interface
  - Share link validation

---

## System Workflow & Data Flow

### 1. User Authentication Flow
```
User → Frontend Login → Backend Auth Service → Google OAuth → JWT Token → Frontend State Update
```

### 2. Data Ingestion Workflow
```
User Connects Service → OAuth Flow → Service API Connection → 
Background Sync Task → File Download → Content Processing → 
Vector Embedding → Storage (MinIO + Qdrant) → Progress Updates
```

### 3. Chat Query Processing
```
User Query → Frontend → Backend API → Query Analysis → 
Vector Search (Qdrant) → Context Retrieval → LLM Processing → 
Response Generation → Citation Extraction → Frontend Display
```

### 4. Real-time Updates Flow
```
Background Task → Progress Tracker → SSE Stream → 
Frontend Update → UI Progress Display
```

### 5. File Synchronization Flow
```
Service Webhook → Delta Sync Trigger → Changed Files Detection → 
Background Processing → Database Update → User Notification
```

---

## Deployment Architecture

### Development Environment
- **Frontend**: React dev server (port 3000)
- **Backend**: Uvicorn dev server (port 8000)
- **Services**: Docker Compose with local containers

### Production Environment

#### Container Configuration (Docker Compose)
```yaml
Services:
- nginx: Reverse proxy and load balancer
- backend: FastAPI application (2+ workers)
- celery_worker: Background task processor (2+ workers)  
- celery_beat: Task scheduler
- frontend: React application (built and served)
- postgres: Database server
- redis: Cache and message broker
- qdrant: Vector database
- minio: Object storage
```

#### Environment Variables Required
```
# Database
DATABASE_URL=postgresql://user:pass@postgres:5432/db
POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB

# Redis
REDIS_URL=redis://:password@redis:6379/0
REDIS_PASSWORD

# MinIO
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY, MINIO_SECRET_KEY

# Google Services
GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET
GOOGLE_REDIRECT_URI

# Microsoft Services  
MICROSOFT_CLIENT_ID, MICROSOFT_CLIENT_SECRET

# LLM Services
GEMINI_API_KEY
OPENAI_API_KEY

# Application
JWT_SECRET_KEY
ENVIRONMENT=production
```

#### Scaling Considerations
- **Backend**: Horizontal scaling with multiple FastAPI workers
- **Celery**: Separate worker pools for different task types
- **Database**: Read replicas for query scaling
- **Storage**: Distributed MinIO setup for high availability
- **Vector DB**: Qdrant clustering for large datasets

#### Security Requirements
- **HTTPS**: SSL/TLS certificates for all external communications
- **Authentication**: Secure JWT implementation with proper key rotation
- **API Keys**: Secure storage and rotation of service credentials
- **Network**: VPC/network isolation for internal services
- **Data**: Encryption at rest for sensitive data

#### Monitoring & Observability
- **Metrics**: Prometheus + Grafana for system monitoring
- **Logging**: Centralized logging with log aggregation
- **Health Checks**: Service health monitoring and alerting
- **Performance**: Application performance monitoring (APM)

#### Backup & Recovery
- **Database**: Automated PostgreSQL backups with point-in-time recovery
- **Object Storage**: MinIO backup and replication
- **Vector Data**: Qdrant backup and recovery procedures
- **Configuration**: Infrastructure as Code (IaC) for reproducible deployments

---

## API Endpoints Overview

### Authentication Endpoints
- `POST /login` - User authentication
- `POST /logout` - User logout
- `GET /auth/me` - Get current user
- `GET /auth/google` - Google OAuth initiation
- `GET /auth/callback` - OAuth callback handler

### Data Management Endpoints
- `POST /upload` - File upload
- `POST /ingest-url` - URL ingestion
- `GET /files` - List user files
- `DELETE /files/{file_id}` - Delete file
- `POST /sync` - Trigger synchronization

### Chat Endpoints
- `POST /ask` - Submit chat query
- `GET /chats` - List chat sessions
- `POST /chats` - Create new chat session
- `GET /chats/{chat_id}` - Get chat details
- `PUT /chats/{chat_id}` - Update chat session
- `DELETE /chats/{chat_id}` - Delete chat session

### Service Integration Endpoints
- `GET /drive/files` - List Google Drive files
- `POST /drive/sync` - Sync Google Drive
- `GET /drive/pending-updates` - Get pending updates
- `GET /onedrive/files` - List OneDrive files
- `POST /onedrive/sync` - Sync OneDrive
- `GET /email/threads` - List Gmail threads

### Progress & Status Endpoints
- `GET /progress/stream` - SSE progress updates
- `POST /progress/stop` - Stop current operation
- `GET /health` - System health check

---

## Technology Stack Summary

### Backend Technologies
- **Framework**: FastAPI (Python)
- **Database**: PostgreSQL with SQLAlchemy ORM
- **Task Queue**: Celery with Redis broker
- **Vector Database**: Qdrant
- **Object Storage**: MinIO
- **Caching**: Redis
- **AI/ML**: Sentence Transformers, Google Gemini, OpenAI
- **Authentication**: JWT with Google OAuth

### Frontend Technologies
- **Framework**: React 19.1.1
- **Routing**: React Router DOM 7.8.2
- **State Management**: React Context + Hooks
- **Real-time**: Server-Sent Events (SSE)
- **Styling**: CSS with custom design system

### Infrastructure Technologies
- **Containerization**: Docker + Docker Compose
- **Reverse Proxy**: Nginx
- **Monitoring**: Prometheus + Grafana
- **CI/CD**: GitHub Actions (configured)
- **Cloud**: Multi-cloud compatible (AWS, GCP, Azure)

---

## Performance & Scalability

### Current Capacity
- **Concurrent Users**: 100+ (configurable via worker scaling)
- **File Processing**: Parallel processing via Celery workers
- **Vector Search**: Sub-second search across 1M+ documents
- **Real-time Updates**: WebSocket-like SSE for instant feedback

### Scaling Strategies
- **Horizontal Backend Scaling**: Load balancer + multiple FastAPI instances
- **Worker Scaling**: Dedicated Celery workers for different task types
- **Database Scaling**: Read replicas and connection pooling
- **Caching Strategy**: Multi-level caching (Redis + application-level)
- **Storage Scaling**: Distributed MinIO cluster

---

This architecture provides a robust, scalable foundation for enterprise-grade data ingestion and AI-powered knowledge management, with clear separation of concerns and comprehensive deployment strategies.