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
from celery_worker import process_file_task

load_dotenv()

QDRANT_COLLECTION_NAME = "my_documents"
embeddings = SentenceTransformerEmbeddings(model_name="all-MiniLM-L6-v2")
qdrant_client_instance = qdrant_client.QdrantClient(url="http://localhost:6333")

app = FastAPI(title="Knowledge Hub API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class Query(BaseModel): question: str
class FilenameRequest(BaseModel): filename: str

@app.get("/sources")
def get_sources():
    try:
        points, _ = qdrant_client_instance.scroll(collection_name=QDRANT_COLLECTION_NAME, limit=10000, with_payload=True, with_vectors=False)
        unique_filenames = { p.payload['metadata']['file_name'] for p in points if p.payload and 'metadata' in p.payload and 'file_name' in p.payload['metadata'] }
        return {"sources": list(unique_filenames)}
    except Exception as e:
        print(f"Error getting sources: {e}")
        return {"sources": []}

@app.post("/upload")
def upload_document(file: UploadFile = File(...)):
    temp_dir = "temp_files"
    os.makedirs(temp_dir, exist_ok=True)
    temp_file_path = os.path.join(temp_dir, file.filename)
    with open(temp_file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    process_file_task.delay(temp_file_path)
    return {"status": "success", "filename": file.filename, "message": "File accepted for background processing."}

@app.post("/delete")
def delete_document(request: FilenameRequest):
    filename_to_delete = request.filename
    print(f"\n--- DELETE REQUEST FOR: '{filename_to_delete}' ---")
    try:
        result = qdrant_client_instance.delete(
            collection_name=QDRANT_COLLECTION_NAME,
            points_selector=rest.FilterSelector(
                filter=rest.Filter(
                    must=[
                        rest.FieldCondition(
                            key="metadata.file_name",
                            match=rest.MatchValue(value=filename_to_delete)
                        )
                    ]
                )
            )
        )
        print(f"--> SUCCESS: Sent delete command to Qdrant. Result: {result}")
    except Exception as e:
        print(f"--> ERROR: An exception occurred during Qdrant operations: {e}")
    try:
        minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
        minio_client.remove_object("documents", filename_to_delete)
        print(f"--> SUCCESS: Deleted '{filename_to_delete}' from MinIO.")
    except Exception as e:
        print(f"--> ERROR: Could not delete from MinIO: {e}")
    return {"status": "success", "deleted_filename": filename_to_delete}

@app.post("/ask")
def ask_question(query: Query):
    qdrant_retriever = Qdrant(client=qdrant_client_instance, collection_name=QDRANT_COLLECTION_NAME, embeddings=embeddings).as_retriever()
    found_docs = qdrant_retriever.get_relevant_documents(query.question)
    return {"results": found_docs}

@app.get("/")
def read_root():
    return {"message": "Welcome to the Knowledge Hub API"}