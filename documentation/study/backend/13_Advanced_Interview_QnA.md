# Backend Phase 13: Top 10 Advanced Interview Questions & Answers

If you are interviewing for a Senior Backend or AI Engineering role, they will push past the basics to test your architectural decision-making. Here are 10 highly advanced questions based on your exact project, along with the perfect answers.

---

### 1. Database Architecture: "Why use both PostgreSQL and Qdrant? Why not just store everything in Qdrant?"
**Answer:** "Vector databases like Qdrant are highly optimized for mathematical distance calculations (Cosine Similarity), but they are terrible at relational operations. If we stored everything in Qdrant, a simple query like *'Find all files uploaded by John last Tuesday that are larger than 5MB'* would require scanning the entire vector space, which is highly inefficient. We use PostgreSQL to strictly manage structured relational data (Users, File Metadata, Auth Tokens) and Qdrant exclusively for unstructured vector search. They are connected by a shared `file_id`."

### 2. Resilience: "What happens if OpenAI's API goes down completely while a user is chatting?"
**Answer:** "Our system uses the **Circuit Breaker Pattern**. If OpenAI times out or throws 500 errors consecutively, our backend catches the exception and 'trips the circuit'. Instead of forcing users to wait 30 seconds for a timeout on every chat, our LLM Factory class instantly and automatically falls back to our secondary provider (e.g., Anthropic Claude or Google Gemini). This guarantees 100% uptime for the user even if a third-party vendor crashes."

### 3. Distributed Task Queues: "If a Celery worker crashes while processing a massive 4K video, do we lose the data?"
**Answer:** "No, because we implemented **Late Acknowledgments** (`task_acks_late = True`) in our Celery configuration. Normally, a worker deletes the ticket from Redis the moment it *starts* the job. In our system, the worker only deletes the ticket from Redis after it successfully *finishes* the job. If the server loses power mid-process, Redis notices the worker died and safely hands the ticket to a new worker to start over."

### 4. Code Architecture: "Why did you use the Factory Design Pattern for the LLMs instead of just writing `if provider == 'openai': do_this()`?"
**Answer:** "Writing massive `if/else` blocks creates spaghetti code that violates the **Open-Closed Principle**. By using a Factory Pattern with an Abstract Base Class (`LLMProvider`), our core chat logic never needs to know *which* AI it is talking to; it just calls `model.generate()`. If we want to add a brand-new AI model next year (like Mistral), we just create one new class. We don't have to rewrite any of the core chat logic. Furthermore, we use Lazy Loading in the factory so the massive Python SDKs are only imported into memory if they are actually being used."

### 5. Security & Multi-Tenancy: "How do you guarantee a user cannot hack the API to chat with another user's highly confidential documents?"
**Answer:** "We use strict **Row-Level Tenancy**. In Qdrant, every single vector chunk is stored with a payload (metadata) containing the `user_email` or `user_id`. When the `/chat` endpoint is called, the FastAPI router extracts the authenticated user's ID from their secure JWT token. That ID is hardcoded into the Qdrant filter constraint. It is mathematically impossible for the vector search to retrieve chunks belonging to another user because the search algorithm literally drops them before calculating similarity."

### 6. Streaming: "Why did you choose Server-Sent Events (SSE) instead of WebSockets for streaming the chat response?"
**Answer:** "WebSockets are bi-directional (full duplex), meaning both the server and client can talk to each other simultaneously. This requires maintaining heavy, persistent TCP connections. Our chat generation and upload progress bars only require **one-way** communication (Server pushing to Client). SSE operates over standard HTTP, making it much lighter on the server, easier to load-balance through Nginx, and it automatically handles client reconnections if the internet drops."

### 7. AI Math: "Why did you choose Cosine Similarity instead of Euclidean Distance (L2) or Dot Product for the vector search?"
**Answer:** "Cosine Similarity measures the *angle* between two vectors, ignoring their magnitude (length). Because our chunks of text can be vastly different lengths (a 10-word sentence vs. a 100-word paragraph), Euclidean distance would treat them as totally different just because one vector is longer. Cosine Similarity correctly recognizes that they are talking about the exact same topic because they point in the exact same mathematical direction."

### 8. Scalability: "If a massive company signs up and 10,000 users upload files simultaneously, what breaks first and how do you fix it?"
**Answer:** "FastAPI and Redis will survive easily. The bottleneck will be the **Celery Workers** performing CPU-heavy vector embeddings (`SentenceTransformer`). To fix this, we would scale horizontally. Because Celery and Redis are completely decoupled, I would simply spin up 50 more Docker containers containing *only* Celery workers on separate cloud instances. They would instantly connect to the Redis queue and drain the massive backlog of files in parallel."

### 9. Multimodal Ingestion: "Your app supports Videos. How is it physically possible to search for a spoken word or an image inside a video?"
**Answer:** "When a video is uploaded, our Celery worker splits it into two streams. First, it extracts the audio track and passes it through OpenAI's **Whisper** model to generate a text transcript, which is embedded into Qdrant just like a normal PDF. Second, it uses **OpenCV** to extract 1 frame every 30 frames. It passes those images through the **CLIP** model, which maps images into the exact same vector space as text. If a user searches for 'A red car', Qdrant finds the CLIP vector of the video frame showing a red car, allowing them to jump straight to that timestamp."

### 10. Idempotency: "What happens if a user is impatient and clicks 'Sync Google Drive' 5 times in a row very fast?"
**Answer:** "We implemented strict **Idempotency** logic to prevent database duplication. The first click triggers the Celery task. The next 4 clicks are caught by our Rate Limiter (Redis Bouncer), which prevents API spam. Even if multiple tasks made it through, before our worker inserts chunks into Qdrant, it uses a deterministic `hashlib` hash based on `user_email + file_id`. We issue a command to delete any existing chunks matching that hash before inserting the new ones, guaranteeing we never duplicate the exact same document."
