# Frontend Architecture & Concepts Overview

This document provides a high-level overview of the technologies, libraries, and design patterns used in the React frontend of the Data Ingestion application.

## 1. Core Technologies
*   **React 19:** The UI is built using React (specifically version 19.1.1). It utilizes functional components and React Hooks (`useState`, `useEffect`, `useContext`, `useRef`, etc.) extensively for state management and side effects.
*   **React Router DOM (v7):** Used for client-side routing, enabling navigation between different views (e.g., Dashboard, Login, Chat, Settings) without full page reloads.
*   **Create React App (CRA):** The project is scaffolded using `react-scripts`, providing out-of-the-box Webpack bundling, Babel transpilation, and testing setup.

## 2. Key Libraries & Utilities
*   **`@microsoft/fetch-event-source`:** This library is used for Server-Sent Events (SSE). It's crucial for the application's chat interface, allowing the frontend to receive real-time, streaming text responses from the AI backend (LLM streaming).
*   **CSS:** Styling is handled via standard CSS files imported directly into components (e.g., `App.css`, `Login.css`).

## 3. Architecture & State Management
*   **Context API:** The application uses React Context (`AppStateContext.js`) to manage global state that needs to be accessed by deeply nested components, avoiding prop drilling.
*   **Component Structure:** The UI is broken down into specific feature components:
    *   **Authentication Flow:** `Login.js`, `ForgotPassword.js`, `ResetPassword.js`
    *   **Core UI Layout:** `NavigationMenu.js`, `NavigationControls.js`
    *   **Data Integration/Management:** Components for managing connected drives (Google Drive, OneDrive) and selecting files (`DriveManagement.js`, `OneDriveManagement.js`, `FileSelection.js`).
    *   **Chat Interface:** A highly interactive chat system with focus modes (`ChatExport.js`, `ChatShare.js`, `FocusModeManager.js`).

## 4. Design Patterns
*   **Component-Based Architecture:** Encapsulating HTML (JSX), CSS, and Javascript logic into reusable pieces.
*   **Controlled Components:** React state dictates the value of input fields (e.g., in forms and chat inputs).
*   **Streaming Data:** Handling chunked HTTP responses for a fluid "typing" effect in AI chats.

## Phase 4: Backend Documentation Structure

We will document the backend codebase in the following logical phases to ensure thorough understanding without overwhelming the context limit.

### [Phase 4.1] Core Configuration & Database
- `main.py` (FastAPI entry point)
- `config.py` (Environment & settings)
- `database.py` (SQLAlchemy setup)
- `models.py` (Database schema)

### [Phase 4.2] Authentication & Security
- `auth_routes.py` (Auth endpoints)
- `auth_service.py` (Auth business logic)
- `auth_dependencies.py` (FastAPI dependencies for protected routes)
- `security.py` & `password_utils.py` (Hashing & JWTs)

### [Phase 4.3] Ingestion & Task Management
- `ingest.py` (Data processing pipeline)
- `celery_worker.py` (Background task definitions)
- `progress_tracker.py` (Redis-based SSE progress tracking)

### [Phase 4.4] Integrations & Services
- `google_services.py` & `gmail_services.py` (Google APIs)
- `onedrive_routes.py` & `onedrive_services.py` (Microsoft Graph API)
- `connector_service.py` (OAuth connection management)

### [Phase 4.5] LLM & Retrieval
- `llm_services.py` & `model_management.py` (Ollama/LLM interaction)
- `retrieval.py` & `retrieval_v2.py` (RAG logic and vector search)
- `share_links.py` & `export_service.py` (Chat sharing and exporting)

### [Phase 4.6] System Resilience & Monitoring
- `cache_manager.py` (Redis caching)
- `circuit_breaker.py` & `rate_limiting.py` (API protection)
- `feature_flags.py`, `health_checks.py`, `monitoring.py` (Observability)

## User Review Required
Does this structure for documenting the backend look good? I will proceed with Phase 4.1 (Core Configuration & Database) once approved.

---
*This file will serve as the conceptual foundation as we dive into individual files and document their specific functions.*
