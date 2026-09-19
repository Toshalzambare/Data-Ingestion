# Frontend Phase 1: Core & State Management

This document details the core entry points and global state management systems of the React frontend.

## 1. Entry Point: `index.js`
**Location:** `src/index.js`
*   **Purpose:** The main entry point for the React application.
*   **Functions & Behavior:**
    *   Creates the React root using `ReactDOM.createRoot`.
    *   Wraps the entire application in `<React.StrictMode>` (for development warnings) and `<BrowserRouter>` (enabling client-side routing via React Router DOM).
    *   Imports the global stylesheet (`index.css`) and renders the `<App />` component.

## 2. Global State: `AppStateContext.js`
**Location:** `src/AppStateContext.js`
*   **Purpose:** Provides a centralized Context API to manage global state variables that need to be accessed by deeply nested components, preventing "prop drilling".
*   **Core State Managed:**
    *   `syncProgress`, `syncMessage`, `isSyncing`: Tracks the status of background ingestion tasks.
    *   `activeFiles`, `isFocusMode`, `focusModeHistory`: Tracks the active focus mode (Q&A constrained to specific documents).
    *   `chatSessions`, `currentChatId`, `messages`: Manages chat history and current conversation context.
*   **Key Functions:**
    *   `AppStateProvider`: The Context provider component that wraps parts of the app. It initializes state by checking `sessionStorage` (so state survives page refreshes).
    *   `updateState(key, value)` & `batchUpdateState(updates)`: Helper functions to easily modify the global state.
    *   `clearState()`: Resets all state values (useful on logout).
    *   `useAppState()`: A custom hook to consume the context easily in any component.

## 3. The Main Application Shell: `App.js`
**Location:** `src/App.js`
*   **Purpose:** The central orchestrator of the application. It acts as the primary layout wrapper, router, and the heavy-lifter for chat API communication.
*   **Key Characteristics:**
    *   **Massive Component:** It is a very large file (~2100 lines) handling routing, API wrapper utilities, and the core chat messaging logic.
    *   **State Management:** Holds significant local state related to routing, modals (share/export/focus manager), and SSE (Server-Sent Events) streaming.
*   **Key Functions & Workflows:**
    *   `apiCall()`: A robust wrapper around the native `fetch` API that handles retries (exponential backoff) and automatically includes credentials.
    *   `fetchChatSessions()`, `saveChatSession()`, `saveMessage()`: Backend API communication functions wrapped in `useCallback` to manage the chat history database.
    *   `handleSend(query)`: The most complex function in the file. It sends user queries to the backend, opens a Server-Sent Events (SSE) connection using `@microsoft/fetch-event-source`, and streams the AI's response chunk-by-chunk into the UI to create a "typing" effect.
    *   **Focus Mode Logic:** Functions like `toggleFocusMode()` and `handleAddFileToFocus()` manage passing specific document contexts to the LLM backend.
    *   **Routing:** Uses `<Routes>` and `<Route>` to render different views (`/dashboard`, `/chat`, `/connections`, `/login`) based on the URL path.

## 4. Global Styles (`index.css` & `App.css`)
**Location:** `src/index.css`, `src/App.css`
*   **Purpose:** `index.css` provides base HTML/body resets and font imports. `App.css` provides layout specific styling for the main application shell, grid systems, and core UI components.

---
*Summary: The frontend relies on a monolithic `App.js` for orchestration and API communication, while `AppStateContext.js` provides global persistence across component unmounts and page reloads.*
