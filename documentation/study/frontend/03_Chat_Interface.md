# Frontend Phase 3: Chat Interface (Features & Focus)

This document details the components that provide advanced chat functionalities, including exporting conversations, sharing chats externally, and managing "Focus Mode" document contexts.

## 1. Chat Export & Sharing

### `ChatExport.js`
*   **Purpose:** Allows users to download their chat histories in multiple formats.
*   **Key Features:**
    *   **Format Support:** Connects to the backend (`/export-formats`) to support HTML (default/best for PDF), JSON, Markdown, CSV, DOCX, and Excel.
    *   **Bulk Mode:** Can export multiple chat sessions simultaneously. Bulk exports are automatically zipped by the backend.
    *   **Customization:** Users can toggle the inclusion of Citations, Timestamps, Focus File lists, Metadata, and choose between Dark/Light themes for HTML exports.
    *   **UI:** Shows a simulated progress bar during the asynchronous export process and auto-triggers the browser download once the Blob is received.

### `ChatShare.js`
*   **Purpose:** Generates secure, public or semi-public URLs to share specific chat sessions.
*   **Key Features:**
    *   **Link Generation:** Creates a share URL with highly customizable security settings:
        *   Expiration (1hr, 24hrs, 7 days, 30 days, or Never).
        *   Maximum view limits.
        *   Password protection (optional).
    *   **QR Code:** Automatically generates a QR code via a free external API (`api.qrserver.com`) for easy mobile scanning of the share link.
    *   **Management:** Contains a tab to view "Existing Shares" for the current chat, showing their active status, view counts, and providing a button to manually revoke access.

## 2. Focus Mode Management

### `FocusTray.js`
*   **Purpose:** A compact UI element (tray) typically rendered above or below the chat input box.
*   **Key Features:**
    *   Displays a list of "pills" representing the files currently selected for context.
    *   Provides quick actions: "Clear" all files, remove individual files (×), and a main toggle button to "Start Focus" or "Stop Focus".
    *   When no files are selected, it acts as a hint: *"Searching all documents. Click 📌 on a citation to focus the chat."*

### `FocusModeManager.js`
*   **Purpose:** A comprehensive modal interface for power users to manage and organize their document contexts.
*   **Architecture & Tabs:**
    1.  **Current Session:** Shows active files. Supports Drag-and-Drop to remove files. Allows saving the current exact combination of files as a reusable "Template".
    2.  **Templates:** Lists saved file combinations. Users can load these templates instantly into their active focus context.
    3.  **History:** Displays recent focus sessions (pulled from chat history), allowing users to easily restore a past combination of documents they were querying.
    4.  **Statistics:** Displays global usage stats, such as total focus sessions, total files used, and a top-10 list of the "Most Used Files" across all sessions.
