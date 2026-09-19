# The Complete AI Pipeline Architecture: Data to Generation

This document maps the entire lifecycle of a single piece of data as it travels through the system—from the moment a user uploads a file, to the exact moment the LLM generates an answer citing that file. This is the ultimate master document for understanding the RAG (Retrieval-Augmented Generation) and AI Ingestion flow.

---

## Phase 1: Data Origins & Acquisition (Where does data come from?)

The system aggregates data from five primary sources:
1.  **Local Uploads:** Users drag-and-drop PDFs, Word docs, Images, or Videos directly into the UI.
2.  **Google Drive:** Uses the Google Drive Delta API. Users select folders, and the system creates a sync connection.
3.  **Microsoft OneDrive:** Uses the Microsoft Graph Delta API.
4.  **Web URLs:** Users paste a link, and the system scrapes the HTML.
5.  **Emails:** Connects via Gmail API to ingest both the email body and its attachments.

**The Orchestrator:** All incoming data is immediately pushed to a **Redis Queue**. The FastAPI server never processes a file itself. Instead, **Celery Workers** pull tasks from the queue. Heavy files (Videos) are given lower priority (Weight 20) than Text files (Weight 1) so text processes instantly.

---

## Phase 2: Data Parsing & Chunking (What happens to the data?)

Once a Celery worker picks up a file, it enters `ingest.py`. 

### Parsing Strategies
*   **Text/Documents (.pdf, .docx, .md):** Processed using LangChain loaders (`PyPDFLoader`, `Docx2txtLoader`). The text is extracted raw.
*   **Audio/Voice Notes:** Passed into **OpenAI's Whisper model (`whisper-base`)**. Whisper converts the speech into raw text.
*   **Images (.png, .jpg):** Loaded into memory using the Python Imaging Library (PIL). SVGs are converted to PNGs.
*   **Videos (.mp4):** Opened via **OpenCV (`cv2`)**. The system skips through the video, taking 1 frame every 30 frames to extract key moments as images, while simultaneously sending the audio track to Whisper.

### Chunking (The Text Splitter)
You cannot feed a 500-page book into an LLM all at once (Token Limits). The text must be broken into smaller pieces called "chunks".
*   **Algorithm:** `RecursiveCharacterTextSplitter`.
*   **Chunk Size:** `1000 characters`.
*   **Chunk Overlap:** `100 characters`. 
*   **Why Overlap?** If a chunk ends right in the middle of a sentence, the semantic meaning is destroyed. Overlapping by 100 characters ensures that context "bleeds" over from chunk to chunk, preserving the meaning for the embedding model.

---

## Phase 3: Embedding Creation (How does AI read data?)

Computers don't understand words; they understand numbers. An embedding model converts a chunk of text or an image into an array of floats (a vector).

### The Models Used
1.  **For Text (Documents, Audio Transcripts, Websites):**
    *   **Model:** `SentenceTransformer('all-MiniLM-L6-v2')`
    *   **Vector Size:** `384 dimensions`.
    *   **Why this model?** It is exceptionally fast, highly efficient, and runs perfectly on standard server CPUs without requiring massive NVIDIA GPUs. It strikes the perfect balance between speed and semantic accuracy.
2.  **For Media (Images, Video Frames):**
    *   **Model:** OpenAI's `CLIP` (`clip-vit-base-patch32`).
    *   **Vector Size:** `512 dimensions`.
    *   **Why this model?** CLIP is a "Multimodal" model. It maps *both* text and images into the exact same vector space. This means the vector for the word "Dog" and the vector for a *picture* of a dog will be mathematically close to each other.

---

## Phase 4: Storage & Database

Once we have the raw file and the mathematical vectors, we store them in a multi-database architecture:
1.  **MinIO (S3 Object Storage):** The raw, original `.pdf` or `.mp4` is saved here so the user can download it later.
2.  **PostgreSQL:** Stores the metadata (e.g., `IndexedFile(id=1, file_name='report.pdf', chunk_count=45)`).
3.  **Qdrant (Vector Database):** Stores the actual arrays of numbers.
    *   Text chunks go to the `sources_text` collection (384D).
    *   Images/Frames go to the `sources_media` collection (512D).
    *   *Distance Metric:* Both use **Cosine Distance** to measure similarity.

---

## Phase 5: Advanced Retrieval (How does the system find answers?)

When a user types a question into the Chat UI, the system executes a highly complex **Two-Stage Retrieval (RAG)** process in `retrieval_v2.py`.

### Stage 1: HyDE & Vector Search (Bi-Encoder)
*   **HyDE (Hypothetical Document Embeddings):** Instead of converting the user's short question ("What was Q3 revenue?") into a vector, the system first asks an LLM to *write a fake paragraph* answering the question. It generates 3 of these fake documents, averages them, and blends them with the original question (70% HyDE / 30% Question).
*   **Vector Search:** It takes this blended vector and searches Qdrant for the top 30 closest chunks using Cosine Distance. *Vector search is fast, but it only understands broad semantic similarity, not deep logical relevance.*

### Stage 2: Cross-Encoder Reranking
*   We take the top 30 chunks from Stage 1 and pass them into a completely different model: `CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')`.
*   Unlike vector search, a CrossEncoder takes the User's Question AND the Text Chunk, reads them *together* simultaneously, and outputs an exact relevance score between 0 and 1. It is slower, but incredibly accurate.
*   **Score Fusion:** We calculate the final rank using: `(0.4 * Vector Score) + (0.6 * Reranker Score)`. We discard the garbage and keep only the top 7 best chunks.

---

## Phase 6: LLM Generation & Accuracy Management

Now that we have the 7 perfectly relevant chunks of text, we must generate the final response.

### 1. Context Assembly & Prompt Engineering
We take the 7 chunks and dynamically build a massive "System Prompt". 
```text
You are a helpful assistant. Answer the user's question using ONLY the provided sources.
If the answer is not in the sources, say "I don't know."
You MUST cite your sources using inline brackets, like [1] or [2].

[Source 1: Q3_Financial_Report.pdf]
Revenue was $5M...

[Source 2: Employee_Handbook.pdf]
Vacation days...
```

### 2. Token Limits & The LLM Factory
*   This massive prompt is sent to the LLM via `llm_services.py`. 
*   Because different models have different **Token Limits** (e.g., standard Llama3 might have an 8k limit, Claude 3 has 200k), we strictly limit retrieval to the top 7 chunks (roughly 2000-3000 tokens), ensuring we never crash the model context window.
*   The system uses a **Factory Pattern** to route this prompt to OpenAI, Anthropic, Google Gemini, or a local Ollama instance based on the user's settings. 
*   **Temperature:** Set very low (`0.1`) to force the LLM to be highly deterministic, factual, and robotic, vastly reducing creative hallucinations.

### 3. Managing Accuracy & Citation Scrubbing
LLMs notoriously hallucinate. Even if you tell it to use `[1]`, it might invent a `[9]` because it saw brackets in its training data.
*   **The Post-Processing Regex:** Once the LLM finishes generating the text, the backend runs a Regular Expression (Regex) over the final string looking for `[X]`.
*   It compares the numbers it finds against the array of sources we actually provided. If the LLM outputted `[4]`, but we only provided 2 sources, the backend actively strips the fake `[4]` out of the text before the user ever sees it.
*   Finally, the backend pairs the valid citations with the MinIO download links, and streams the answer via Server-Sent Events (SSE) back to the React UI.
