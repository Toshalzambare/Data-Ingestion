import qdrant_client
from config import settings

TEXT_VECTOR_SIZE = 384   # For all-MiniLM-L6-v2
MEDIA_VECTOR_SIZE = 512  # For CLIP model
TEXT_COLLECTION_NAME = settings.text_collection_name
MEDIA_COLLECTION_NAME = settings.media_collection_name

client = qdrant_client.QdrantClient(url=settings.qdrant_url)

def setup_collections():
    """Creates two separate collections for text and media."""
    # Delete old collections if they exist
    for name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME, "my_documents"]:
        try:
            client.get_collection(collection_name=name)
            print(f"Deleting old collection: {name}")
            client.delete_collection(collection_name=name)
        except Exception:
            pass # Collection didn't exist, which is fine

    # Create collection for text documents
    client.create_collection(
        collection_name=TEXT_COLLECTION_NAME,
        vectors_config=qdrant_client.http.models.VectorParams(
            size=TEXT_VECTOR_SIZE,
            distance=qdrant_client.http.models.Distance.COSINE
        )
    )
    print(f"Created text collection: '{TEXT_COLLECTION_NAME}'")

    # Create collection for images and videos
    client.create_collection(
        collection_name=MEDIA_COLLECTION_NAME,
        vectors_config=qdrant_client.http.models.VectorParams(
            size=MEDIA_VECTOR_SIZE,
            distance=qdrant_client.http.models.Distance.COSINE
        )
    )
    print(f"Created media collection: '{MEDIA_COLLECTION_NAME}'")

if __name__ == "__main__":
    setup_collections()