import os
import uuid
import tempfile
import re
from urllib.parse import urlparse, unquote
import requests
import patoolib
import tempfile
from bs4 import BeautifulSoup
import whisper
import torch
import cv2
from PIL import Image
import io
from transformers import CLIPProcessor, CLIPModel
from sentence_transformers import SentenceTransformer
from langchain.docstore.document import Document
from langchain_community.document_loaders import (
    PyPDFLoader, 
    TextLoader, 
    Docx2txtLoader, 
    UnstructuredExcelLoader, 
    UnstructuredPowerPointLoader,
    CSVLoader,
    UnstructuredFileLoader,
    UnstructuredEPubLoader
)
from langchain.text_splitter import RecursiveCharacterTextSplitter
from minio import Minio
import qdrant_client
from qdrant_client.http import models as rest

PLAIN_TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".css", ".html", ".sh", ".bat", ".json", 
    ".xml", ".yaml", ".yml", ".sql", ".log", ".ini", ".cfg", ".go", ".java",
    ".c", ".cpp", ".cs", ".rb", ".php", ".swift", ".kt", ".ts", ".pl", ".lua", ".r"
}

# Complex documents that need specialized parsing
DOCUMENT_EXTENSIONS = {
    ".pdf", ".docx", ".doc", ".rtf", ".odt", ".epub", ".ppt", ".pptx", 
    ".xls", ".xlsx", ".csv"
}

ARCHIVE_EXTENSIONS = {
    ".zip", ".rar", ".7z", ".tar", ".gz"
}


# --- CLIENTS & MODELS ---
TEXT_COLLECTION_NAME = "sources_text"
MEDIA_COLLECTION_NAME = "sources_media"

text_embedder_model = SentenceTransformer('all-MiniLM-L6-v2')
clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")

minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)
qdrant_client_instance = qdrant_client.QdrantClient(url="http://localhost:6333")


def process_archive(file_path):
    """
    Extracts an archive and processes each file within it.
    """
    # Create a temporary directory that automatically cleans up after itself
    with tempfile.TemporaryDirectory() as temp_dir:
        print(f"--- Extracting archive: {os.path.basename(file_path)} to {temp_dir} ---")
        try:
            # Use patoolib to extract the archive
            patoolib.extract_archive(file_path, outdir=temp_dir)
            
            # Walk through the extracted files and directories
            for root, _, files in os.walk(temp_dir):
                for name in files:
                    extracted_file_path = os.path.join(root, name)
                    print(f"--- Found extracted file: {name} ---")
                    # Recursively call the main ingestion function for each file
                    ingest_file(extracted_file_path)

        except patoolib.util.PatoolError as e:
            print(f"!!!!!! ERROR extracting archive {os.path.basename(file_path)}: {e} !!!!!!")
            # This can happen if the underlying tool (like unrar) is not installed
            # or if the archive is password-protected or corrupt.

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
# --- REPLACE THE 'process_text_based_file' FUNCTION ---
def process_text_based_file(file_path):
    file_ext = os.path.splitext(os.path.basename(file_path).lower())[1]
    if file_ext in PLAIN_TEXT_EXTENSIONS:
        loader = TextLoader(file_path, encoding='utf-8')
    elif file_ext == ".pdf":
        loader = PyPDFLoader(file_path)
    elif file_ext in [".doc", ".docx"]:
        loader = Docx2txtLoader(file_path)
    elif file_ext in [".ppt", ".pptx"]:
        loader = UnstructuredPowerPointLoader(file_path)
    elif file_ext in [".xls", ".xlsx"]:
        loader = UnstructuredExcelLoader(file_path)
    elif file_ext == ".csv":
        loader = CSVLoader(file_path)
    elif file_ext == ".epub":
        loader = UnstructuredEPubLoader(file_path)
    else:
        loader = UnstructuredFileLoader(file_path)
    return loader.load()

def process_audio(file_path):
    print("--- 1. Inside process_audio function ---")
    try:
        model = whisper.load_model("base")
        print("--- 2. Whisper model loaded. Starting transcription... ---")

        result = model.transcribe(file_path, fp16=False)
        
        # This new log will show us the entire raw result from Whisper
        print(f"--- 3. Whisper transcription result: {result} ---")

        text = result.get("text", "").strip()
        print(f"--- 4. Extracted text (before returning): '{text}' ---")

        if text:
            print("--- 5. Text found. Returning Document. ---")
            return [Document(page_content=text)]
        else:
            print("--- 5. No text found. Returning empty list. ---")
            return []

    except Exception as e:
        # This will catch any hidden errors during transcription
        print(f"!!!!!! AN ERROR OCCURRED IN process_audio: {e} !!!!!!")
        return []

