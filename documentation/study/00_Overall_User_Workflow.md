# The Complete User Workflow & Feature Guide

Because this project is large, it's easy to forget all the specific features it has. If an interviewer asks, "Walk me through what a user can actually do in your application," this document provides the exact step-by-step journey of a user.

---

## 1. Onboarding & Authentication
The journey begins at the login screen.
*   **Sign Up / Log In:** The user creates an account using their email and password. The backend securely hashes the password using `bcrypt` and returns a JWT (JSON Web Token) to keep the user logged in without needing to re-enter their password.
*   **Persistent Session:** The frontend stores this token and automatically logs the user back in if they close the browser and return later.

---

## 2. Connecting Data Sources (The Integrations)
Once logged in, the user arrives at an empty dashboard. To make the AI useful, they must give it data. They have several options:

### A. Cloud Integrations
*   **Connect Google Drive:** The user clicks "Connect Google Drive". A popup appears asking for OAuth permissions. Once granted, the backend securely encrypts their refresh token.
*   **Connect Microsoft OneDrive:** The same OAuth flow exists for Microsoft OneDrive.
*   **Cloud File Browser:** The application renders a visual File Explorer that shows the user's *actual* Google Drive or OneDrive folders. The user can navigate through folders and place checkmarks next to the specific files or entire folders they want the AI to learn.
*   **Delta Sync:** The user doesn't have to manually click "Update" every day. The backend uses "Delta APIs" to automatically detect if the user modified or deleted a file on Google Drive, and instantly updates the AI's database to match.

### B. Manual Uploads & URLs
*   **Drag & Drop:** The user can drag and drop files directly from their computer into the browser. The system accepts almost anything: PDFs, Word documents, Excel spreadsheets, Images, Audio recordings, and even MP4 Videos.
*   **Web Scraping:** The user can paste a URL (e.g., a Wikipedia article), and the backend will automatically scrape the text from the website.

---

## 3. The Ingestion Experience (What the user sees while waiting)
*   **Real-Time Loading Bar:** As soon as the user clicks "Sync", a loading bar appears. Because the backend uses Celery and WebSockets (Server-Sent Events), the loading bar moves smoothly in real-time.
*   **Smart Priority:** The user will notice that their simple text files and PDFs finish syncing almost instantly, while their 4K videos take a few minutes. This is because the backend prioritizes lightweight files first so the user isn't stuck waiting.

---

## 4. The File Explorer (Data Management)
Once data is ingested, the user can navigate to the "Knowledge Base" or "File Explorer" tab.
*   **Unified View:** The user sees a unified list of all their data, regardless of whether it came from Google Drive, a local upload, or a website.
*   **AI Metadata Extraction:** When the user clicks on a file, they see a detailed sidebar. Instead of just seeing "File Size: 2MB", they see tags like **Authors**, **Project Names**, and **Key Topics**. The backend used an LLM to automatically read the document and generate these tags during upload.
*   **File Deletion:** The user can delete a file from the list. The backend guarantees that the file is wiped from the database, the Vector search engine, and the raw storage warehouse.

---

## 5. The Chat Interface (The Core AI Experience)
This is the main feature of the application. The user navigates to the Chat screen.

### Mode 1: General Knowledge Chat
*   The user asks a broad question: *"What is the company's work-from-home policy?"*
*   The system searches through **all** uploaded files across Google Drive, OneDrive, and local uploads to find the answer.
*   The AI streams the answer word-by-word onto the screen (like ChatGPT).
*   **Clickable Citations:** At the end of sentences, the AI places brackets like `[1]`. If the user clicks `[1]`, a modal pops up showing exactly which document the AI got that information from, and allows the user to download the original file.

### Mode 2: Focused Chat
*   The user goes to the File Explorer, selects exactly two specific files (e.g., `Q3_Financials.pdf` and `Q4_Financials.pdf`), and clicks "Chat with Selected".
*   Now, when the user asks, *"Compare the revenue"*, the AI is strictly "locked" to only look at those two files, completely ignoring the rest of the database. This guarantees 100% accuracy for specific tasks.

### Mode 3: Natural Language File Search
*   Instead of asking a question, the user types: *"Find the presentation about the new marketing campaign we did last summer."*
*   The backend realizes the user isn't asking for an *answer*, but looking for a *file*. It uses a highly advanced technique (HyDE) to search the vector database and returns the exact PowerPoint presentation to the user.

---

## 6. Settings & Customization
Finally, the user has control over the underlying engine.
*   **Model Switching:** In the settings menu, the user can change the "Brain" of the application. If they want highly intelligent reasoning, they can select **OpenAI (GPT-4)** or **Anthropic (Claude)**. 
*   **Local Privacy:** If they are analyzing strictly confidential company data, they can switch the model to **Ollama**. Ollama runs a local, open-source LLM directly on the server, meaning the company's confidential PDFs are never sent to OpenAI or the internet.
*   **Theme:** The user can toggle the UI between Light Mode and Dark Mode.
