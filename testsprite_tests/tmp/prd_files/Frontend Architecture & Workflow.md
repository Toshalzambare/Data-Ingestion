Knowledge Hub - Frontend Architecture & Workflow (v2)
1. Introduction & Core Philosophy
This document outlines the refactored frontend architecture. The frontend is a multi-screen React Single Page Application (SPA) designed for a fluid, highly interactive user experience. It uses a component-based structure, centralized state management, and permission-gated views to create a professional and intuitive interface.

2. System Architecture & File Structure
The new src directory structure promotes modularity and separation of concerns.

Root (App.js, index.js): The application entry point. App.js acts as the main router, orchestrating which screen is displayed and providing a global state context.

Global State (AppStateContext.js): A React Context provider that holds critical global state, such as the current user object and their list of active connectors. This makes session information available to all components without prop drilling.

Screens/Views: The application is now composed of multiple top-level screens:

Dashboard.js: The main landing page after login.

ChatApp.js: The container for the entire dual-mode chat experience.

DriveManagement.js & OneDriveManagement.js: Dedicated screens for managing each cloud service.

UserProfile.js: The screen for managing profile details and connectors.

Login.js, ForgotPassword.js, ResetPassword.js: The components for the authentication flow.

Chat Module (src/chat/): The chat feature is now its own self-contained module, further broken down into:

general/: Components specific to the General Chat tab.

research/: Components for the complex Research Mode workflow.

shared/: Reusable components used by both chat modes, like the FilePreviewModal.js and ChatHistorySidebar.js.

Permission Gating (PermissionGate.js): A higher-order component that wraps feature screens to enforce connection requirements.

3. Features & Workflows
3.1. User Onboarding & Session Management
User Flow:

Login/Registration: The user interacts with the Login.js or registration components. Upon successful authentication, the backend sends a secure HttpOnly cookie.

Global State Hydration: The main App.js component mounts. In a useEffect hook, it calls two backend endpoints: /users/me to get the current user object and /connectors/status to get a list of their active connections (e.g., ['google_drive', 'gmail']).

Context Provision: This user and connector information is placed into the AppStateContext. All child components now have access to this global state.

Navigation: The user interacts with the NavigationControls.js component to switch between different screens of the application.

3.2. The Profile & Connectors Hub (UserProfile.js)
User Flow:

The user navigates to the "Profile" screen. The UserProfile.js component is rendered.

It displays the user's information from the global context.

Connecting a Service: The user clicks "Connect" on the OneDrive card.

Behind the Scenes: This action redirects the browser to the backend's OAuth initiation URL. After the user approves the connection on the Microsoft site, the backend redirects them back to the /profile/connectors route on the frontend.

The UserProfile.js component then re-fetches the connector status, sees that 'onedrive' is now active, and updates the UI to show a "Connected" state.

3.3. Permission-Gated Views (PermissionGate.js)
User Flow:

A new user, who has not yet connected OneDrive, clicks on the "OneDrive Management" link in the navigation.

The Gatekeeper: The App.js router renders the OneDriveManagement.js component wrapped inside the PermissionGate component (e.g., <PermissionGate required="onedrive"><OneDriveManagement /></PermissionGate>).

The Check: The PermissionGate component consumes the AppStateContext and checks if the connectors array includes 'onedrive'.

The Gate UI: Since the connector is not found, the PermissionGate renders a blurred overlay with a dialog box prompting the user to connect the service, with a button that navigates them to the "Profile & Connectors" page. The OneDriveManagement component itself is never rendered.

3.4. The Refactored Chat App (ChatApp.js)
This component acts as the container for the entire chat experience.

User Flow:

The user navigates to the "Chat" screen. ChatApp.js is rendered.

It displays two tabs: "General" and "Research". The user selects a tab.

If "General" is selected: ChatApp.js renders the GeneralChatView.js component, which manages the simple, three-panel chat layout and its associated logic.

If "Research" is selected: ChatApp.js renders the ResearchChatView.js component. This is a complex, stateful component that manages the entire multi-stage research workflow, rendering different child components (FileSearchPanel.js, FocusModeInterface.js) based on the user's current stage in the process.

3.5. File Preview & Highlighting (FilePreviewModal.js)
System Flow:

Trigger: A user clicks a citation link from any of the citation panels (GeneralCitationPanel.js or FocusCitationPanel.js).

Data Fetching: The parent chat view component opens the FilePreviewModal.js and passes it the file_id and the highlight_text snippet. The modal immediately makes an API call to the backend's /files/preview/{file_id} endpoint.

Rendering & Highlighting:

While waiting, it displays a loading spinner.

Upon receiving the JSON response (containing the full document text and the start/end index of the snippet), the modal renders the full text.

It then uses a library or custom JavaScript logic to find the text range defined by the indices and wraps it in a <mark> HTML tag. CSS styles this tag with a bright, highlighted background, making the relevant text instantly visible to the user.