# --- CHANGE THE FUNCTION SIGNATURE ---
def store_text_vectors(docs, source_name, source_url, last_modified):
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
    chunked_docs = text_splitter.split_documents(docs)
    if not chunked_docs: return
    vectors = text_embedder_model.encode([doc.page_content for doc in chunked_docs]).tolist()

    # --- CHANGE THE PAYLOAD CREATION ---
    payloads = [
        {
            "page_content": doc.page_content, 
            "metadata": {
                "source": source_url, 
                "file_name": source_name, 
                "chunk_id": i,
                "content_type": "text", # Add this
                "last_modified": last_modified # Add this
            }
        } 
        for i, doc in enumerate(chunked_docs)
    ]
    
    qdrant_client_instance.upsert(collection_name=TEXT_COLLECTION_NAME, points=rest.Batch(ids=[str(uuid.uuid4()) for _ in payloads], vectors=vectors, payloads=payloads), wait=True)
    print(f"Stored {len(chunked_docs)} text vectors for {source_name}")

# --- CHANGE THE FUNCTION SIGNATURE ---
def store_media_vectors(file_path, file_name, source_url, last_modified):
    """
    Processes all media files. It checks the extension to decide whether to
    handle a single image or to extract and process frames from a video.
    """
    file_ext = os.path.splitext(file_name.lower())[1]

    # --- Path 1: Logic for all Image Files ---
    if file_ext in {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".tiff"}:
        pil_image = None
        # Special handling for SVG conversion
        if file_ext == ".svg":
            try:
                from cairosvg import svg2png
                import io
                png_bytes = io.BytesIO()
                svg2png(url=file_path, write_to=png_bytes)
                png_bytes.seek(0)
                pil_image = Image.open(png_bytes)
            except Exception as e:
                print(f"!!!!!! ERROR converting SVG {file_name}: {e} !!!!!!")
                return
        # Open all other standard image types directly
        else:
            try:
                pil_image = Image.open(file_path).convert("RGB")
            except Exception as e:
                print(f"!!!!!! ERROR opening image {file_name}: {e} !!!!!!")
                return
        
        # If we have a valid image, create one vector for it
        if pil_image:
            vector = get_image_embedding(pil_image)
            payload = {"metadata": {"source": source_url, "file_name": file_name, "content_type": "image", "last_modified": last_modified}}
            qdrant_client_instance.upsert(
                collection_name=MEDIA_COLLECTION_NAME,
                points=[rest.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, file_name)), vector=vector, payload=payload)],
                wait=True
            )
            print(f"Stored image vector for {file_name}")

    # --- Path 2: Logic for all Video Files ---
    elif file_ext in {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv"}:
        frames = extract_key_frames(file_path)
        points = []
        # Loop through each extracted frame and create a vector
        for frame_data in frames:
            vector = get_image_embedding(frame_data["image"])
            payload = {"metadata": {"source": source_url, "file_name": file_name, "content_type": "video", "frame": frame_data["frame_number"], "last_modified": last_modified}}
            points.append(rest.PointStruct(id=str(uuid.uuid4()), vector=vector, payload=payload))
        
        # Upsert all frame vectors to Qdrant in one batch
        if points:
            qdrant_client_instance.upsert(collection_name=MEDIA_COLLECTION_NAME, points=points, wait=True)
        print(f"Stored {len(frames)} video frame vectors for {file_name}")


def ingest_file(file_path):
    """
    The main dispatcher function. It identifies a file's type and sends it
    to the appropriate processing function. The order of checks is critical.
    """
    try:
        file_name = os.path.basename(file_path)
        print(f"--- Starting ingestion for: {file_name} ---")

        # This check must happen before the file is uploaded to MinIO
        # because we don't store the archive itself, only its contents.
        file_ext = os.path.splitext(file_name.lower())[1]

        # 1. Handle archives FIRST. This is the most important step.
        # If it's an archive, we extract and recursively process its contents, then stop.
        if file_ext in ARCHIVE_EXTENSIONS:
            process_archive(file_path)
            return # Stop further processing for the archive file itself

        # If it's not an archive, proceed with uploading to MinIO and processing.
        bucket_name = "documents"
        minio_client.fput_object(bucket_name, file_name, file_path)
        source_url = f"http://localhost:9000/{bucket_name}/{file_name}"
        last_modified = os.path.getmtime(file_path)

        # Clean up any previous versions of this file from Qdrant
        for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
            qdrant_client_instance.delete(
                collection_name=coll_name,
                points_selector=rest.FilterSelector(filter=rest.Filter(must=[
                    rest.FieldCondition(key="metadata.file_name", match=rest.MatchValue(value=file_name))
                ]))
            )

        # 2. Handle specific media types
        if file_ext in {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".tiff"}:
            print(f"--- Processing image file: {file_name} ---")
            store_media_vectors(file_path, file_name, source_url, last_modified)

        elif file_ext in {".mp4", ".mov", ".avi", ".mkv"}:
            print(f"--- Processing video file: {file_name} ---")
            store_media_vectors(file_path, file_name, source_url, last_modified)
            documents = process_audio(file_path)
            if documents:
                store_text_vectors(documents, file_name, source_url, last_modified)

        elif file_ext in {".mp3", ".wav", ".m4a"}:
            print(f"--- Processing audio file: {file_name} ---")
            documents = process_audio(file_path)
            if documents:
                store_text_vectors(documents, file_name, source_url, last_modified)
        
        # 3. Handle all text-based document types
        elif file_ext in PLAIN_TEXT_EXTENSIONS or file_ext in DOCUMENT_EXTENSIONS:
            print(f"--- Processing text/document file: {file_name} ---")
            documents = process_text_based_file(file_path)
            if documents:
                store_text_vectors(documents, file_name, source_url, last_modified)
        
        # 4. Catch any remaining unsupported types
        else:
            print(f"--- WARNING: Unsupported file type, skipping: {file_ext} ---")

    except Exception as e:
        print(f"!!!!!! A CRITICAL ERROR occurred in ingest_file for {file_path}: {e} !!!!!!")



def ingest_url(url):
    """
    Downloads content from a URL, intelligently handling HTML pages vs. direct file links,
    and then processes the resulting file.
    """
    try:
        headers = {'User-Agent': 'Mozilla/5.0'}
        with requests.get(url, headers=headers, allow_redirects=True, timeout=30, stream=True) as response:
            response.raise_for_status()
            content_type = response.headers.get('Content-Type', '')

            with tempfile.TemporaryDirectory() as temp_dir:
                parsed_url = urlparse(url)
                original_filename = os.path.basename(unquote(parsed_url.path))

                # Handle HTML pages by creating a clean .txt filename
                if 'text/html' in content_type:
                    original_filename = re.sub(r'[\W_]+', '_', parsed_url.netloc + parsed_url.path) + ".txt"
                
                # THE FIX IS HERE: Force .pdf extension for PDF content types
                elif 'application/pdf' in content_type and not original_filename.lower().endswith('.pdf'):
                    original_filename += ".pdf"

                # Fallback for URLs with no filename in the path
                if not original_filename or original_filename == ".pdf":
                    original_filename = "downloaded_file.pdf" if 'application/pdf' in content_type else "scraped_page.txt"

                temp_file_path = os.path.join(temp_dir, original_filename)
                print(f"Downloading content from '{url}' to temporary file '{temp_file_path}'")

                # Save the content to the correctly named temporary file
                with open(temp_file_path, 'wb') as f:
                    # For HTML, we need to get the full content to scrape it
                    if 'text/html' in content_type:
                        full_response = requests.get(url, headers=headers, timeout=30)
                        soup = BeautifulSoup(full_response.content, 'html.parser')
                        text_content = soup.body.get_text(separator='\n', strip=True) if soup.body else ""
                        f.write(text_content.encode('utf-8'))
                    else: # For all other files, stream the raw content
                        for chunk in response.iter_content(chunk_size=8192):
                            f.write(chunk)
                
                # Now, ingest the correctly named temporary file
                ingest_file(temp_file_path)
            
    except requests.RequestException as e:
        print(f"Could not process URL {url}: {e}")