# Backend Phase 7: Ingestion Pipeline & Background Tasks (Microscopic Detail)

This document provides a line-by-line, exhaustive explanation of how the system asynchronously processes files, cracks them open, chunks the text, embeds the data using ML models, and saves everything to MinIO, PostgreSQL, and Qdrant.

---

## 1. The Background Task Engine (`celery_worker.py`)

This file configures Celery, the distributed task queue used to handle heavy file processing without blocking the FastAPI HTTP requests.

### Configuration
*   **Initialization**: `celery_app = Celery(...)` uses the `celery_broker_url` (Redis) and `celery_result_backend` (Redis) from `config.py`.
*   **Settings**: 
    *   `worker_prefetch_multiplier=1`: *Crucial setting*. This prevents a single worker from grabbing 100 heavy video processing tasks at once, ensuring fair distribution across all available workers.
    *   `task_acks_late=True`: Ensures that if a worker crashes mid-ingestion, the task is sent back to the queue instead of being lost.
    *   `task_time_limit=3600`: Hard limit of 1 hour per task to prevent infinite hangs on corrupted files.

### Standard Tasks
*   `delete_drive_file_task`: A simple wrapper around the actual deletion logic to run it in the background.
*   `ingest_file_task`, `ingest_url_task`, `ingest_email_task`: Simple wrappers that call the core logic in `ingest.py`. `ingest_file_task` includes a `finally` block to absolutely guarantee that temporary OS files are deleted even if ingestion crashes.
*   `delta_drive_sync_task` & `delta_onedrive_sync_task`: The tasks triggered automatically on login to fetch the latest changes via Google/Microsoft delta APIs.

### The Massive Synchronization Task (`sync_selection_task`)
This is the most complex function in the file, responsible for syncing massive folders from Google Drive.
1.  **State Management:** Queries the DB and immediately sets the user's `sync_status` to `'syncing'`.
2.  **Diff Calculation:** Compares the list of `selected_file_ids` (from the frontend) against the `SyncedFile` table to create `ids_to_add` and `ids_to_remove`.
3.  **Weighted Priority System:** *Extremely important detail*. It assigns execution weights to files. Text files get a weight of 1, PDFs a 2, Images an 8, and Videos a 20. It fetches the `mimeType` from Google Drive API to calculate this.
4.  **Sorting:** It sorts the `tasks_to_run` array by weight, ensuring fast, lightweight text files process immediately, providing instant feedback to the user, while heavy videos wait until the end.
5.  **Concurrency (Chords):** It does not run tasks one by one. It creates a Celery `chord()`. It bundles dozens of `ingest_single_drive_file_task.si` (Signature) tasks to run completely in parallel across all worker nodes. 
6.  **Callback:** The `chord` instructs Celery: "When all parallel tasks finish, execute `sync_completion_callback`".
7.  **`sync_completion_callback`**: Resets user status to 'idle', updates the Redis `progress_tracker`, and sends a 100% complete SSE message.

---

## 2. The Core Ingestion Logic (`ingest.py`)

This file is the absolute heart of the backend. It contains 1052 lines of code dedicated to opening, parsing, embedding, and saving files.

### A. Machine Learning Models & Lazy Loading
*   **The Problem:** Loading PyTorch models globally at the top of a file causes segmentation faults (SIGSEGV) when Celery forks background processes.
*   **The Solution:** The file uses global variables (`_text_embedder_model`, `_clip_model`) but only initializes them inside getter functions (`get_text_embedder()`).
*   **The Models:**
    *   **Text:** `SentenceTransformer('all-MiniLM-L6-v2')`. Chosen because it's extremely fast, runs well on CPUs, and generates a 384-dimensional vector.
    *   **Image/Video:** `CLIPModel.from_pretrained("openai/clip-vit-base-patch32")`. OpenAI's CLIP model can embed both text and images into the same 512-dimensional space, allowing semantic image search.
    *   **Audio:** `whisper.load_model("base")`. Transcribes speech to text.

### B. Database & Storage Clients
*   **Qdrant:** `init_qdrant()` ensures `sources_text` (size 384) and `sources_media` (size 512) collections exist, using Cosine Distance.
*   **MinIO:** Connects to the local S3-compatible storage.
*   **Redis SSE Publisher:** `publish_progress()` takes a percentage and a message, formats it as strict JSON `{"progress": X, "message": Y, "is_done": False, "event": "progress"}`, and publishes it to `progress:{user_email}`. The FastAPI endpoint `main.py:/progress/stream` listens to this channel and yields Server-Sent Events to the React frontend.

