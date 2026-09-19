# Frontend Phase 4: Data Management & Integrations

This document covers the components responsible for ingesting files, connecting to cloud drives (Google Drive, OneDrive), and managing synchronization updates.

## 1. Core Dashboards

### `ConnectionsDashboard.js`
*   **Purpose:** The central hub for manual file ingestion and viewing synced cloud sources.
*   **Key Features:**
    *   **Manual Uploads:** Supports drag-and-drop or file picker uploads for a wide array of file types (PDF, text, office docs, images, code files, etc.). Uploads are batched (up to 15 at a time) and sent concurrently to the `/upload` endpoint.
    *   **URL Ingestion:** Provides a simple input to submit web URLs to the `/ingest_url` endpoint.
    *   **Synced Trees:** Renders collapsible lists of files synced from Google Drive and OneDrive using `FileNode` components.
*   **State Management:** Tracks global syncing status (`isSyncing`, `activeTaskId`) via props passed down from `App.js`.

### `DriveManagement.js` & `OneDriveManagement.js`
*   **Purpose:** Wrapper components that provide tabbed interfaces for managing specific cloud drive connections.
*   **Key Features:**
    *   **Tabs:** Divides functionality into "File Selection" and "File Updates".
    *   **Delta Sync Trigger:** Upon mounting, these components proactively ping the backend (e.g., `/drive/check-updates`) to detect if any files have been changed on the cloud since the last sync.

## 2. File Selection & Tree View

### `FileSelection.js` (and `OneDriveFileSelection.js`)
*   **Purpose:** Provides a comprehensive, searchable file tree for users to choose which cloud files should be synced to the local database.
*   **Key Features:**
    *   **Tree Architecture:** Fetches the full folder/file tree from the backend and builds a recursive map (`itemMap`).
    *   **Smart Checkboxes:** Implements a cascading selection logic. Selecting a folder automatically selects all descendant files. Folder checkboxes support an "indeterminate" state if only some children are selected.
    *   **Search:** Includes a fast, client-side filter (`filteredDriveTree`) that recursively searches folder and file names.
    *   **Sync Execution:** Clicking "Sync Selections" sends the array of selected file IDs to the backend, triggering ingestion tasks.

## 3. Update Management

### `FileUpdates.js` (and `OneDriveFileUpdates.js`)
*   **Purpose:** A detailed interface for reviewing and acting upon changes detected in connected cloud drives.
*   **Key Features:**
    *   **Categorization:** Organizes updates into collapsible sections based on the date the change occurred (Today, Yesterday, Older).
    *   **Change Types:** Visually distinguishes updates using icons and colors for various states:
        *   ➕ Added (Green)
        *   ✏️ Modified (Yellow)
        *   🗑️ Deleted (Red)
        *   ♻️ Restored (Cyan)
        *   ✒️ Renamed (Purple)
        *   📁 Moved (Orange)
    *   **Actions:** Users can filter the list by change type, select multiple updates, and choose to either "Accept" (triggers a sync of those changes) or "Ignore" them.
