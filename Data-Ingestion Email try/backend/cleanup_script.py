import qdrant_client
from qdrant_client.http import models as rest

# --- CONFIGURATION ---
# The URL of your Qdrant instance
QDRANT_URL = "http://localhost:6333"
# The name of the collection to clean up
COLLECTION_NAME = "sources_media"
# IMPORTANT: Set the email of the user whose data you want to delete
USER_EMAIL_TO_CLEAN = "69legendt@gmail.com" 

def run_cleanup():
    """
    Connects to Qdrant and deletes all points in the specified collection
    that match the user's email.
    """
    if USER_EMAIL_TO_CLEAN == "YOUR_EMAIL_HERE@example.com":
        print("!!!!!! ERROR: Please set the USER_EMAIL_TO_CLEAN variable before running. !!!!!!")
        return

    print(f"--- Starting cleanup for user: {USER_EMAIL_TO_CLEAN} in collection: {COLLECTION_NAME} ---")

    # Initialize the Qdrant client
    client = qdrant_client.QdrantClient(url=QDRANT_URL)

    # Create a filter to target only the points for the specified user
    user_filter = rest.Filter(
        must=[
            rest.FieldCondition(
                key="metadata.user_email",
                match=rest.MatchValue(value=USER_EMAIL_TO_CLEAN)
            )
        ]
    )

    # Safety check: Ask for confirmation before deleting
    try:
        # First, let's see how many points we are about to delete
        count_result = client.count(
            collection_name=COLLECTION_NAME,
            count_filter=user_filter,
            exact=True
        )
        point_count = count_result.count
        
        if point_count == 0:
            print("--- No matching points found for this user. Nothing to delete. ---")
            return

        print(f"--- Found {point_count} points to delete. ---")
        confirmation = input("Are you sure you want to permanently delete these points? (yes/no): ")
        
        if confirmation.lower() != 'yes':
            print("--- Cleanup cancelled by user. ---")
            return

    except Exception as e:
        print(f"Could not count points, proceeding with caution. Error: {e}")
        confirmation = input(f"WARNING: Could not count points. Are you sure you want to proceed with deleting points for {USER_EMAIL_TO_CLEAN}? (yes/no): ")
        if confirmation.lower() != 'yes':
            print("--- Cleanup cancelled by user. ---")
            return

    # Perform the delete operation
    try:
        print("--- Deleting points... ---")
        client.delete(
            collection_name=COLLECTION_NAME,
            points_selector=rest.FilterSelector(filter=user_filter),
        )
        print("--- Cleanup complete. All specified points have been deleted. ---")
    except Exception as e:
        print(f"!!!!!! An error occurred during deletion: {e} !!!!!!")
        print("--- Cleanup failed. ---")

if __name__ == "__main__":
    run_cleanup()
