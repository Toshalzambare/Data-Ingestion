# The Complete Tech Stack Dictionary

If an interviewer asks, "What is your tech stack and why did you choose these specific tools?", this document provides the exact answers. It breaks down every single technology used across the entire application (Frontend, Backend, AI, Databases, and DevOps), explaining what it is and exactly how we use it.

---

## 1. Frontend Technologies (The User Interface)

### React
*   **What it is:** A JavaScript library developed by Facebook for building user interfaces using reusable components.
*   **How we use it:** It is the core framework for the entire web application. We use it to build the chat interface, the file explorer, and the login screens. We utilize React Hooks (`useState`, `useEffect`) to manage local component states.

### Redux Toolkit (RTK)
*   **What it is:** The official, recommended way to write Redux logic. It's a global state management library.
*   **How we use it:** If a user changes their theme to "Dark Mode", or selects 5 files in the file explorer to chat with, we don't want to pass that data through 10 layers of React components. We store it in a global Redux "Slice" so any component on the screen can instantly access the current state.

### Server-Sent Events (SSE)
*   **What it is:** A standard allowing a web browser to receive automatic updates from a server via an HTTP connection.
*   **How we use it:** Instead of WebSockets (which are bi-directional and heavy), we use SSE (which is one-way, Server-to-Client) to stream the LLM's text response word-by-word as it types, and to stream the live progress bar percentage while Celery processes large video uploads.

---

## 2. Backend Technologies (The Brain & Server)

### FastAPI
*   **What it is:** A modern, incredibly fast Python web framework for building APIs.
*   **How we use it:** It is our main backend server (`main.py`). We use it because it natively supports asynchronous programming (`async def`), allowing it to handle thousands of simultaneous chat requests without freezing. It also automatically generates interactive Swagger API documentation.

### Celery
*   **What it is:** An asynchronous distributed task queue.
*   **How we use it:** When a user uploads a heavy 4K video, FastAPI cannot freeze the server for an hour processing it. FastAPI hands the job to Celery, which runs the heavy machine learning tasks in completely separate background worker threads.

### Uvicorn
*   **What it is:** A lightning-fast ASGI (Asynchronous Server Gateway Interface) web server implementation for Python.
*   **How we use it:** FastAPI is just a framework; it needs a server to actually listen to web traffic. Uvicorn sits under FastAPI and translates the raw HTTP web traffic into Python code.

---

## 3. Databases & Storage (The Memory)

### PostgreSQL
*   **What it is:** A highly stable, open-source relational SQL database.
*   **How we use it:** We use it to store tabular, structured data: User accounts, encrypted passwords, Google Drive API tokens, and the names/metadata of the files uploaded (`IndexedFile`).

### SQLAlchemy & Alembic
*   **What they are:** SQLAlchemy is an ORM (Object Relational Mapper). Alembic is a database migration tool.
*   **How we use them:** Instead of writing raw SQL strings (`SELECT * FROM users`), we use SQLAlchemy to interact with the database using pure Python objects. If we ever need to add a new column to the database, we use Alembic to safely generate a migration script without deleting existing user data.

### Redis
*   **What it is:** An extremely fast, in-memory key-value data store.
*   **How we use it:** It acts as the "Broker" for Celery (passing messages between FastAPI and the background workers). We also use it for Caching (saving frequent DB queries to memory), Rate Limiting (counting how many times a user clicked an API endpoint in the last 60 seconds), and tracking the real-time percentages of background file uploads.

### Qdrant
*   **What it is:** A specialized Vector Search Engine / Vector Database.
*   **How we use it:** We store the mathematical coordinates (Embeddings) of all our text chunks and images here. When a user asks a question, we use Qdrant to perform Cosine Distance math to instantly find the paragraphs that are semantically related to the question.

### MinIO
*   **What it is:** A high-performance, S3-compatible object storage server.
*   **How we use it:** It is our digital warehouse. We store the raw, original PDFs, JPEGs, and MP4s here so they can be downloaded or viewed in the UI later.

---

## 4. Artificial Intelligence & Machine Learning

### LangChain
*   **What it is:** A framework for developing applications powered by language models.
*   **How we use it:** We don't use it for LLM generation. We purely use its utility classes: specifically `PyPDFLoader`, `Docx2txtLoader`, and the `RecursiveCharacterTextSplitter` to crack open files and slice them into 1000-character chunks safely.

### SentenceTransformers (`all-MiniLM-L6-v2`)
*   **What it is:** A Python framework for state-of-the-art sentence embeddings.
*   **How we use it:** We use this specific, lightweight model to convert English text chunks into 384-dimensional mathematical vectors. We chose it because it runs incredibly fast on standard CPUs without needing expensive NVIDIA GPUs.

### OpenAI CLIP (`clip-vit-base-patch32`)
*   **What it is:** A multimodal Neural Network developed by OpenAI.
*   **How we use it:** We use it to embed Images and Video Frames into 512-dimensional vectors. CLIP is unique because it puts images and text onto the exact same mathematical map, allowing us to type "Dog" and successfully search for a picture of a dog.

### Cross-Encoder (`ms-marco-MiniLM-L-6-v2`)
*   **What it is:** A highly accurate reranking model trained on the Microsoft MARCO dataset.
*   **How we use it:** Vector search (Qdrant) is fast but sometimes inaccurate. We take the top 30 fast results from Qdrant, and feed them into the CrossEncoder alongside the user's question. The CrossEncoder reads them together and assigns a highly accurate strict relevance score, allowing us to filter out garbage results.

### Whisper
*   **What it is:** An automatic speech recognition (ASR) system by OpenAI.
*   **How we use it:** When a user uploads an audio file or a video, we pass the audio track to the `whisper-base` model. It transcribes the spoken words into text, which we then embed into Qdrant so the user can literally search through the spoken dialogue of a video.

### OpenCV (`cv2`)
*   **What it is:** The premier open-source computer vision library.
*   **How we use it:** When a user uploads a video, we use OpenCV to crack open the video file, scan through it, and extract 1 image frame every 30 frames. We then embed those images using CLIP.

---

## 5. DevOps & Infrastructure

### Docker & Docker Compose
*   **What it is:** A platform for developing, shipping, and running applications in isolated containers.
*   **How we use it:** Instead of manually installing Postgres, Redis, Qdrant, MinIO, Python, and Node.js on a server, we define them all in a `docker-compose.yml` file. By running a single command (`docker-compose up`), the entire architecture spins up identically on any computer in the world, eliminating the "It works on my machine" problem.

### Nginx
*   **What it is:** A high-performance web server and reverse proxy.
*   **How we use it:** In production, Nginx sits at the very front of our server. It handles the SSL/HTTPS encryption. If it receives a request for `/api`, it secretly forwards it to FastAPI. If it receives a request for the website, it serves the static React files. It also acts as a firewall, hiding our internal databases (Postgres, Qdrant) from the outside internet.
