# On-Premise Deployment: Challenges & Solutions

Deploying an AI-heavy architecture to a bare-metal server is completely different from deploying a simple React app to the cloud. During the architectural design and deployment of this project, we faced several critical infrastructure challenges. 

Here are 5 major difficulties we encountered and exactly how we engineered solutions for them. If an interviewer asks, *"Tell me about a time you faced a tough technical challenge,"* these are the perfect answers.

---

### Challenge 1: AI Workloads Starving the Web Servers (Resource Contention)
**The Difficulty:** 
When users uploaded thousands of documents, the Celery background workers (running SentenceTransformers) would instantly consume 100% of the server's CPU and RAM. Because FastAPI (the web server) was running on the same hardware, it was starved for resources. The entire application froze; users couldn't even log in or type a chat message until the documents finished processing.

**The Solution:**
We implemented strict **Kubernetes Resource Limits** and **Node Taints & Tolerations**. We logically split the server into "Web Nodes" and "GPU/Heavy Nodes". We applied a Taint to the heavy nodes that blocked FastAPI from ever running there. We also placed hard `limits` and `requests` on the Celery Pod YAMLs. This guaranteed that no matter how hard the AI worked, the FastAPI backend always had reserved, guaranteed CPU allocated to it, keeping the UI lightning-fast.

---

### Challenge 2: Massive Data Loss on Pod Restarts
**The Difficulty:**
Initially, databases like PostgreSQL and Qdrant (the Vector DB) were deployed as standard Kubernetes `Deployments`. Whenever a pod crashed or we updated the application, Kubernetes would kill the pod and start a new one on a different part of the server. Because standard pods are "ephemeral" (temporary), all the user data and vector embeddings were instantly wiped out every time a restart happened.

**The Solution:**
We completely rewrote the database infrastructure to use Kubernetes **StatefulSets** combined with **Local Persistent Volumes (PVs)**. By defining a StatefulSet, we forced Kubernetes to permanently bind `qdrant-pod-0` to a specific, physical NVMe hard drive on the server. Now, if the pod crashes, Kubernetes guarantees it will reconnect to the exact same physical hard drive upon reboot, ensuring absolute zero data loss.

---

### Challenge 3: CI/CD Blocked by Corporate Firewalls
**The Difficulty:**
We built a beautiful CI/CD pipeline in GitHub Actions. The plan was for GitHub to SSH into our local company server and update the code. However, the company's IT security team strictly forbade opening inbound firewall ports to the public internet. GitHub Actions physically could not reach our server to deploy the code.

**The Solution:**
We abandoned the traditional "Push" deployment model and adopted a **Pull-Based GitOps** architecture using **ArgoCD**. We installed ArgoCD *inside* the secure corporate network. Because outbound traffic (reaching out to the internet) is allowed by firewalls, ArgoCD safely reaches out to GitHub every 3 minutes, detects changes, and pulls the new code inside. This gave us automated deployments without compromising network security.

---

### Challenge 4: Celery Workers Wasting Precious GPU Memory (OOM Errors)
**The Difficulty:**
We had 20 Celery workers running 24/7 to ensure fast processing of uploaded files. However, these workers constantly tied up massive amounts of GPU VRAM. When users tried to chat with the Ollama LLM, the LLM didn't have enough VRAM left to process the prompt, resulting in constant `Out Of Memory (OOM)` crashes.

**The Solution:**
We integrated **KEDA** (Kubernetes Event-driven Autoscaling). We configured KEDA to watch the Redis task queue and **Scale to Zero**. If no files are currently being uploaded, KEDA completely deletes all 20 Celery pods. This instantly frees up 100% of the GPU VRAM for the Ollama Chatbot. The exact second a user uploads a file, KEDA instantly spins the Celery pods back up to handle the load. 

---

### Challenge 5: 504 Gateway Timeouts on Massive Video Uploads
**The Difficulty:**
When a user tried to upload a 5GB 4K video, the traffic routed through the NGINX Ingress Controller to the FastAPI backend. FastAPI is designed for fast, lightweight JSON requests, not massive video streams. The RAM would overflow, NGINX would throw a `413 Request Entity Too Large` error, or the connection would drop entirely resulting in a `504 Gateway Timeout`.

**The Solution:**
We completely bypassed FastAPI for heavy uploads. We implemented **Pre-Signed URLs** via MinIO. 
1. The React frontend asks FastAPI for permission to upload.
2. FastAPI generates a secure, temporary "Pre-Signed URL" straight to the MinIO storage warehouse and gives it to React.
3. React uses **Multipart Chunked Uploads** to stream the 5GB video *directly* into the MinIO database in small 10MB chunks, completely bypassing NGINX and FastAPI. Once finished, MinIO fires a webhook to tell FastAPI the file is ready. This removed 100% of the upload strain from our web servers.
