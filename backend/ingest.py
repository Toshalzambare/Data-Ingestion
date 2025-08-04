import os
import uuid
import tempfile
import re
from urllib.parse import urlparse, unquote
import requests
from bs4 import BeautifulSoup
import whisper
import torch
import cv2
from PIL import Image
from transformers import CLIPProcessor, CLIPModel
from sentence_transformers import SentenceTransformer
from langchain.docstore.document import Document
from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from minio import Minio
import qdrant_client
from qdrant_client.http import models as rest

# --- CLIENTS & MODELS ---
TEXT_COLLECTION_NAME = "sources_text"
MEDIA_COLLECTION_NAME = "sources_media"

text_embedder_model = SentenceTransformer('all-MiniLM-L6-v2')
clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")

minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
qdrant_client_instance = qdrant_client.QdrantClient(url="http://localhost:6333")


# --- EMBEDDING FUNCTIONS ---
def get_image_embedding(pil_image):
    inputs = clip_processor(images=pil_image, return_tensors="pt")
    with torch.no_grad():
        outputs = clip_model.get_image_features(**inputs)
    return outputs[0].numpy().tolist()

def extract_key_frames(video_path, frame_interval=30):
    cap = cv2.VideoCapture(video_path)
    frames = []
    i = 0
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret: break
        if i % frame_interval == 0:
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            frames.append({"frame_number": i, "image": img})
        i += 1
    cap.release()
    return frames

# --- PROCESSORS & STORAGE ---
def process_text_based_file(file_path):
    file_name = os.path.basename(file_path)
    if file_name.lower().endswith(".pdf"): loader = PyPDFLoader(file_path)
    elif file_name.lower().endswith(".docx"): loader = Docx2txtLoader(file_path)
    else: loader = TextLoader(file_path)
    return loader.load()

def process_audio(file_path):
    model = whisper.load_model("base")
    result = model.transcribe(file_path, fp16=False)
    return [Document(page_content=result["text"])] if result.get("text", "").strip() else []

def store_text_vectors(docs, source_name, source_url):
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
    chunked_docs = text_splitter.split_documents(docs)
    if not chunked_docs: return
    vectors = text_embedder_model.encode([doc.page_content for doc in chunked_docs]).tolist()
    payloads = [{"page_content": doc.page_content, "metadata": {"source": source_url, "file_name": source_name, "chunk_id": i}} for i, doc in enumerate(chunked_docs)]
    qdrant_client_instance.upsert(collection_name=TEXT_COLLECTION_NAME, points=rest.Batch(ids=[str(uuid.uuid4()) for _ in payloads], vectors=vectors, payloads=payloads), wait=True)
    print(f"Stored {len(chunked_docs)} text vectors for {source_name}")

def store_media_vectors(file_path, file_name, source_url):
    if file_name.lower().endswith((".jpg", ".jpeg", ".png")):
        pil_image = Image.open(file_path)
        vector = get_image_embedding(pil_image)
        payload = {"metadata": {"source": source_url, "file_name": file_name, "content_type": "image"}}
        qdrant_client_instance.upsert(collection_name=MEDIA_COLLECTION_NAME, points=[rest.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, file_name)), vector=vector, payload=payload)], wait=True)
        print(f"Stored image vector for {file_name}")
    
    elif file_name.lower().endswith((".mp4", ".mov", ".avi")):
        frames = extract_key_frames(file_path)
        points = []
        for frame_data in frames:
            vector = get_image_embedding(frame_data["image"])
            payload = {"metadata": {"source": source_url, "file_name": file_name, "content_type": "video", "frame": frame_data["frame_number"]}}
            points.append(rest.PointStruct(id=str(uuid.uuid4()), vector=vector, payload=payload))
        if points:
            qdrant_client_instance.upsert(collection_name=MEDIA_COLLECTION_NAME, points=points, wait=True)
        print(f"Stored {len(frames)} video frame vectors for {file_name}")

# --- MAIN INGESTION DISPATCHER ---
def ingest_file(file_path):
    file_name = os.path.basename(file_path)
    bucket_name = "documents"
    minio_client.fput_object(bucket_name, file_name, file_path)
    source_url = f"http://localhost:9000/{bucket_name}/{file_name}"

    for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
        qdrant_client_instance.delete(collection_name=coll_name, points_selector=rest.FilterSelector(filter=rest.Filter(must=[rest.FieldCondition(key="metadata.file_name", match=rest.MatchValue(value=file_name))])))

    if file_name.lower().endswith((".jpg", ".jpeg", ".png", ".mp4", ".mov", ".avi")):
        store_media_vectors(file_path, file_name, source_url)
    elif file_name.lower().endswith((".mp3", ".wav", ".m4a")):
        documents = process_audio(file_path)
        if documents: store_text_vectors(documents, file_name, source_url)
    elif file_name.lower().endswith((".pdf", ".docx", ".txt")):
        documents = process_text_based_file(file_path)
        if documents: store_text_vectors(documents, file_name, source_url)
    else:
        print(f"Unsupported file type: {file_name}")