# Backend Phase 11: RAG & Ingestion Interview Cheat Sheet

Since the RAG (Retrieval-Augmented Generation) and Ingestion pipelines are the absolute core of this project, interviewers will heavily scrutinize them. This cheat sheet consolidates the exact technical numbers, algorithms, and architectures you need to memorize.

---

## 1. The Ingestion Pipeline (The "Write" Path)

**Q: How do you handle large files without blocking the server?**
**A:** We use **Celery** with **Redis** as the message broker. When a user uploads files, FastAPI immediately returns a 200 OK, while pushing the processing jobs into Redis. The Celery workers pick them up asynchronously. We set `worker_prefetch_multiplier=1` so heavy tasks distribute evenly, and `task_acks_late=True` to prevent data loss if a worker crashes.

**Q: How do you prioritize files?**
**A:** We use a **Weighted Priority Queue**. Text files have a weight of 1, PDFs 2, Images 8, and Videos 20. We process lighter files first so the user gets instant feedback on the frontend, rather than waiting for a massive 4K video to finish processing before they see any text updates.

**Q: What machine learning models do you use for embedding?**
**A:** 
*   **Text:** `all-MiniLM-L6-v2` via SentenceTransformers. It generates a 384-dimensional vector. It's chosen because it's exceptionally fast and runs perfectly on CPUs.
*   **Images/Video:** `clip-vit-base-patch32` from OpenAI. It embeds images into a 512-dimensional vector space, allowing for semantic image searches.
*   **Audio:** `whisper.load_model("base")` for transcription.

**Q: How do you split the text?**
**A:** We use LangChain's `RecursiveCharacterTextSplitter`. The chunk size is **1000 characters**, with a **100 character overlap**. The overlap is crucial because it ensures we don't accidentally cut a sentence or concept in half, preserving context across chunk boundaries.

**Q: How do you prevent duplicate data if a user updates a file?**
**A:** We enforce **Idempotency**. Before inserting new vectors into Qdrant, we always execute a `delete` command filtered by the `user_email` and `file_name`. This guarantees that old chunks are wiped out before new ones are inserted.

---

## 2. The Retrieval & LLM Pipeline (The "Read" Path)

**Q: How does your search mechanism work? Is it just vector similarity?**
**A:** No, naive vector similarity (Cosine Distance) isn't accurate enough for a production system. We use a **Two-Stage Retrieval** process:
1.  **Stage 1 (Bi-Encoder):** Fast vector search using Qdrant to retrieve the top 30 candidates.
2.  **Stage 2 (Cross-Encoder Reranking):** We pass the user's query AND the text chunk together into `cross-encoder/ms-marco-MiniLM-L-6-v2`. This model actually reads the relationship between the prompt and the chunk, outputting a highly accurate relevance score. We then merge the scores: `(0.4 * Vector Score) + (0.6 * Reranker Score)`.

**Q: What is HyDE and how do you use it?**
**A:** HyDE stands for **Hypothetical Document Embeddings**. When a user does a natural language file search, instead of embedding their short query (e.g., "financial report"), we first ask an LLM to *write a fake paragraph* of what that financial report would look like. We generate 3 of these hypothetical paragraphs, average their embeddings, and combine it with the original query embedding (**70% HyDE, 30% Original Query**). Searching Qdrant with this combined vector yields drastically better results because we are searching for *document structure* rather than just *keywords*.

**Q: How do you guarantee the LLM doesn't hallucinate citations?**
**A:** We use extremely strict Prompt Engineering and Post-Processing.
1. We feed the retrieved chunks into the prompt context like this: `[Source 1: report.pdf]\nContent...`.
2. We command the LLM to only use inline brackets like `[1]` for facts it pulls.
3. **The Trick:** After the LLM replies, we run a regex check on the final string. If it outputs `[1]`, we map that back to our retrieved chunk list. If it hallucinates a `[5]` but we only gave it 3 sources, we actively strip it out before sending it to the frontend.

**Q: How do you handle multiple LLM providers?**
**A:** We implemented the **Factory Design Pattern** (`llm_services.py`). We have an abstract base class `LLMProvider`, and concrete implementations for OpenAI, Anthropic, Gemini, and local Ollama. We use **Lazy Loading** so the Python imports (like `import openai`) only happen inside the specific class, saving memory. We also have a hardcoded fallback loop: if OpenAI's API goes down, the system automatically hot-swaps to Anthropic, then Gemini, ensuring 100% uptime.
