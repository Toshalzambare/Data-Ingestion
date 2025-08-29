# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a Data Ingestion and Knowledge Hub application with a React frontend and FastAPI backend. The system integrates with Google Drive and Gmail for document ingestion, uses vector databases (Qdrant) for semantic search, and employs Celery for asynchronous task processing.

## Tech Stack

### Backend
- **Framework**: FastAPI with Uvicorn server
- **Database**: PostgreSQL with SQLAlchemy ORM
- **Migrations**: Alembic
- **Task Queue**: Celery with Redis broker
- **Vector DB**: Qdrant for semantic search
- **Object Storage**: MinIO
- **AI/ML**: Google Generative AI, Sentence Transformers, CLIP models, Whisper
- **Auth**: JWT with Google OAuth integration

### Frontend
- **Framework**: React 19.1.1 (Create React App)
- **Key Libraries**: @microsoft/fetch-event-source for SSE

## Development Commands

### Frontend (from `frontend/` directory)
```bash
npm install          # Install dependencies
npm start           # Start dev server (port 3000)
npm test            # Run tests
npm run build       # Build for production
```

### Backend (from `backend/` directory)
```bash
# Setup virtual environment
python -m venv venv
venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# Database migrations
alembic upgrade head    # Apply migrations
alembic revision --autogenerate -m "description"  # Create new migration

# Run services
uvicorn main:app --reload --port 8000  # Start API server
celery -A celery_worker worker --loglevel=info  # Start Celery worker

# For Windows Celery:
celery -A celery_worker worker --loglevel=info --pool=gevent
```

### Required Services
Start these before running the application:
- PostgreSQL (port 5432)
- Redis (port 6379)
- Qdrant (port 6333)
- MinIO (port 9000)

## Architecture Overview

### Backend Structure
- `main.py`: FastAPI application entry point with routes and middleware
- `models.py`: SQLAlchemy database models (User, IngestionRule, SyncedFile, PendingUpdate)
- `database.py`: PostgreSQL connection and session management
- `celery_worker.py`: Asynchronous task definitions for file/email ingestion
- `google_services.py`: Google Drive API integration
- `gmail_services.py`: Gmail API integration
- `ingest.py`: Document processing and vector embedding logic
- `retrieval.py`: Query decomposition and semantic search
- `security.py`: JWT and encryption utilities
- `llm_services.py`: LLM service integrations

### Frontend Structure
- `App.js`: Main application component with routing and global state
- `ExplorerView.js`: File explorer interface
- `EmailExplorer.js`: Email browsing interface
- `DriveManagement.js`: Google Drive sync management
- `FileSelection.js`: File selection with progress tracking
- `ConnectionsDashboard.js`: Service connections management
- `FocusTray.js`: Active file focus mode UI

### Database Schema
The application uses PostgreSQL with these main tables:
- **users**: User accounts with encrypted Google tokens
- **synced_files**: Master list of synced file IDs per user
- **pending_updates**: Staging area for Drive changes awaiting approval
- **ingestion_rules**: User-defined sync rules and filters

### API Authentication
- JWT-based session management with httponly cookies
- Automatic session refresh middleware (2-hour expiry)
- Google OAuth integration for Drive/Gmail access

## Environment Variables
Required `.env` file in backend directory:
```
POSTGRES_USER=
POSTGRES_PASSWORD=
POSTGRES_DB=
JWT_SECRET_KEY=
```

## Key Features
- Google Drive and Gmail integration with selective sync
- Real-time progress tracking via Server-Sent Events (SSE)
- Vector-based semantic search using Qdrant
- Asynchronous document processing with Celery
- Multi-modal support (text, images, documents)
- Focus mode for targeted file querying