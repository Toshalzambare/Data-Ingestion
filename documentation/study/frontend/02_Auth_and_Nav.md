# Frontend Phase 2: Authentication & Navigation

This document details the components responsible for user access, profile management, and global application navigation.

## 1. Authentication Components

### `Login.js`
*   **Purpose:** Provides a unified interface for both User Login and Account Registration.
*   **Key Features:**
    *   **Dual Mode:** Uses state (`isLoginMode`) to toggle between login and signup forms within the same card.
    *   **Validation:** Contains robust client-side validation for emails, username length, and password strength requirements.
    *   **Google OAuth:** Includes a dedicated "Login with Google" button that redirects to the backend's `/auth/google/login` endpoint.

### `ForgotPassword.js` & `ResetPassword.js`
*   **Purpose:** Manages the secure, multi-step password recovery flow.
*   **Flow in `ForgotPassword.js`:**
    1.  User submits email.
    2.  Backend sends a 6-digit OTP.
    3.  User inputs OTP. Upon success, a `resetToken` is generated and appended to the URL.
*   **Flow in `ResetPassword.js`:**
    1.  Reads the `resetToken` and `email` from the URL.
    2.  Provides a UI with a live password strength meter to enter a new password.
    3.  Submits the token and new password to the backend to complete the reset.

## 2. Navigation Components

### `NavigationMenu.js`
*   **Purpose:** The primary application sidebar/hamburger menu.
*   **Key Features:**
    *   **Responsive:** Operates as a slide-out overlay on smaller screens or a persistent menu.
    *   **Routing:** Maps pathname states to active views (e.g., `/dashboard`, `/chat`, `/connections`) and manages the navigation transitions.
    *   **User Context:** Displays the `currentUser` avatar and name. Includes a dropdown to open the `UserProfile` modal or sign out.
    *   **Badges:** Displays dynamic notification badges (e.g., `pendingUpdateCount` on the Google Drive tab).

### `NavigationControls.js`
*   **Purpose:** A compact top-bar component providing browser history controls and quick links.
*   **Key Features:**
    *   **History Sync:** Uses `useNavigate` and `window.history` to provide "Back" and "Forward" buttons.
    *   **Breadcrumbs:** Displays the current readable path (e.g., `/chat` becomes "Chat").
    *   **Keyboard Shortcuts:** Implements global event listeners for power users:
        *   `Alt + Left Arrow`: Go Back
        *   `Alt + Right Arrow`: Go Forward
        *   `Alt + H`: Home / Dashboard

## 3. User Settings

### `UserProfile.js`
*   **Purpose:** A comprehensive modal interface for managing user data and application preferences.
*   **Architecture:** Split into three distinct tabs managed by the `activeTab` state:
    1.  **My Profile:** Allows editing of Name, Mobile Number, and Password changes via the `/auth/me` endpoints.
    2.  **Connectors:** Displays OAuth integrations (Google Drive, Gmail, Google Calendar, OneDrive). Allows the user to connect or disconnect from these external data sources.
    3.  **Model:** Fetches available AI models from the backend and allows the user to switch the active LLM context (e.g., switching from Llama3 to GPT-4).
