Docker Deployment Instructions

1. Overview

This project is fully containerized using Docker and Docker Compose. This allows you to run the entire application stack (Frontend, Backend, Database, Cache, Storage, AI, etc.) with a single command, ensuring a consistent environment on any machine.

You do not need to build images manually with docker build. The docker-compose command will build all necessary custom images for you based on the instructions in this guide.

2. Prerequisites

You must have the following software installed on your machine (local PC or server):

Git: To clone the repository.

Docker: Install Docker Desktop (Windows/Mac) or Docker Engine (Linux).

Docker Compose: This is included with Docker Desktop. For Linux servers, it's a separate install (see server setup guides).

3. Core Concepts

backend/Dockerfile: The blueprint for building the Python application image (FastAPI, Celery, dependencies).

frontend/Dockerfile: The blueprint for building the React application image (building the static files and serving them with Nginx).

docker-compose.yml: The main orchestration file, used primarily for local development. It starts all services (Postgres, Redis, Minio, Qdrant, Ollama, Backend, Frontend, Nginx) and mounts your local code (./backend, ./frontend) into the containers. This allows for live-reloading as you save changes.

docker-compose.prod.yml: The orchestration file for production. It does not mount local code; instead, it builds the code into the images. This is faster, more secure, and is what you will use on your DigitalOcean server.

.env File (Critical): This file is required and must not be committed to Git. It provides all the passwords, API keys, and configuration variables to the services in Docker Compose.

4. How to Run (Local Development & Testing)

Follow these steps to run the full application on your local PC for development or testing.

Step 1: Clone the Repository

git clone <your-repository-url>
cd <your-project-directory>


Step 2: Create and Configure .env File

This is the most critical step.

Copy the example file to create your local .env file:

cp .env.example .env


Open the new .env file in your code editor (VS Code, etc.).

Fill in all the variables.

Key Hostname Changes for .env:
When running in Docker Compose, services do not use localhost to talk to each other. They use the service name defined in docker-compose.yml.

You must set the following hostnames in your .env file:

# --- In your .env file ---

# Database (for postgres service)
POSTGRES_USER=myuser
POSTGRES_PASSWORD=mysecretpassword
POSTGRES_DB=knowledge_hub
POSTGRES_HOST=postgres  # <-- Use 'postgres', not 'localhost'

# This URL is used by the backend service to connect to the postgres service
DATABASE_URL=postgresql://myuser:mysecretpassword@postgres:5432/knowledge_hub

# Redis (for redis service)
REDIS_PASSWORD=myredispassword
REDIS_URL=redis://:myredispassword@redis:6379/0 # <-- Use 'redis', not 'localhost'

# Celery
CELERY_BROKER_URL=redis://:myredispassword@redis:6379/1
CELERY_RESULT_BACKEND=redis://:myredispassword@redis:6379/2

# MinIO (for minio service)
MINIO_ENDPOINT=minio:9000     # <-- Use 'minio', not 'localhost'
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin

# Qdrant (for qdrant service)
QDRANT_HOST=qdrant            # <-- Use 'qdrant', not 'localhost'

# Ollama (for ollama service)
OLLAMA_API_URL=http://ollama:11434/api/generate # <-- Use 'ollama', not 'localhost'

# Secrets (Generate your own unique, random strings for these)
JWT_SECRET_KEY=...
ENCRYPTION_KEY=...
SECRET_KEY=...

# OAuth & Other API Keys
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
MICROSOFT_CLIENT_ID=...
MICROSOFT_CLIENT_SECRET=...
# ... etc.


Step 3: Build and Run the Stack

Run the following command from your project's root directory:

docker-compose up --build


What this command does:

--build: Forces Docker to build new backend and frontend images based on their Dockerfiles. You only need this the first time or after changing code in the Dockerfile or requirements.txt/package.json.

up: Starts all 10 services (postgres, redis, minio, qdrant, ollama, backend, celery_worker, celery_beat, frontend, nginx) in the correct order.

