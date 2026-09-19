# Enterprise DevOps: On-Premise AI Production Architecture

This document serves as the master blueprint for taking this AI Knowledge Base application from a local development environment into a production-grade, on-premise bare-metal server environment. 

Deploying an AI-heavy, multimodal RAG application on local company hardware (rather than managed cloud services like AWS or GCP) introduces unique challenges regarding scaling, GPU allocation, stateful storage, and CI/CD inside a firewalled network. This architecture solves those challenges using modern GitOps and Kubernetes-native orchestration.

---

## 1. Core Infrastructure & Hardware Topology

Instead of relying on cloud instances, we are assuming a powerful physical on-premise server (or cluster of servers) equipped with NVMe SSDs and dedicated NVIDIA GPUs.

### The Kubernetes Distribution: K3s
Standard Kubernetes (K8s) can be overly heavy and complex for a single on-premise cluster. We utilize **K3s** by Rancher. It is a highly available, certified Kubernetes distribution designed for production workloads in bare-metal and edge environments. It strips out legacy cloud-provider bloat, resulting in a lightning-fast, secure cluster.

### Node Allocation (Taints & Tolerations)
We logically divide the hardware into two distinct Node types using Kubernetes Labels, Taints, and Tolerations:
1.  **General Compute Nodes:** Handles web traffic, API routing, and lightweight databases.
2.  **GPU Compute Nodes:** Exclusively reserved for running Large Language Models (Ollama) and the heavy embedding processes (Celery Workers running SentenceTransformers and Whisper).

By applying a "Taint" to the GPU nodes (e.g., `gpu=true:NoSchedule`), we guarantee that standard web pods (like the React frontend) will never accidentally schedule themselves on the expensive GPU hardware. Only pods with a specific "Toleration" (our AI workers) are allowed to run there.

---

## 2. Unlocking the Hardware: GPU Integration

Kubernetes cannot natively speak to physical GPUs. To allow our Docker containers to execute AI models on the physical graphics cards, we must deploy the **NVIDIA Device Plugin for Kubernetes** as a DaemonSet.

When configured, our Kubernetes Pod YAMLs for Ollama and Celery will look like this:
```yaml
resources:
  limits:
    nvidia.com/gpu: "1" # Requests exactly 1 physical GPU
```
This passes the physical GPU hardware directly through the Kubernetes abstraction layer into the container, allowing Whisper and Ollama to run at maximum Cuda-accelerated speeds.

---

## 3. The Application Layer (Stateless Pods)

The Frontend (React) and the Core API (FastAPI) are completely stateless. They hold no memory of past requests. 

### Horizontal Pod Autoscaling (HPA)
Because they are stateless, we deploy them as standard Kubernetes `Deployments`. We attach a **Horizontal Pod Autoscaler (HPA)** to the FastAPI deployment. 
*   **Metric:** Target CPU Utilization = 75%.
*   **Behavior:** If user traffic spikes and the API pods begin working hard, the HPA automatically spins up identical replicas (e.g., from 2 pods up to 10 pods) to balance the load, scaling back down when traffic subsides.

### Ingress & Routing
We use the **NGINX Ingress Controller** at the edge of the cluster. It receives all HTTP/HTTPS traffic on Port 443, terminates the SSL/TLS certificates, and routes traffic based on the URL path:
*   Traffic to `/*` routes to the React Frontend Pods.
*   Traffic to `/api/*` routes to the FastAPI Backend Pods.

---

## 4. The Database Layer (Stateful Pods & Persistent Storage)

Databases (PostgreSQL, Qdrant, MinIO, Redis) are "Stateful". If a database pod crashes and restarts, it absolutely must reconnect to the exact same hard drive it was using before, or all data is lost.

### Local Persistent Volumes (NVMe)
Cloud providers have AWS EBS for remote storage. On-premise, we must use the physical hard drives inside the server. We configure **Local Persistent Volumes (PVs)** pointing directly to the server's NVMe SSD arrays. This guarantees extreme read/write speeds, which is critical for the massive I/O required by Vector Databases (Qdrant).

### StatefulSets
We deploy all databases using Kubernetes `StatefulSets` instead of Deployments. 
A StatefulSet guarantees that when `qdrant-pod-0` starts, it permanently binds to `nvme-volume-0`. If the pod dies, Kubernetes will restart it and automatically reattach the exact same NVMe volume, guaranteeing zero data loss.

*   **MinIO:** Deployed as an S3-compatible object store StatefulSet for raw file retention.
*   **PostgreSQL:** Deployed for relational metadata.
*   **Qdrant:** Deployed for fast Cosine Distance vector searches.
*   **Redis:** Deployed for caching and Celery message brokering.

