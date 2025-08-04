import qdrant_client

# This is the vector size for our CLIP image model
CLIP_VECTOR_SIZE = 512
COLLECTION_NAME = "my_documents"

# Connect to the Qdrant client
client = qdrant_client.QdrantClient(url="http://localhost:6333")

def setup_qdrant_collection():
    """
    Deletes the old collection if it exists and creates a new one
    with the correct vector size for multimodal data.
    """
    try:
        # Check if the collection exists
        client.get_collection(collection_name=COLLECTION_NAME)
        print(f"Collection '{COLLECTION_NAME}' already exists. Deleting it.")
        # Delete the old, misconfigured collection
        client.delete_collection(collection_name=COLLECTION_NAME)
        print("Old collection deleted.")
    except Exception:
        print(f"Collection '{COLLECTION_NAME}' does not exist. No need to delete.")

    # Create the new collection with the correct vector size
    print(f"Creating new collection '{COLLECTION_NAME}' with vector size {CLIP_VECTOR_SIZE}...")
    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=qdrant_client.http.models.VectorParams(
            size=CLIP_VECTOR_SIZE,
            distance=qdrant_client.http.models.Distance.COSINE
        )
    )
    print("Collection created successfully.")

if __name__ == "__main__":
    setup_qdrant_collection()