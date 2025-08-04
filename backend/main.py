from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
import qdrant_client
import shutil
import os
from minio import Minio
from qdrant_client.http import models as rest
from langchain_community.vectorstores import Qdrant
from langchain_community.embeddings.sentence_transformer import SentenceTransformerEmbeddings
from fastapi.middleware.cors import CORSMiddleware
# Correctly import the new celery tasks
from celery_worker import ingest_file_task, ingest_url_task

load_dotenv()

QDRANT_COLLECTION_NAME = "my_documents"
embeddings = SentenceTransformerEmbeddings(model_name="all-MiniLM-L6-v2")
qdrant_client_instance = qdrant_client.QdrantClient(url="http://localhost:6333")

app = FastAPI(title="Knowledge Hub API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class Query(BaseModel): question: str
class FilenameRequest(BaseModel): filename: str
class UrlRequest(BaseModel): url: str # New model for URL requests

@app.get("/sources")
def get_sources():
    try:
        points, _ = qdrant_client_instance.scroll(collection_name=QDRANT_COLLECTION_NAME, limit=10000, with_payload=True, with_vectors=False)
        unique_filenames = { p.payload['metadata']['file_name'] for p in points if p.payload and 'metadata' in p.payload and 'file_name' in p.payload['metadata'] }
        return {"sources": list(unique_filenames)}
    except Exception:
        return {"sources": []}

@app.post("/upload")
def upload_document(file: UploadFile = File(...)):
    temp_dir = "temp_files"
    os.makedirs(temp_dir, exist_ok=True)
    temp_file_path = os.path.join(temp_dir, file.filename)
    with open(temp_file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    ingest_file_task.delay(temp_file_path)
    return {"status": "success", "filename": file.filename, "message": "File accepted for background processing."}

@app.post("/ingest_url", summary="Ingest a web page from a URL")
def ingest_from_url(request: UrlRequest):
    """Accepts a URL and hands it off to a background worker."""
    ingest_url_task.delay(request.url)
    return {"status": "success", "url": request.url, "message": "URL accepted for background processing."}


@app.post("/delete")
def delete_document(request: FilenameRequest):
    filename_to_delete = request.filename
    try:
        result = qdrant_client_instance.delete(
            collection_name=QDRANT_COLLECTION_NAME,
            points_selector=rest.FilterSelector(filter=rest.Filter(must=[rest.FieldCondition(key="metadata.file_name",match=rest.MatchValue(value=filename_to_delete))]))
        )
    except Exception as e:
        print(f"Error during Qdrant operations: {e}")
    try:
        minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
        minio_client.remove_object("documents", filename_to_delete)
    except Exception as e:
        print(f"Error deleting from MinIO: {e}")
    return {"status": "success", "deleted_filename": filename_to_delete}

@app.post("/ask")
def ask_question(query: Query):
    # THE FIX IS HERE: Use the multimodal model to search for both text and images
    query_vector = image_embedder_model.encode(query.question).tolist()

    # Search Qdrant directly with the vector
    hits = qdrant_client_instance.search(
        collection_name=QDRANT_COLLECTION_NAME,
        query_vector=query_vector,
        limit=5 # Return the top 5 results
    )

    # Reformat the raw Qdrant results into the structure our frontend expects
    found_docs = []
    for hit in hits:
        doc = {
            "page_content": hit.payload.get("page_content", ""), # Gracefully handle images with no page_content
            "metadata": hit.payload.get("metadata", {})
        }
        found_docs.append(doc)
    
    return {"results": found_docs}

@app.get("/")
def read_root():
    return {"message": "Welcome to the Knowledge Hub API"}