---

## 5. Event-Driven AI Scaling (KEDA)

Standard CPU-based autoscaling fails for background task workers (Celery). If 1,000 files are uploaded simultaneously, CPU usage won't spike until the files are actually being processed. We need the system to scale based on the *length of the queue*, not CPU.

### Enter KEDA (Kubernetes Event-driven Autoscaling)
We deploy KEDA into the cluster. KEDA connects directly to our Redis database and monitors the length of the Celery task queue.

*   **Scale to Zero:** If there are 0 files waiting to be processed, KEDA kills all Celery pods, freeing up massive amounts of RAM and GPU resources on the server.
*   **Burst Scaling:** The moment a user drops 500 files into the UI, KEDA sees the Redis queue jump to 500. It instantly spins up 20 to 50 Celery Worker Pods (depending on the maximum limit we set) on the GPU nodes.
*   The 50 pods chew through the 500 files in parallel, embedding them via SentenceTransformers and extracting audio via Whisper. 
*   Once the Redis queue hits 0 again, KEDA gracefully shuts down the pods.

This guarantees the fastest possible processing times for the user while maintaining perfect server resource efficiency.

---

## 6. Internal LLM Orchestration

Since this is an on-premise, highly secure deployment, we do not want to send confidential company PDFs out to OpenAI's public servers. We run our own private LLMs.

*   **Ollama Service:** We deploy Ollama as a dedicated Deployment on the GPU nodes. It exposes an internal `ClusterIP` service on port `11434`. 
*   **Internal Routing:** The FastAPI pods and Celery pods communicate with Ollama strictly over the internal Kubernetes DNS (`http://ollama-service.default.svc.cluster.local:11434`). This traffic never leaves the physical server, guaranteeing 100% data privacy and compliance.
*   Because Ollama is handling LLM generation, it requires the bulk of the VRAM. The Kubernetes scheduler ensures it shares the GPU efficiently with the transient Celery embedding workers.

---

## 7. The CI/CD Pipeline (True GitOps via ArgoCD)

A massive problem with on-premise servers is firewalls. Standard CI/CD tools (like GitHub Actions) exist on the public internet. They cannot securely "push" deployment commands into a locked-down corporate network without opening dangerous firewall ports.

We solve this using a **Pull-Based GitOps** methodology.

### Phase 1: Continuous Integration (GitHub Actions)
1. A developer pushes code to the `local-devops` or `main` branch on GitHub.
2. A GitHub Action automatically runs unit tests.
3. If tests pass, GitHub Actions builds the Docker images for the Frontend, Backend, and Celery workers.
4. It pushes these images to a secure Container Registry (either a private DockerHub repo, or an internal harbor registry).
5. GitHub Actions updates a separate Git repository (the "Manifest Repo") with the new Docker image tags.

### Phase 2: Continuous Deployment (ArgoCD)
1. **ArgoCD** is an incredibly powerful DevOps tool that runs *inside* our firewalled Kubernetes cluster.
2. ArgoCD constantly reaches out to GitHub (outbound traffic is allowed by firewalls) to watch the Manifest Repo.
3. The moment ArgoCD sees that the GitHub repo has a new Docker image tag, it says: *"My local cluster is out of sync with the Git repository."*
4. ArgoCD automatically pulls down the new image from the registry and performs a Rolling Update on the Kubernetes cluster.
5. It spins up the new pods, waits for them to become healthy, and then slowly kills the old pods. 

**The Result:** Zero-downtime deployments triggered entirely by merging code in Git, without ever exposing the company's internal server network to the public internet.

---

## 8. Observability & Monitoring

A production system is blind without monitoring. Inside the K3s cluster, we deploy the **kube-prometheus-stack**.

*   **Prometheus:** Scrapes metrics from our FastAPI backend, Redis queue lengths, Qdrant search latencies, and GPU temperatures from the NVIDIA plugin.
*   **Grafana:** Provides visual dashboards. If the Ollama GPU runs out of VRAM, or if the Celery workers are failing, Grafana detects the anomaly in Prometheus and sends an automated Slack/Email alert to the DevOps team.
*   **Fluent Bit / Loki:** Aggregates logs from all 50 parallel Celery pods into a single searchable database, so developers don't have to SSH into 50 different machines to read error logs. 

---

## Conclusion
This architecture transforms a basic local Python script into an enterprise-grade, horizontally scalable, self-healing AI engine. It utilizes GitOps for secure, automated deployments, KEDA for dynamic AI workload scaling, and Kubernetes for resilient stateful storage—all while running completely on-premise for maximum data privacy and cost control.
