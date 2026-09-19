# Frontend Phase 5: UI Helpers & Remaining Components

This document details the remaining primary interface components, covering the main dashboard, specialized data explorers, and utility UI components.

## 1. Central Navigation & Explorers

### `Dashboard.js`
*   **Purpose:** Serves as the landing page after a successful login.
*   **Key Features:**
    *   Presents a grid of "Cards" that act as quick links to the main application areas: Chat Assistant, Data Source, Email Explorer, Google Drive, OneDrive, and Explorer.
    *   Includes placeholder stat cards (Files Indexed, Active Connections, Chat Sessions) intended for future implementation.

### `ExplorerView.js`
*   **Purpose:** A high-level overview of the semantic understanding the AI has extracted from the user's documents.
*   **Key Features:**
    *   Fetches from the `/tags` endpoint.
    *   Displays two main tag clouds: **Key Topics** and **Project Names**.
    *   Clicking a tag triggers an `onTagClick` prop, likely used to instantly search or filter documents based on that concept.

### `EmailExplorer.js`
*   **Purpose:** A dedicated interface for browsing and syncing connected Gmail data.
*   **Key Features:**
    *   **Categorization:** Tabs for INBOX, SENT, STARRED, and SPAM.
    *   **Threading:** Uses a `useMemo` hook to group individual email objects into distinct threads based on their `threadId` before passing them to `EmailThreadNode`.
    *   **Bulk Actions:** Provides powerful "Sync All" and "De-sync All" buttons.
    *   **Pagination:** Implements standard Next/Previous token-based pagination.

## 2. Utility UI & Access Control

### `PermissionGate.js`
*   **Purpose:** An access-control wrapper component used to protect routes or UI sections that depend on third-party OAuth connections.
*   **Key Features:**
    *   Checks the `/auth/connectors/status` endpoint.
    *   If the user lacks the `requiredService` (e.g., `google_drive`), it blurs the `children` components and displays a prominent "Connection Required" modal.
    *   Provides a direct button to initiate the OAuth flow for that specific missing service.

### `ShareViewer.js`
*   **Purpose:** The public-facing component for viewing a chat session shared via `ChatShare.js`.
*   **Key Features:**
    *   **Routing:** Driven by a `shareToken` URL parameter.
    *   **Access Control:** If the backend returns a 401, it prompts the user with a password input form before granting access.
    *   **Interactive Comments:** If the share allows comments, it renders a discussion thread at the bottom of the chat and provides a form to submit new comments (requiring an author name).

### `UpdateNotification.js`
*   **Purpose:** A non-intrusive, toast-style notification component.
*   **Key Features:**
    *   Alerts the user when background polling detects changes on synced cloud drives.
    *   Summarizes the changes (e.g., "2 new, 1 modified").
    *   Auto-hides after a delay (`autoHideDelay`), but pauses the hide timer on mouse hover.
    *   Can be expanded to show a preview list of up to 5 affected files.
