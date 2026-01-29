# In backend/retrieval.py

import json
from llm_services import get_ollama_response
from qdrant_client import QdrantClient, models
from sentence_transformers import CrossEncoder
from minio import Minio
import io

from config import settings

reranker = CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')
qdrant_client = QdrantClient(url=settings.qdrant_url)
TEXT_COLLECTION_NAME = settings.text_collection_name
MEDIA_COLLECTION_NAME = settings.media_collection_name
minio_client = Minio(
    settings.minio_endpoint,
    access_key=settings.minio_access_key,
    secret_key=settings.minio_secret_key,
    secure=settings.minio_secure
)


def answer_from_focused_files(question: str, chat_history: list, active_files: list, user_email: str) -> dict:
    """
    Performs a direct RAG operation by retrieving all text chunks for the
    user-selected files directly from Qdrant.
    """
    print(f"--- Performing focused RAG on {len(active_files)} file(s). ---")
    
    try:
        # Step 1: Build a filter to retrieve ALL text chunks for the focused files
        focus_filter = models.Filter(
            must=[
                models.FieldCondition(key="metadata.user_email", match=models.MatchValue(value=user_email)),
                models.FieldCondition(
                    key="metadata.file_name",
                    match=models.MatchAny(any=active_files)
                )
            ]
        )

        # Step 2: Scroll through Qdrant to get all relevant text chunks
        retrieved_chunks, _ = qdrant_client.scroll(
            collection_name=TEXT_COLLECTION_NAME,
            scroll_filter=focus_filter,
            limit=1000  # Set a high limit to get all chunks for the focused files
        )

        if not retrieved_chunks:
            return {
                "answer": "I could not retrieve the text content for the selected files. They might be image-only files.",
                "results": []
            }

        # Step 3: Assemble the context for the LLM from the retrieved chunks
        full_context = ""
        # We group by filename to present the context logically to the LLM
        from collections import defaultdict
        chunks_by_file = defaultdict(list)
        for chunk in retrieved_chunks:
            chunks_by_file[chunk.payload['metadata']['file_name']].append(chunk.payload['page_content'])

        for file_name, chunks in chunks_by_file.items():
            full_context += f"--- Content from file: {file_name} ---\n"
            full_context += "\n".join(chunks)
            full_context += "\n\n"
        
        # Step 4: Generate the final answer using the full context
        prompt = f"""
        You are an intelligent assistant. Your task is to answer the user's question based ONLY on the full content of the provided documents.
        Do not use any outside knowledge. Be concise and directly answer the question.
        If the answer is not present in the provided documents, explicitly state that.

        CHAT HISTORY:
        {json.dumps(chat_history)}

        FULL DOCUMENT CONTENT:
        {full_context}

        USER QUESTION:
        "{question}"

        ANSWER:
        """
        
        final_answer = get_ollama_response(prompt)

        return {
            "answer": final_answer,
            "results": [chunk.payload for chunk in retrieved_chunks]
        }

    except Exception as e:
        print(f"!!!!!! ERROR in focused RAG for user {user_email}: {e} !!!!!!")
        raise HTTPException(status_code=500, detail="An error occurred during focused RAG.")


def decompose_query_with_llm(question: str, chat_history: list = []) -> dict:
    # ... (This function remains unchanged from before)
    history_str = "\n".join([f"{msg['sender']}: {msg['text']}" for msg in chat_history])
    prompt = f"""
    You are an expert search query analyst...
    ...
    Analyze the following user question and chat history, then return ONLY the structured JSON object.
    If no specific entities like authors or projects are found, you MUST still return the full JSON structure with empty values.

    CHAT HISTORY:
    ---
    {history_str}
    ---
    ...
    """
    try:
        response_str = get_ollama_response(prompt)
        json_block = response_str[response_str.find('{'):response_str.rfind('}')+1]
        if not json_block:
             # If no JSON is found, raise an error to trigger the fallback
             raise ValueError("No JSON object found in the LLM response.")
        return json.loads(json_block)
    except Exception as e:
        print(f"!!!!!! ERROR in Query Decomposition: {e} !!!!!!")
        return { "semantic_content": question, "filename_keywords": [], "metadata_filters": {}, "visual_description": "" }


# --- NEW FUNCTION: The Core Search Logic ---
def search_knowledge_hub(query_text_for_reranking: str, query_vector: list, user_email: str, metadata_filters: dict) -> list:
    """
    Performs a multi-pronged search in Qdrant based on the decomposed query,
    then re-ranks the results for maximum accuracy.
    """
    # 1. Build the Metadata Filter
    # This allows us to narrow the search based on extracted topics, authors, etc.
    query_filter = models.Filter(
        must=[
            models.FieldCondition(key="metadata.user_email", match=models.MatchValue(value=user_email))
        ]
    )
    if metadata_filters:
        for key, value in metadata_filters.items():
            query_filter.must.append(
                models.FieldCondition(key=f"metadata.{key}", match=models.MatchValue(value=value))
            )
            
    # 2. Perform Initial Retrieval
    # We get a larger set of candidates from the vector search (e.g., top 50).
    search_results = qdrant_client.search(
        collection_name=TEXT_COLLECTION_NAME,
        query_vector=query_vector, # We need to embed this
        query_filter=query_filter,
        limit=50,
        with_payload=True
    )
    
    # 3. Re-ranking for Accuracy
    if not search_results:
        return []

    # Prepare pairs of [question, context] for the re-ranker
    rerank_pairs = [[query_text_for_reranking, hit.payload["page_content"]] for hit in search_results]

    print(f"--- Re-ranking {len(rerank_pairs)} potential results... ---")
    scores = reranker.predict(rerank_pairs)

    # Combine results with their new scores
    scored_results = list(zip(scores, search_results))

    print(f"DEBUG: Reranker Scores: {[(score, result.payload['metadata']['file_name']) for score, result in scored_results]}")

    # A score above 0.1 for this model indicates a reasonably confident match.
    # We will discard anything below this threshold.
    CONFIDENCE_THRESHOLD = 0.05
    
    # Filter and keep track of scores with results
    confident_scored_results = [(score, result) for score, result in scored_results if score > CONFIDENCE_THRESHOLD]
    
    # Sort by score in descending order
    confident_scored_results.sort(key=lambda x: x[0], reverse=True)
    
    # Extract just the results, preserving the score in the result object for debugging
    confident_results = []
    seen_files = set()  # Track seen files to avoid duplicates
    for score, result in confident_scored_results:
        file_name = result.payload['metadata']['file_name']
        # Only add if we haven't seen this file yet (deduplication)
        if file_name not in seen_files:
            result.score = score  # Attach score to result for reference
            confident_results.append(result)
            seen_files.add(file_name)

    # --- END OF NEW LOGIC ---

    # Return the top 5 unique results
    return confident_results[:5]