# Frontend Phase 6: Helper Nodes

This document details the smaller, localized components used to render individual items within the various lists and tree views across the application.

## 1. File Tree Nodes

### `FileNode.js` & `OneDriveFileNode.js`
*   **Purpose:** Renders individual items within the synced files list on the `ConnectionsDashboard`.
*   **Key Features:**
    *   **Folder Expansion:** Clicking a folder triggers an API call (`/drive/synced-tree/${file.id}`) to lazily load and display its children.
    *   **Action Buttons:** Provides inline buttons to "Ingest" (sync) or "De-sync" a specific file. These actions trigger the global `isSyncing` progress bar handled in `App.js`.
    *   **Visual Status:** Uses CSS classes (`synced`, `not-synced`) to visually indicate if a file is currently ingested in the vector database.

### `SelectionFileNode.js` (and `OneDriveSelectionFileNode.js`)
*   **Purpose:** Renders nodes specifically for the `FileSelection` tree view.
*   **Key Features:**
    *   **Recursive Rendering:** Automatically renders its children if it's an open folder.
    *   **Checkbox Management:** Uses a `useRef` to properly set the HTML `<input type="checkbox">` property `indeterminate`. This is crucial for accurately representing folders where only *some* child files are selected.

## 2. Email Nodes

### `EmailNode.js`
*   **Purpose:** Renders a single email message within the `EmailExplorer`.
*   **Key Features:**
    *   **Parsing:** Contains helper functions to parse the 'From' header to extract the sender's name and email, generating an avatar with initials.
    *   **Actions:** Provides inline "Sync" and "De-sync" buttons specific to the `/emails` endpoints.
    *   **Date Formatting:** Smartly formats dates (e.g., showing just the time if today, "Yesterday", or the short date if older).

### `EmailThreadNode.js`
*   **Purpose:** Groups related `EmailNode` components together based on their Gmail `threadId`.
*   **Key Features:**
    *   If a thread has only one email, it renders just that `EmailNode`.
    *   If a thread has multiple emails, it renders the most recent one (the first in the array) and provides a "View Thread" button to expand and show the rest.
