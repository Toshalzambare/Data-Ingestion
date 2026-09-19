# Backend Phase 8: RAG & LLM Engine (Microscopic Detail)

This document deeply analyzes how the backend talks to Large Language Models (LLMs), handles semantic retrieval (RAG), and generates highly accurate answers with precise inline citations.

---

## 1. Unified LLM Interface (`llm_services.py`)

This file implements the **Factory Pattern** to provide a seamless, hot-swappable interface for multiple LLM providers (OpenAI, Anthropic, Google Gemini, Ollama). 

### The Architecture
*   **Abstract Base Class:** `LLMProvider(ABC)` enforces that all providers must implement `generate(prompt, is_json)`, `generate_stream(prompt)`, and `is_available()`.
*   **Lazy Loading:** External dependencies like `openai`, `anthropic`, and `google.generativeai` are *only* imported inside property getters (e.g., `def client(self): import openai`). This prevents the entire server from crashing on startup if a user hasn't pip-installed an SDK they aren't using.
*   **Concrete Providers:**
    *   `OpenAIProvider`: Sets `temperature=0.1` for highly deterministic, factual responses. Supports `response_format={"type": "json_object"}` natively.
    *   `AnthropicProvider`: Claude. Appends `\n\nRespond with valid JSON only.` to prompts if `is_json=True` because Claude's API handles JSON differently.
    *   `GoogleProvider`: Gemini. Uses similar string-based prompt engineering for JSON.
    *   `OllamaProvider`: Connects to a local Ollama instance via direct HTTP POST requests (bypassing the Python SDK for lightweight execution). Has an internal timeout of 120 seconds.
*   **The Global Registry (`get_provider`)**:
    *   Reads `settings.llm_provider` (e.g., 'openai').
    *   Instantiates the correct class from the `_providers` dictionary.
    *   **Crucial Fallback Logic:** If the selected provider returns `False` for `is_available()` (e.g., missing API key), it loops through a predefined fallback order: `["openai", "anthropic", "google", "ollama"]`. It grabs the first one that works, ensuring the system never completely fails.
*   **The Main Entry Point:** `get_llm_response(prompt, is_json)`. All other files import this function. It completely abstracts away the underlying LLM logic. Legacy functions like `get_ollama_response` simply map to this.

---

## 2. Advanced Retrieval Strategy (`retrieval_v2.py`)

This file is a masterclass in modern, multi-stage RAG (Retrieval-Augmented Generation). It uses several state-of-the-art techniques to guarantee accuracy.

### Models Used
*   **Embedder:** `SentenceTransformer('all-MiniLM-L6-v2')` to embed search queries.
*   **Reranker:** `CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')`. *Why use a reranker?* Vector similarity (Cosine distance) is fast but dumb. It measures semantic closeness. A CrossEncoder is slower but smart; it reads the question and the chunk *together* and outputs a true relevance score.

### Method 1: `llm_powered_file_search` (HyDE Search)
When the user searches for *files* via natural language (not asking a question, but looking for a document).
1.  **Query Analysis:** Passes the query to the LLM to extract `search_intent`, `key_terms`, `sub_queries`, `file_types`, and `domain` as strict JSON.
2.  **HyDE (Hypothetical Document Embeddings):** *Extremely advanced feature.* Instead of embedding the user's short query ("find the Q3 financial report"), it asks the LLM to *write a fake paragraph* of what that report would look like. It writes up to 3 hypothetical documents based on the `sub_queries`.
3.  **Embedding Fusion:** It embeds the hypothetical documents and averages them. Then, it creates a `combined_embedding` using a weighted average: **70% HyDE, 30% Original Query**.
4.  **Vector Search:** Searches Qdrant (filtered by `user_email`) using both the `combined_embedding` (limit 30) AND the original query (limit 15) to guarantee maximum recall.
5.  **Deduplication:** Uses a `seen_ids` set to merge results. Groups chunks by `file_name`.
6.  **CrossEncoder Reranking:** Takes the top 5 chunks from each file and concatenates them. Feeds `[user_query, combined_chunks]` into the CrossEncoder.
7.  **Final Score Fusion:** `Final Score = (0.2 * Normalized Vector Score) + (0.8 * Reranker Score)`. The Reranker is given heavy priority.
8.  **LLM Reasoning:** Finally, it takes the top files, feeds their excerpts back into the LLM, and asks the LLM to generate a 2-3 sentence JSON description of *why* each specific file matches the user's query.

### Method 2: `answer_general_knowledge_base` (Chatbot RAG)
When the user asks a question about all their data.
1.  **Decomposition:** (Optional). Uses an LLM to rewrite complex questions into better search queries.
2.  **Vector Search:** Searches Qdrant for all variations of the query, appending results to an `all_results` list.
3.  **Reranking:** Passes `[question, chunk.page_content]` pairs to the CrossEncoder. Merges scores: `(0.4 * Vector) + (0.6 * Reranker)`. Keeps the top 7 chunks.
4.  **Context Construction:** Formats the chunks into a massive prompt: `[Source 1: filename.pdf]\nContent...`.
5.  **Strict Prompting:** Commands the LLM to:
    *   Answer ONLY based on sources.
    *   Use inline citations `[1]`, `[2]`.
    *   Format properly.
6.  **Citation Post-Processing:** It checks if `[1]`, `[2]`, etc., actually exist in the LLM's final text string. It dynamically builds a `used_citations` array containing *only* the sources the LLM actually utilized to prevent fake/hallucinated citations in the UI.

### Method 3: `answer_from_focused_files` (Focused RAG)
When the user has manually selected files in the UI to chat with.
1.  **Filter Construction:** Builds a Qdrant `models.Filter` that requires `metadata.file_name` to match `models.MatchAny(any=file_names)`.
2.  **Scroll vs Search:** Instead of doing a semantic search, it uses `qdrant_client.scroll` with a limit of 1000 to pull *every single chunk* from those specific files into RAM.
3.  **In-Memory Search:** Uses `np.dot` (Dot Product / Cosine Similarity via NumPy) locally to find the most relevant chunks out of the scrolled data.
4.  **Reranking & LLM:** Exact same CrossEncoder reranking and strict citation prompt as Method 2.
