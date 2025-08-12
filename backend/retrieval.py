# In backend/retrieval.py

import json
from llm_services import get_gemini_response
from qdrant_client import QdrantClient, models
from sentence_transformers import CrossEncoder
from minio import Minio
import io

# --- CLIENTS & MODELS ---
# This is a lightweight but powerful model specifically for re-ranking search results.
# It will be downloaded automatically the first time it's used.
reranker = CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')
qdrant_client = QdrantClient(url="http://localhost:6333")
TEXT_COLLECTION_NAME = "sources_text"
MEDIA_COLLECTION_NAME = "sources_media"
minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)


def answer_from_focused_files(question: str, chat_history: list, active_files: list, user_email: str) -> dict:
    """
    Performs a direct RAG operation using the full content of user-selected files.
    """
    print(f"--- Performing focused RAG on {len(active_files)} file(s). ---")
    full_context = ""
    retrieved_payloads = []

    # 1. Retrieve the full content of each focused file from Minio
    for file_name in active_files:
        try:
            object_name = f"{user_email}/{file_name}"
            response = minio_client.get_object("documents", object_name)
            file_content = response.read().decode('utf-8')
            
            full_context += f"--- Content from file: {file_name} ---\n"
            full_context += file_content
            full_context += "\n\n"
            
            # Create a payload for citation purposes
            retrieved_payloads.append({
                "metadata": { "file_name": file_name, "source": f"minio://documents/{object_name}" },
                "page_content": file_content[:200] + "..." # Add a snippet for citation
            })
        except Exception as e:
            print(f"!!!!!! ERROR retrieving file {file_name} from Minio: {e} !!!!!!")
            continue
        finally:
            response.close()
            response.release_conn()

    if not full_context:
        return {
            "answer": "I could not retrieve the content of the selected files. Please try again.",
            "results": []
        }

    # 2. Generate the final answer using the full context
    prompt = f"""
    You are an intelligent assistant. Your task is to answer the user's question based ONLY on the full content of the provided documents.
    Do not use any outside knowledge. Be concise and directly answer the question.
    If the answer is not present in the provided documents, explicitly state that.

    CHAT HISTORY:
    {chat_history}

    FULL DOCUMENT CONTENT:
    {full_context}

    USER QUESTION:
    "{question}"

    ANSWER:
    """
    
    final_answer = get_gemini_response(prompt) # Or get_ollama_response if you're using the local model

    return {
        "answer": final_answer,
        "results": retrieved_payloads
    }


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
        response_str = get_gemini_response(prompt)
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
    confident_results = [result for score, result in scored_results if score > CONFIDENCE_THRESHOLD]
    
    # Sort ONLY the confident results
    confident_results.sort(key=lambda x: x.score, reverse=True)

    # --- END OF NEW LOGIC ---

    # Return the top 5 of the CONFIDENT results
    return confident_results[:5]