This will lock your terminal and show you the logs from all services combined. Wait for all services to start.

Step 4: Access the Application

Once all services are running, open your browser and go to:
http://localhost

(This points to the nginx service, which then routes traffic to your frontend and backend services).

Step 5: Stop the Application

Go to the terminal where the logs are running and press Ctrl + C.

Run the following to stop and remove the containers and delete the data volumes (for a clean stop):

docker-compose down -v


5. How to Run (Production Server / Another PC)

This is the process you will follow on your DigitalOcean server. It uses the docker-compose.prod.yml file, which is optimized for production.

Step 1: Clone the Repository

git clone <your-repository-url> /opt/my-app
cd /opt/my-app


Step 2: Create Production .env File

Create the .env file just as in Step 2 for local development, but this time use your real production secrets (production database password, production API keys, etc.).

cp .env.example .env
nano .env  # Or use another editor to fill in all variables


Remember to use the Docker service names (e.g., postgres, redis) for all hostnames inside the .env file.

Step 3: Build and Run the Production Stack

docker-compose -f docker-compose.prod.yml up -d --build


-f docker-compose.prod.yml: This explicitly tells Compose to use your production file.

-d: (Detached) Runs all containers in the background and returns control of your terminal.

Step 4: Run Database Migrations

After the containers are running, you must run your database migrations.

docker-compose -f docker-compose.prod.yml exec backend alembic upgrade head


exec: Executes a command inside a running container.

backend: The name of the service to run the command in.

alembic upgrade head: The command to run, which applies all pending database schema changes.

Step 5: (Optional) Pull Ollama Model

The ollama service is running, but it may not have your desired LLM model. Run this command to pull it:

docker-compose -f docker-compose.prod.yml exec ollama ollama pull <your-model-name>


(e.g., ollama pull llama3:8b)

Step 6: View Logs & Status

To check that all services are running:

docker-compose -f docker-compose.prod.yml ps


To view the logs for a specific service (e.g., the backend):

docker-compose -f docker-compose.prod.yml logs -f backend


(Press Ctrl + C to exit logs).

Step 7: Stop the Production Stack

docker-compose -f docker-compose.prod.yml down


(Use -v if you also want to delete all production data in the volumes).

6. Common Docker Commands

(Always run from your project's root directory)

Command

Description

docker-compose up

Starts all services and shows logs.

docker-compose up -d

Starts all services in the background.

docker-compose up --build

Re-builds custom images (backend/frontend) before starting.

docker-compose down

Stops and removes all containers, networks.

docker-compose down -v

Stops, removes containers, AND deletes data volumes (Postgres data, etc.)

docker-compose ps

Shows the status of all running services.

docker-compose logs -f <service_name>

Follows the live logs for one service (e.g., logs -f backend).

docker-compose exec <service_name> <command>

Executes a command inside a running container (e.g., exec backend bash).

docker-compose -f <file.yml> ...

Tells Compose to use a specific file (like docker-compose.prod.yml).

7. Troubleshooting

Error: port 11434 is already in use

Cause: You have the native Ollama application running on your computer (Host machine).

Fix: Stop the local Ollama application (from your Taskbar, Task Manager, etc.) and run docker-compose up again.

Error: libgl1-mesa-glx: package not found (During Build)

Cause: The backend/Dockerfile is trying to install a system package that doesn't exist.

Fix: Edit backend/Dockerfile, find the RUN apt-get install... line, and remove libgl1-mesa-glx. You may need to add libpq-dev if it's not there.

Error: 502 Bad Gateway in Browser

Cause: The nginx container is running, but the backend or frontend container it's trying to connect to is crashed, restarting, or not yet ready.

Fix: Check the logs: docker-compose logs -f backend and docker-compose logs -f frontend to find the real error.

Error: Database connection error (from Backend Logs)

Cause: Your backend container can't find the postgres container. This is almost always an error in your .env file.

Fix: Check your .env file. Ensure DATABASE_URL and/or POSTGRES_HOST is set to postgres, not localhost.

