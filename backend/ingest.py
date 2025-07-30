import os
from langchain_community.document_loaders import PyPDFLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.embeddings.sentence_transformer import SentenceTransformerEmbeddings
from langchain_community.vectorstores import Qdrant
from minio import Minio

QDRANT_COLLECTION_NAME = "my_documents"
embeddings = SentenceTransformerEmbeddings(model_name="all-MiniLM-L6-v2")
minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)

def process_and_store_document(file_path):
    file_name = os.path.basename(file_path)
    bucket_name = "documents"

    print(f"--- Ingesting: {file_name} from path: {file_path} ---")

    found = minio_client.bucket_exists(bucket_name)
    if not found:
        minio_client.make_bucket(bucket_name)

    minio_client.fput_object(bucket_name, file_name, file_path)
    minio_url = f"http://localhost:9000/{bucket_name}/{file_name}"

    loader = PyPDFLoader(file_path)
    documents = loader.load()
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
    docs = text_splitter.split_documents(documents)
    
    last_modified_time = os.path.getmtime(file_path)
    
    for i, doc in enumerate(docs):
        doc.metadata = {
            "source": minio_url,
            "file_name": file_name,
            "chunk_id": i,
            "last_modified": last_modified_time
        }
     # NEW: Add this print statement to see the exact metadata
    print(f"--- [DEBUG] METADATA BEING SAVED TO QDRANT ---")
    for doc in docs:
        print(doc.metadata)
    print(f"--------------------------------------------")

    Qdrant.from_documents(
        documents=docs,
        embedding=embeddings,
        url="http://localhost:6333",
        collection_name=QDRANT_COLLECTION_NAME,
    )
    print(f"--- Finished storing vectors for {file_name} ---")