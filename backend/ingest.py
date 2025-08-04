import os
import requests
from bs4 import BeautifulSoup
import whisper
import tempfile
import re
import uuid
from urllib.parse import urlparse, unquote
from langchain.docstore.document import Document
from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.embeddings.sentence_transformer import SentenceTransformerEmbeddings
from minio import Minio
import qdrant_client
from qdrant_client.http import models as rest
from PIL import Image
from sentence_transformers import SentenceTransformer

# --- CLIENTS & MODELS ---
QDRANT_COLLECTION_NAME = "my_documents"
CLIP_VECTOR_SIZE = 512

text_embedder_model = SentenceTransformer('all-MiniLM-L6-v2')
image_embedder_model = SentenceTransformer('clip-ViT-B-32')

minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
qdrant_client_instance = qdrant_client.QdrantClient(url="http://localhost:6333")

# --- PROCESSORS & STORAGE FUNCTIONS ---

def process_pdf(file_path):
    loader = PyPDFLoader(file_path)
    return loader.load()

def process_audio(file_path):
    model = whisper.load_model("base")
    result = model.transcribe(file_path, fp16=False)
    return [Document(page_content=result["text"])] if result.get("text", "").strip() else []

def process_txt(file_path):
    loader = TextLoader(file_path)
    return loader.load()

def process_docx(file_path):
    loader = Docx2txtLoader(file_path)
    return loader.load()

def store_text_in_db(docs, source_name, source_url):
    if not docs:
        print(f"No document content to store for {source_name}.")
        return

    qdrant_client_instance.delete(
        collection_name=QDRANT_COLLECTION_NAME,
        points_selector=rest.FilterSelector(filter=rest.Filter(must=[rest.FieldCondition(key="metadata.file_name", match=rest.MatchValue(value=source_name))]))
    )

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
    chunked_docs = text_splitter.split_documents(docs)

    if not chunked_docs or not [doc.page_content for doc in chunked_docs if doc.page_content]:
        print(f"No text content found in chunks for {source_name}. Skipping embedding.")
        return

    vectors = text_embedder_model.encode([doc.page_content for doc in chunked_docs]).tolist()

    if not vectors:
        print(f"Vector encoding resulted in an empty list for {source_name}. Skipping.")
        return

    padded_vectors = []
    text_vector_size = len(vectors[0])
    if text_vector_size < CLIP_VECTOR_SIZE:
        for vec in vectors:
            padding = [0.0] * (CLIP_VECTOR_SIZE - text_vector_size)
            padded_vectors.append(vec + padding)
    else:
        padded_vectors = vectors

    payloads = []
    for i, doc in enumerate(chunked_docs):
        payloads.append({
            "page_content": doc.page_content,
            "metadata": {
                "source": source_url, "file_name": source_name, "chunk_id": i,
                "last_modified": doc.metadata.get('last_modified'), "content_type": "text"
            }
        })

    qdrant_client_instance.upsert(
        collection_name=QDRANT_COLLECTION_NAME,
        points=rest.Batch(ids=[str(uuid.uuid4()) for _ in chunked_docs], vectors=padded_vectors, payloads=payloads),
        wait=True
    )
    print(f"--- Finished storing text vectors for {source_name} ---")

def store_image_in_db(file_path, file_name, source_url):
    print(f"--- Generating image vector for: {file_name} ---")
    point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, file_name))

    pil_image = Image.open(file_path)
    vector = image_embedder_model.encode(pil_image).tolist()

    payload = {
        "page_content": "",
        "metadata": {
            "source": source_url, "file_name": file_name,
            "last_modified": os.path.getmtime(file_path), "content_type": "image"
        }
    }

    qdrant_client_instance.upsert(
        collection_name=QDRANT_COLLECTION_NAME,
        points=[rest.PointStruct(id=point_id, vector=vector, payload=payload)],
        wait=True
    )
    print(f"--- Finished storing image vector for {file_name} with ID: {point_id} ---")

def ingest_file(file_path):
    file_name = os.path.basename(file_path)
    bucket_name = "documents"

    found = minio_client.bucket_exists(bucket_name)
    if not found: minio_client.make_bucket(bucket_name)
    minio_client.fput_object(bucket_name, file_name, file_path)
    source_url = f"http://localhost:9000/{bucket_name}/{file_name}"

    if file_name.lower().endswith((".jpg", ".jpeg", ".png")):
        store_image_in_db(file_path, file_name, source_url)
    elif file_name.lower().endswith(".pdf"):
        documents = process_pdf(file_path)
        last_modified_time = os.path.getmtime(file_path)
        for doc in documents:
            if 'metadata' not in doc: doc.metadata = {}
            doc.metadata['last_modified'] = last_modified_time
        store_text_in_db(documents, file_name, source_url)
    elif file_name.lower().endswith((".mp3", ".wav", ".m4a", ".mp4")):
        documents = process_audio(file_path)
        last_modified_time = os.path.getmtime(file_path)
        for doc in documents:
            if 'metadata' not in doc: doc.metadata = {}
            doc.metadata['last_modified'] = last_modified_time
        store_text_in_db(documents, file_name, source_url)
    elif file_name.lower().endswith(".txt"):
        documents = process_txt(file_path)
        last_modified_time = os.path.getmtime(file_path)
        for doc in documents:
            if 'metadata' not in doc: doc.metadata = {}
            doc.metadata['last_modified'] = last_modified_time
        store_text_in_db(documents, file_name, source_url)
    elif file_name.lower().endswith(".docx"):
        documents = process_docx(file_path)
        last_modified_time = os.path.getmtime(file_path)
        for doc in documents:
            if 'metadata' not in doc: doc.metadata = {}
            doc.metadata['last_modified'] = last_modified_time
        store_text_in_db(documents, file_name, source_url)
    else:
        print(f"Unsupported file type: {file_name}")

def ingest_url(url):
    try:
        headers = {'User-Agent': 'Mozilla/5.0'}
        with requests.get(url, headers=headers, allow_redirects=True, timeout=30, stream=True) as response:
            response.raise_for_status()
            content_type = response.headers.get('Content-Type', '')

            with tempfile.TemporaryDirectory() as temp_dir:
                original_filename = os.path.basename(unquote(urlparse(url).path))

                # Fix: force .pdf if it's a PDF response without extension
                if 'application/pdf' in content_type and not original_filename.lower().endswith(".pdf"):
                    original_filename += ".pdf"

                if 'text/html' in content_type:
                    original_filename = re.sub(r'[\W_]+', '_', urlparse(url).netloc + urlparse(url).path) + ".txt"

                if not original_filename:
                    original_filename = "scraped_page.txt"

                temp_file_path = os.path.join(temp_dir, original_filename)
                print(f"Downloading content from '{url}' to '{temp_file_path}'")

                with open(temp_file_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)

                if 'text/html' in content_type:
                    with open(temp_file_path, 'r', encoding='utf-8', errors='replace') as f:
                        soup = BeautifulSoup(f.read(), 'html.parser')
                    text_content = soup.body.get_text(separator='\n', strip=True) if soup.body else ""
                    with open(temp_file_path, 'w', encoding='utf-8') as f:
                        f.write(text_content)

                ingest_file(temp_file_path)

    except requests.RequestException as e:
        print(f"Could not process URL {url}: {e}")