### C. File Parsers
*   `process_text_based_file(file_path)`: Acts as a massive switch statement based on file extension. It relies heavily on `langchain_community.document_loaders`.
    *   `.txt, .md` -> `TextLoader`
    *   `.pdf` -> `PyPDFLoader`
    *   `.docx` -> `Docx2txtLoader`
    *   `.xlsx` -> `UnstructuredExcelLoader`
    *   `.pptx` -> `UnstructuredPowerPointLoader`
    *   `.ipynb` -> `NotebookLoader`
    *   It returns a list of LangChain `Document` objects.
*   `process_archive(file_path)`: Uses `patoolib`. Extracts `.zip`, `.tar`, `.rar` to a temporary directory, walks the directory tree (`os.walk`), and recursively calls `ingest_file` on every single file found inside.
*   `process_audio(file_path)`: Passes the file to Whisper, waits for transcription, and returns the text wrapped in a `Document` object.
*   `extract_key_frames(video_path)`: Uses OpenCV (`cv2.VideoCapture`). It skips frames to save processing power (`i % frame_interval == 0`, default 30), converting the BGR frame to an RGB PIL Image.

### D. LLM Metadata Extraction
*   `extract_metadata_with_llm(document_text)`: 
    1.  *Optimization:* Slices the text to the first 4000 characters to avoid blowing up the LLM context window.
    2.  *Prompt Engineering:* Explicitly commands the LLM to return ONLY JSON containing `Authors`, `ProjectNames`, and `KeyTopics`.
    3.  *Execution:* Calls the unified `get_llm_response(prompt, is_json=True)`.
    4.  *Safety:* Wraps the output in `json.loads` within a try/except block. If the LLM hallucinates or returns invalid JSON, it catches the error, prints a warning, and returns an empty dictionary so the ingestion process *never crashes* due to a bad LLM response.

### E. Vector Storage
*   `store_text_vectors`:
    1.  Takes the raw `Document` objects.
    2.  Instantiates `RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)`. This ensures context isn't lost between chunks.
    3.  Passes all chunks to the SentenceTransformer to get the 384D floats.
    4.  Generates a deterministic `file_id` using `hashlib.sha256` if one wasn't provided by Google/OneDrive.
    5.  Builds the massive Qdrant payload: `{"page_content": ..., "metadata": {"source_type": ..., "chunk_id": ..., "Authors": [...], ...}}`.
    6.  Upserts to `sources_text` using `uuid.uuid4()` for the point IDs.
*   `store_media_vectors`:
    1.  Handles SVGs by converting them to PNGs in memory using `cairosvg.svg2png`.
    2.  Passes PIL Images to `get_image_embedding` (CLIP model) to get 512D floats.
    3.  Upserts directly to `sources_media`.

### F. The Master Function: `ingest_file()`
This is the orchestrator. Everything flows through here.
1.  **Cancellation Check:** Immediately queries DB. If user status is 'cancelling', it aborts.
2.  **MinIO Upload:** Uploads the raw, untouched file to MinIO into the `documents` bucket under a structured path (`user_email/source_type/filename`).
3.  **Idempotency (Cleanup):** Deletes *any existing* Qdrant vectors for this specific `file_name` and `user_email`. This guarantees that if a file is re-ingested (updated), the old vectors are wiped out to prevent duplicate semantic search results.
4.  **Routing:**
    *   If Image: Calls `store_media_vectors`.
    *   If Video: Calls `store_media_vectors` (for frames) AND `process_audio` (for speech). Then extracts LLM metadata from the speech transcript, and calls `store_text_vectors`.
    *   If Audio: Calls `process_audio` -> LLM metadata -> `store_text_vectors`.
    *   If Document/Text: Calls `process_text_based_file`. Joins the text, runs `extract_metadata_with_llm`, and calls `store_text_vectors`.
5.  **Database Commit:** Finally, creates an `IndexedFile` record in PostgreSQL with the `status='indexed'`, the `chunk_count`, and the `minio_path`.

### G. Specialized Ingestion
*   `ingest_url`: Uses the `requests` library. If `Content-Type` is `text/html`, it uses `BeautifulSoup(response.content, 'html.parser')` and `soup.body.get_text()` to strip out all HTML tags and save pure text. Downloads the file to a temp directory and routes it to `ingest_file()`.
*   `ingest_email`: Calls Gmail API to get the body and attachments. Embeds the body text directly into Qdrant. Saves attachments to a temp directory and loops through them, calling `ingest_file()` on each one, ensuring they are linked via `parent_email_id`.
