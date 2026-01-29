# In backend/retrieval_v2.py

import json
import hashlib
import numpy as np
from typing import List, Dict, Optional, Any
from llm_services import get_ollama_response
from qdrant_client import QdrantClient, models
from sentence_transformers import SentenceTransformer, CrossEncoder
from minio import Minio
import io
from datetime import datetime
import logging

from config import settings

# Initialize models and clients
embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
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

logger = logging.getLogger(__name__)


def llm_powered_file_search(
    query: str, 
    user_email: str, 
    chat_history: List[Dict] = None,
    limit: int = 3
) -> Dict[str, Any]:
    """
    Advanced file search using LLM for query analysis, HyDE, and intelligent reranking.
    Returns 1-3 most relevant files based on user description.
    """
    try:
        # Step 1: Query Analysis with LLM
        analysis_prompt = f"""
        You are an expert search analyst. Analyze the user's file search request and extract key information.
        
        Chat History: {json.dumps(chat_history[-5:] if chat_history else [])}
        
        User Query: "{query}"
        
        Return a JSON object with:
        {{
            "search_intent": "brief description of what user is looking for",
            "key_terms": ["list", "of", "important", "search", "terms"],
            "sub_queries": ["break down complex query into multiple simple searches"],
            "file_types": ["likely file types (pdf, doc, etc) or empty if not specified"],
            "time_context": "recent/old/any",
            "domain": "subject area or domain if identifiable"
        }}
        
        Return ONLY the JSON object, no other text.
        """
        
        analysis_response = get_ollama_response(analysis_prompt)
        try:
            query_analysis = json.loads(analysis_response)
        except:
            query_analysis = {
                "search_intent": query,
                "key_terms": query.split(),
                "sub_queries": [query],
                "file_types": [],
                "time_context": "any",
                "domain": "general"
            }
        
        # Step 2: Generate multiple hypothetical documents for better coverage
        hypothetical_docs = []
        for sub_query in query_analysis.get('sub_queries', [query])[:3]:  # Limit to 3 sub-queries
            hyde_prompt = f"""
            Based on this search request: "{sub_query}"
            
            Write a detailed hypothetical document excerpt (3-4 sentences) that would perfectly match what the user is looking for.
            This should be content that would likely appear in the actual document they want.
            Include specific details, facts, and terminology that would be found in such a document.
            
            Focus on: {query_analysis.get('search_intent', query)}
            Domain: {query_analysis.get('domain', 'general')}
            Key terms to include: {', '.join(query_analysis.get('key_terms', []))}
            
            Write ONLY the hypothetical document content, no explanations:
            """
            
            hypothetical_doc = get_ollama_response(hyde_prompt)
            hypothetical_docs.append(hypothetical_doc)
        
        # Step 3: Generate embeddings for all hypothetical documents
        hyde_embeddings = [embedding_model.encode(doc).tolist() for doc in hypothetical_docs]
        
        # Step 4: Vector search with both original query and HyDE
        query_embedding = embedding_model.encode(query).tolist()
        
        # Average all hypothetical embeddings
        if hyde_embeddings:
            avg_hyde_embedding = np.mean(hyde_embeddings, axis=0).tolist()
        else:
            avg_hyde_embedding = query_embedding
        
        # Combine embeddings with weighted average (70% HyDE, 30% original)
        combined_embedding = [
            0.7 * h + 0.3 * q for h, q in zip(avg_hyde_embedding, query_embedding)
        ]
        
        # Step 5: Search in Qdrant with user filter
        search_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="metadata.user_email",
                    match=models.MatchValue(value=user_email)
                )
            ]
        )
        
        # Get more candidates for reranking from multiple searches
        all_search_results = []
        seen_ids = set()
        
        # Search with combined embedding
        search_results = qdrant_client.search(
            collection_name=TEXT_COLLECTION_NAME,
            query_vector=combined_embedding,
            query_filter=search_filter,
            limit=30,  # Get more candidates
            with_payload=True
        )
        
        for result in search_results:
            if result.id not in seen_ids:
                seen_ids.add(result.id)
                all_search_results.append(result)
        
        # Also search with original query for better recall
        query_results = qdrant_client.search(
            collection_name=TEXT_COLLECTION_NAME,
            query_vector=query_embedding,
            query_filter=search_filter,
            limit=15,
            with_payload=True
        )
        
        for result in query_results:
            if result.id not in seen_ids:
                seen_ids.add(result.id)
                all_search_results.append(result)
        
        search_results = all_search_results
        
        if not search_results:
            return {
                "status": "no_results",
                "files": [],
                "message": "No files found matching your description."
            }
        
        # Step 6: Group by file and aggregate scores
        file_scores = {}
        file_chunks = {}
        
        for result in search_results:
            file_name = result.payload['metadata']['file_name']
            # Get file_id which should always be present now
            file_id = result.payload['metadata'].get('file_id')
            # If file_id is missing (old data), generate it the same way
            if not file_id:
                user_email = result.payload['metadata']['user_email']
                file_id = hashlib.sha256(f"{user_email}:{file_name}".encode()).hexdigest()[:16]
            
            if file_name not in file_scores:
                file_scores[file_name] = {
                    'score': 0,
                    'file_id': file_id,
                    'chunks': []
                }
            
            file_scores[file_name]['score'] += result.score
            file_scores[file_name]['chunks'].append({
                'content': result.payload['page_content'],
                'score': result.score
            })
        
        # Step 7: Rerank files using CrossEncoder
        rerank_pairs = []
        file_names = []
        
        for file_name, data in file_scores.items():
            # Create a representative text for the file (top 5 chunks for better context)
            top_chunks = sorted(data['chunks'], key=lambda x: x['score'], reverse=True)[:5]
            file_text = f"File: {file_name}\n"
            # Include more content for better reranking
            file_text += "\n\n".join([chunk['content'][:800] for chunk in top_chunks])
            
            rerank_pairs.append([query, file_text])
            file_names.append(file_name)
        
        if rerank_pairs:
            rerank_scores = reranker.predict(rerank_pairs)
            
            # Combine vector scores with rerank scores
            final_scores = []
            for i, file_name in enumerate(file_names):
                # Normalize vector score
                normalized_vector_score = file_scores[file_name]['score'] / max(1, len(file_scores[file_name]['chunks']))
                combined_score = (
                    0.2 * normalized_vector_score + 
                    0.8 * float(rerank_scores[i])  # Give more weight to reranker
                )
                final_scores.append({
                    'file_name': file_name,
                    'file_id': file_scores[file_name]['file_id'],
                    'score': combined_score,
                    'chunks': file_scores[file_name]['chunks'][:3]  # Keep top 3 chunks
                })
            
            # Sort by final score and return top results
            final_scores.sort(key=lambda x: x['score'], reverse=True)
            top_files = final_scores[:limit]
            
            # Step 8: Generate file descriptions using ONE LLM call for ALL files
            if top_files:
                # Build a single prompt for all files
                batch_prompt = f"""
                User searched for: "{query}"
                
                Analyze why each of these files is relevant. For EACH file, write a 2-3 sentence description.
                Return ONLY a JSON object with descriptions for each file.
                
                Files to analyze:
                """
                
                file_contexts = {}
                for i, file_data in enumerate(top_files, 1):
                    file_contexts[file_data['file_name']] = {
                        'chunks': file_data['chunks'][:2],  # Use top 2 chunks
                        'score': file_data['score'],
                        'file_id': file_data['file_id']
                    }
                    batch_prompt += f"\n\nFile {i}: {file_data['file_name']}"
                    batch_prompt += f"\nRelevance Score: {round(file_data['score'], 2)}"
                    batch_prompt += f"\nContent Preview:\n"
                    batch_prompt += "\n".join([chunk['content'][:300] for chunk in file_data['chunks'][:2]])
                
                batch_prompt += """
                
                Return a JSON object like this:
                {
                    "file_name_1": "description of why this file is relevant",
                    "file_name_2": "description of why this file is relevant",
                    ...
                }
                
                Return ONLY the JSON, no other text.
                """
                
                # Single LLM call for all files
                descriptions_response = get_ollama_response(batch_prompt)
                
                # Parse the response
                try:
                    descriptions = json.loads(descriptions_response)
                except:
                    # Fallback if JSON parsing fails
                    descriptions = {}
                    for file_data in top_files:
                        descriptions[file_data['file_name']] = f"This file contains relevant information based on your search for '{query}'. Relevance score: {round(file_data['score'], 2)}"
                
                # Build enriched files list
                enriched_files = []
                for file_data in top_files:
                    enriched_files.append({
                        'file_name': file_data['file_name'],
                        'file_id': file_data['file_id'],
                        'relevance_score': round(file_data['score'], 3),
                        'description': descriptions.get(file_data['file_name'], 
                                                       f"Relevant to your search with score {round(file_data['score'], 2)}"),
                        'preview_chunks': file_data['chunks']
                    })
            else:
                enriched_files = []
            
            return {
                "status": "success",
                "files": enriched_files,
                "search_analysis": query_analysis
            }
        
        return {
            "status": "no_results",
            "files": [],
            "message": "No files found matching your description."
        }
        
    except Exception as e:
        logger.error(f"Error in LLM-powered file search: {str(e)}")
        return {
            "status": "error",
            "files": [],
            "message": f"Search error: {str(e)}"
        }


def answer_general_knowledge_base(
    question: str,
    chat_history: List[Dict],
    user_email: str,
    session_id: int = None,
    use_decomposition: bool = False  # Make decomposition optional to reduce LLM calls
) -> Dict[str, Any]:
    """
    Answer questions across the entire knowledge base with citation tracking.
    """
    try:
        # Step 1: Query decomposition for better retrieval (optional)
        search_queries = [question]  # Always use original query
        
        if use_decomposition:
            decomposition = decompose_query_with_llm(question, chat_history)
            # Step 2: Generate multiple search queries
            if decomposition.get('reformulated_query'):
                search_queries.append(decomposition['reformulated_query'])
        
        # Step 3: Perform vector search with each query
        all_results = []
        seen_chunks = set()
        
        for query in search_queries:
            query_embedding = embedding_model.encode(query).tolist()
            
            search_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="metadata.user_email",
                        match=models.MatchValue(value=user_email)
                    )
                ]
            )
            
            results = qdrant_client.search(
                collection_name=TEXT_COLLECTION_NAME,
                query_vector=query_embedding,
                query_filter=search_filter,
                limit=10,
                with_payload=True
            )
            
            for result in results:
                chunk_id = f"{result.payload['metadata']['file_name']}_{result.id}"
                if chunk_id not in seen_chunks:
                    seen_chunks.add(chunk_id)
                    all_results.append(result)
        
        if not all_results:
            return {
                "answer": "I couldn't find any relevant information in your knowledge base to answer this question.",
                "citations": []
            }
        
        # Step 4: Rerank all results
        rerank_pairs = [[question, r.payload['page_content']] for r in all_results]
        rerank_scores = reranker.predict(rerank_pairs)
        
        # Combine with original scores
        for i, result in enumerate(all_results):
            result.score = 0.4 * result.score + 0.6 * float(rerank_scores[i])
        
        # Sort and take top results
        all_results.sort(key=lambda x: x.score, reverse=True)
        top_results = all_results[:7]
        
        # Step 5: Build context for LLM
        context_parts = []
        citations = []
        
        for i, result in enumerate(top_results):
            file_name = result.payload['metadata']['file_name']
            content = result.payload['page_content']
            
            context_parts.append(f"[Source {i+1}: {file_name}]\n{content}\n")
            
            citations.append({
                'id': i + 1,
                'file_name': file_name,
                'file_id': result.payload['metadata'].get('file_id', result.payload['metadata'].get('google_file_id', '')),
                'chunk_content': content,  # Store full content temporarily
                'full_chunk': content,
                'score': max(0.0, float(result.score))  # Ensure no negative scores
            })
        
        context = "\n".join(context_parts)
        
        # Step 6: Generate answer with inline citations
        answer_prompt = f"""
        You are an intelligent assistant answering questions based on a knowledge base.
        
        STRICT INSTRUCTIONS:
        1. Answer ONLY based on the provided sources - no external knowledge
        2. Use inline citations [1], [2], etc. when referencing specific information
        3. Place citations immediately after the relevant statement
        4. If multiple sources support a point, cite all relevant ones [1,3]
        5. Be comprehensive but concise
        6. Format your answer with proper paragraphs and structure
        7. If sources don't contain enough information, clearly state this
        
        CHAT HISTORY:
        {json.dumps(chat_history[-5:] if chat_history else [])}
        
        SOURCES:
        {context}
        
        QUESTION: {question}
        
        ANSWER (with inline citations):
        """
        
        answer = get_ollama_response(answer_prompt)
        
        # Step 7: Extract which citations were actually used
        used_citations = []
        for citation in citations:
            if f"[{citation['id']}]" in answer:
                used_citations.append(citation)
        
        # If no explicit citations, include top 3 most relevant
        if not used_citations and citations:
            used_citations = citations[:3]
        
        # Step 8: Batch extract relevant excerpts for all used citations
        # This makes a SINGLE LLM call instead of multiple ones
        if used_citations:
            used_citations = extract_relevant_excerpts_batch(used_citations, question, answer)
        
        return {
            "answer": answer,
            "citations": used_citations,
            "status": "success"
        }
        
    except Exception as e:
        logger.error(f"Error in general knowledge base Q&A: {str(e)}")
        return {
            "answer": f"An error occurred while processing your question: {str(e)}",
            "citations": [],
            "status": "error"
        }


def answer_from_focused_files(
    question: str,
    chat_history: List[Dict],
    focus_files: List[Dict],
    user_email: str,
    focus_session_id: int = None
) -> Dict[str, Any]:
    """
    Answer questions using ONLY the specified focus files.
    """
    try:
        if not focus_files:
            return {
                "answer": "No files are currently in focus. Please add files to focus mode first.",
                "citations": [],
                "status": "no_files"
            }
        
        # Extract file names and IDs from focus files
        file_names = [f.get('file_name', f.get('name', '')) for f in focus_files]
        file_ids_map = {f.get('file_name', f.get('name', '')): f.get('file_id', f.get('id', '')) for f in focus_files}
        
        # Step 1: Build filter for focused files only
        focus_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="metadata.user_email",
                    match=models.MatchValue(value=user_email)
                ),
                models.FieldCondition(
                    key="metadata.file_name",
                    match=models.MatchAny(any=file_names)
                )
            ]
        )
        
        # Step 2: Retrieve ALL chunks from focused files
        all_chunks, _ = qdrant_client.scroll(
            collection_name=TEXT_COLLECTION_NAME,
            scroll_filter=focus_filter,
            limit=1000,
            with_payload=True,
            with_vectors=True
        )
        
        if not all_chunks:
            return {
                "answer": "The selected files appear to be empty or contain only images.",
                "citations": [],
                "status": "empty_files"
            }
        
        # Step 3: Perform semantic search within focused chunks
        query_embedding = embedding_model.encode(question)
        
        # Calculate similarities
        chunk_scores = []
        for chunk in all_chunks:
            if chunk.vector:
                similarity = np.dot(query_embedding, chunk.vector) / (
                    np.linalg.norm(query_embedding) * np.linalg.norm(chunk.vector)
                )
                chunk_scores.append((chunk, similarity))
        
        # Sort by similarity
        chunk_scores.sort(key=lambda x: x[1], reverse=True)
        
        # Take top relevant chunks
        top_chunks = chunk_scores[:10]
        
        # Step 4: Rerank top chunks
        if top_chunks:
            rerank_pairs = [[question, c[0].payload['page_content']] for c in top_chunks]
            rerank_scores = reranker.predict(rerank_pairs)
            
            for i, (chunk, _) in enumerate(top_chunks):
                top_chunks[i] = (chunk, float(rerank_scores[i]))
            
            top_chunks.sort(key=lambda x: x[1], reverse=True)
        
        # Step 5: Build focused context and extract relevant excerpts
        context_parts = []
        citations = []
        
        # Group by file for better context
        file_chunks = {}
        for chunk, score in top_chunks[:7]:
            file_name = chunk.payload['metadata']['file_name']
            if file_name not in file_chunks:
                file_chunks[file_name] = []
            file_chunks[file_name].append((chunk, score))
        
        citation_id = 1
        for file_name, chunks in file_chunks.items():
            context_parts.append(f"\n=== Content from {file_name} ===\n")
            
            for chunk, score in chunks:
                content = chunk.payload['page_content']
                context_parts.append(f"[{citation_id}] {content}\n")
                
                # We'll extract the relevant excerpt after getting the answer
                # For now, store the full chunk
                citations.append({
                    'id': citation_id,
                    'file_name': file_name,
                    'file_id': chunk.payload['metadata'].get('file_id', chunk.payload['metadata'].get('google_file_id', '')),
                    'chunk_content': content,  # Store full content temporarily
                    'full_chunk': content,
                    'score': score
                })
                citation_id += 1
        
        context = "\n".join(context_parts)
        
        # Step 6: Generate focused answer
        answer_prompt = f"""
        You are answering questions based ONLY on the provided focused documents.
        
        STRICT RULES:
        1. Answer ONLY from the provided content - no external knowledge
        2. Use inline citations [1], [2], etc. immediately after relevant statements
        3. Place citations like this: "The sky is blue [1]." or "Studies show [2,3]..."
        4. If the answer isn't in the focused files, clearly state this
        5. Be precise and cite every claim with the appropriate source number
        6. Format your answer with proper paragraphs
        
        FOCUSED FILES: {', '.join(file_names)}
        
        CHAT HISTORY:
        {json.dumps(chat_history[-3:] if chat_history else [])}
        
        DOCUMENT CONTENT:
        {context}
        
        QUESTION: {question}
        
        ANSWER (with inline citations):
        """
        
        answer = get_ollama_response(answer_prompt)
        
        # Step 7: Extract which citations were actually used
        used_citations = []
        for citation in citations:
            if f"[{citation['id']}]" in answer:
                used_citations.append(citation)
        
        # Ensure at least some citations if answer was generated
        if not used_citations and citations and "I" not in answer[:50]:
            used_citations = citations[:2]
        
        # Step 8: Batch extract relevant excerpts for all used citations
        # This makes a SINGLE LLM call instead of multiple ones
        if used_citations:
            used_citations = extract_relevant_excerpts_batch(used_citations, question, answer)
            
            # Ensure file_id is set from our mapping
            for citation in used_citations:
                if not citation.get('file_id') and citation.get('file_name') in file_ids_map:
                    citation['file_id'] = file_ids_map[citation['file_name']]
        
        return {
            "answer": answer,
            "citations": used_citations,
            "status": "success",
            "focus_files": file_names
        }
        
    except Exception as e:
        logger.error(f"Error in focused Q&A: {str(e)}")
        return {
            "answer": f"An error occurred while processing your focused question: {str(e)}",
            "citations": [],
            "status": "error"
        }


def get_file_preview_with_highlights(
    file_id: str,
    chunk_text: str,
    user_email: str,
    context_lines: int = 10,
    question: str = None
) -> Dict[str, Any]:
    """
    Get file preview with highlighted text passages.
    Returns surrounding context with highlight positions.
    """
    try:
        # Get all chunks for the file
        file_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="metadata.user_email",
                    match=models.MatchValue(value=user_email)
                ),
                models.FieldCondition(
                    key="metadata.file_id",
                    match=models.MatchValue(value=file_id)
                )
            ]
        )
        
        all_chunks, _ = qdrant_client.scroll(
            collection_name=TEXT_COLLECTION_NAME,
            scroll_filter=file_filter,
            limit=1000,
            with_payload=True
        )
        
        if not all_chunks:
            return {
                "status": "not_found",
                "message": "File not found"
            }
        
        # Sort chunks by position if available
        sorted_chunks = sorted(
            all_chunks,
            key=lambda x: x.payload['metadata'].get('chunk_index', 0)
        )
        
        # Build the complete file text
        full_file_text = ""
        chunk_boundaries = []  # Track where each chunk starts and ends
        
        for chunk in sorted_chunks:
            start_pos = len(full_file_text)
            full_file_text += chunk.payload['page_content'] + "\n\n"
            end_pos = len(full_file_text)
            chunk_boundaries.append((start_pos, end_pos))
        
        # Find where the chunk_text appears in the full file
        chunk_start = full_file_text.find(chunk_text)
        
        if chunk_start == -1:
            # Try partial match with first 100 characters
            partial_text = chunk_text[:min(100, len(chunk_text))]
            chunk_start = full_file_text.find(partial_text)
        
        if chunk_start == -1:
            # Default to showing from beginning
            chunk_start = 0
        
        # Determine what to highlight based on whether we have the question context
        if question and chunk_text:
            # Use smart extraction to find the relevant excerpt
            # Find a window of text around where chunk_text appears
            window_start = max(0, chunk_start - 500)
            window_end = min(len(full_file_text), chunk_start + len(chunk_text) + 500)
            window_text = full_file_text[window_start:window_end]
            
            # Extract the relevant excerpt that answers the question
            relevant_excerpt = extract_relevant_excerpt(window_text, question, "")
            
            # Find this excerpt in the full text
            excerpt_start = full_file_text.find(relevant_excerpt)
            if excerpt_start != -1:
                highlight_start = excerpt_start
                highlight_end = excerpt_start + len(relevant_excerpt)
            else:
                # Fallback to highlighting the chunk_text
                highlight_start = chunk_start
                highlight_end = chunk_start + len(chunk_text)
        else:
            # No question context - highlight the entire chunk_text
            highlight_start = chunk_start
            highlight_end = chunk_start + len(chunk_text)
        
        # Extract a reasonable preview window around the highlight
        preview_start = max(0, highlight_start - 1000)
        preview_end = min(len(full_file_text), highlight_end + 1000)
        preview_text = full_file_text[preview_start:preview_end]
        
        # Adjust highlight positions relative to preview
        adjusted_highlight_start = highlight_start - preview_start
        adjusted_highlight_end = highlight_end - preview_start
        
        # Clean up the preview text
        if preview_start > 0:
            # Find the start of the sentence
            first_period = preview_text.find('. ')
            if first_period != -1 and first_period < 100:
                preview_text = preview_text[first_period + 2:]
                adjusted_highlight_start -= (first_period + 2)
                adjusted_highlight_end -= (first_period + 2)
        
        if preview_end < len(full_file_text):
            # Find the end of the sentence
            last_period = preview_text.rfind('. ')
            if last_period != -1 and last_period > len(preview_text) - 100:
                preview_text = preview_text[:last_period + 1]
        
        # Ensure highlight positions are within bounds
        adjusted_highlight_start = max(0, adjusted_highlight_start)
        adjusted_highlight_end = min(len(preview_text), adjusted_highlight_end)
        
        return {
            "status": "success",
            "file_name": sorted_chunks[0].payload['metadata']['file_name'],
            "full_content": preview_text.strip(),
            "preview_text": preview_text.strip(),
            "highlight_start": adjusted_highlight_start,
            "highlight_end": adjusted_highlight_end,
            "total_chunks": len(sorted_chunks),
            "location": {
                "start_index": adjusted_highlight_start,
                "end_index": adjusted_highlight_end,
                "page_number": 1  # Simplified since we're showing a unified view
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting file preview: {str(e)}")
        return {
            "status": "error",
            "message": str(e)
        }


def extract_relevant_excerpts_batch(citations: List[Dict], question: str, answer: str) -> List[Dict]:
    """
    Extract relevant content for multiple citations in a single LLM call.
    Dynamically adjusts extraction based on question type.
    """
    try:
        if not citations:
            return citations
        
        # Determine question type
        question_lower = question.lower()
        is_complex_question = any(word in question_lower for word in 
                                ['how', 'why', 'explain', 'describe', 'what is the process',
                                 'what are the steps', 'compare', 'differentiate', 'analyze'])
        
        # Build prompt based on question complexity
        if is_complex_question:
            extraction_prompt = f"""
            Question: {question}
            
            For each source below, extract the COMPLETE RELEVANT SECTION that answers the question.
            Include full sentences and context for complex explanations.
            
            For complex questions like "how", "why", or "explain", include:
            - The complete explanation or process
            - Any relevant context or examples
            - Full sentences that provide understanding
            
            SOURCES TO EXTRACT FROM:
            """
            max_extract_length = 500
        else:
            extraction_prompt = f"""
            Question: {question}
            
            For each source below, extract ONLY the MINIMAL PHRASE that directly answers the question.
            For simple factual questions, extract just the essential information.
            
            Examples of good extractions:
            - Question: "What color is the sky?" → "sky is blue"
            - Question: "When was it founded?" → "founded in 1990"  
            - Question: "Who is the CEO?" → "CEO is John Smith"
            
            SOURCES TO EXTRACT FROM:
            """
            max_extract_length = 150
        
        for citation in citations:
            extraction_prompt += f"\n\n[Source {citation['id']}]: {citation['full_chunk'][:800]}"
        
        if is_complex_question:
            extraction_prompt += f"""
            
            IMPORTANT: Extract the complete relevant section (up to {max_extract_length} characters).
            Format your response EXACTLY like this:
            [Source 1]: complete relevant section from source 1
            [Source 2]: complete relevant section from source 2
            
            EXTRACTED SECTIONS:
            """
        else:
            extraction_prompt += """
            
            IMPORTANT: Extract ONLY the minimal phrase (5-50 words) that answers the question.
            Format your response EXACTLY like this:
            [Source 1]: minimal phrase from source 1
            [Source 2]: minimal phrase from source 2
            
            EXTRACTED PHRASES:
            """
        
        # Single LLM call for all extractions
        extracted_text = get_ollama_response(extraction_prompt)
        
        # Parse the extracted text for each citation
        for citation in citations:
            source_id = f"[Source {citation['id']}]:"
            if source_id in extracted_text:
                # Find the extracted text for this citation
                start_idx = extracted_text.find(source_id) + len(source_id)
                # Find the next source marker or end of text
                next_source = f"[Source {citation['id'] + 1}]:"
                end_idx = extracted_text.find(next_source, start_idx)
                if end_idx == -1:
                    excerpt = extracted_text[start_idx:].strip()
                else:
                    excerpt = extracted_text[start_idx:end_idx].strip()
                
                # Clean and validate the excerpt
                excerpt = excerpt.strip().strip('"\'')  # Remove quotes
                
                # Ensure we have meaningful content and it's not too long
                if excerpt and 10 <= len(excerpt) <= max_extract_length + 100:
                    # Check if the excerpt is actually from the original text
                    if excerpt.lower() in citation['full_chunk'].lower():
                        # Find exact match in original text to preserve case
                        idx = citation['full_chunk'].lower().find(excerpt.lower())
                        if idx != -1:
                            citation['chunk_content'] = citation['full_chunk'][idx:idx + len(excerpt)]
                        else:
                            citation['chunk_content'] = excerpt[:150]
                    else:
                        # Try to find a portion of the excerpt in the original
                        words = excerpt.split()
                        if len(words) >= 3:
                            # Try with first few words
                            partial = ' '.join(words[:5])
                            if partial.lower() in citation['full_chunk'].lower():
                                idx = citation['full_chunk'].lower().find(partial.lower())
                                if idx != -1:
                                    # Extract a window around this match based on question type
                                    end_idx = min(idx + max_extract_length, len(citation['full_chunk']))
                                    # Find word boundary
                                    while end_idx < len(citation['full_chunk']) and citation['full_chunk'][end_idx - 1] not in ' \n':
                                        end_idx += 1
                                    citation['chunk_content'] = citation['full_chunk'][idx:end_idx].strip()
                                else:
                                    citation['chunk_content'] = get_minimal_excerpt(citation['full_chunk'], question)
                            else:
                                citation['chunk_content'] = get_minimal_excerpt(citation['full_chunk'], question)
                        else:
                            citation['chunk_content'] = get_minimal_excerpt(citation['full_chunk'], question)
                else:
                    # Too short or too long, use fallback
                    citation['chunk_content'] = get_minimal_excerpt(citation['full_chunk'], question)
            else:
                # No extraction found, use fallback
                citation['chunk_content'] = get_minimal_excerpt(citation['full_chunk'], question)
            
            # Remove full_chunk from response
            citation.pop('full_chunk', None)
        
        return citations
        
    except Exception as e:
        logger.error(f"Error in batch extraction: {e}")
        # Fallback for all citations
        for citation in citations:
            full_text = citation.get('full_chunk', '')
            if full_text:
                citation['chunk_content'] = get_minimal_excerpt(full_text, question)
            else:
                citation['chunk_content'] = "Content not available"
            citation.pop('full_chunk', None)
        return citations


def get_minimal_excerpt(full_text: str, question: str, max_length: int = None) -> str:
    """
    Extract a minimal excerpt from the full text based on the question.
    Dynamically adjusts extraction based on question type.
    """
    if not full_text:
        return "No content available"
    
    # Determine question type if max_length not specified
    if max_length is None:
        question_lower = question.lower()
        is_complex_question = any(word in question_lower for word in 
                                ['how', 'why', 'explain', 'describe', 'what is the process',
                                 'what are the steps', 'compare', 'differentiate', 'analyze'])
        max_length = 500 if is_complex_question else 150
    
    # If text is already short enough, return it all
    if len(full_text) <= max_length:
        return full_text
    
    # Extract important keywords from question
    stop_words = {'what', 'how', 'when', 'where', 'why', 'who', 'which', 'is', 'are', 'was', 'were',
                  'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with',
                  'from', 'does', 'do', 'did', 'will', 'would', 'could', 'should', 'may', 'might'}
    
    question_keywords = [word.lower() for word in question.split() 
                        if word.lower() not in stop_words and len(word) > 2]
    
    if not question_keywords:
        # If no keywords, use first few words from question
        question_keywords = question.lower().split()[:3]
    
    # Find the smallest window containing the most keywords
    words_in_text = full_text.split()
    
    # Adjust window sizes based on max_length
    if max_length >= 500:  # Complex question
        min_window = 10
        max_window = min(50, len(words_in_text))
        default_end = min(50, len(words_in_text))
    else:  # Simple question
        min_window = 5
        max_window = min(20, len(words_in_text))
        default_end = min(20, len(words_in_text))
    
    best_start = 0
    best_end = default_end
    best_score = 0
    
    # Slide through with windows
    for window_size in range(min_window, max_window + 1):
        for i in range(len(words_in_text) - window_size + 1):
            window_words = words_in_text[i:i + window_size]
            window_text = ' '.join(window_words).lower()
            
            # Count keyword matches
            matches = sum(1 for kw in question_keywords if kw in window_text)
            
            # Score based on matches and brevity
            score = matches * 100 - window_size  # Prefer more matches, shorter windows
            
            if score > best_score:
                best_score = score
                best_start = i
                best_end = i + window_size
                
                # If we found most keywords, that's good enough
                if matches >= len(question_keywords) * 0.7:
                    break
    
    # Extract the best window
    result = ' '.join(words_in_text[best_start:best_end])
    
    # Trim to max length if needed
    if len(result) > max_length:
        result = result[:max_length].rsplit(' ', 1)[0] + '...'
    
    return result


def get_smart_excerpt(full_text: str, question: str, max_length: int = None) -> str:
    """
    Extract a smart excerpt from the full text based on the question.
    Dynamically adjusts extraction based on question type.
    """
    if not full_text:
        return "No content available"
    
    # Determine question type if max_length not specified
    if max_length is None:
        question_lower = question.lower()
        is_complex_question = any(word in question_lower for word in 
                                ['how', 'why', 'explain', 'describe', 'what is the process',
                                 'what are the steps', 'compare', 'differentiate', 'analyze'])
        max_length = 500 if is_complex_question else 150
    
    # If text is short enough, return it all
    if len(full_text) <= max_length:
        return full_text
    
    # Use the same logic as get_minimal_excerpt for consistency
    return get_minimal_excerpt(full_text, question, max_length)


def extract_relevant_excerpt(full_text: str, question: str, answer: str) -> str:
    """
    Extract the relevant content from the full text that answers the question.
    Dynamically adjusts excerpt length based on question type and complexity.
    """
    try:
        # Clean and normalize the text
        full_text_normalized = full_text.strip()
        if not full_text_normalized:
            return ""
        
        # Determine question type and appropriate excerpt length
        question_lower = question.lower()
        is_complex_question = any(word in question_lower for word in 
                                ['how', 'why', 'explain', 'describe', 'what is the process',
                                 'what are the steps', 'compare', 'differentiate', 'analyze'])
        
        # Set dynamic max length based on question type
        if is_complex_question:
            max_length = 500  # Allow longer excerpts for complex questions
        else:
            max_length = 150  # Keep short excerpts for simple factual questions
        
        # Short text - return as is
        if len(full_text_normalized) <= max_length:
            return full_text_normalized
        
        # Use LLM to identify the most relevant content
        if is_complex_question:
            extract_prompt = f"""
            Question: {question}
            
            From the text below, extract the COMPLETE EXPLANATION that answers the question.
            Include full sentences that provide context and explanation.
            For complex questions, include the entire relevant paragraph or process description.
            
            Text:
            {full_text[:2000]}
            
            Return the complete relevant section (up to {max_length} characters) that thoroughly answers the question:
            """
        else:
            extract_prompt = f"""
            Question: {question}
            
            From the text below, extract ONLY the MINIMAL PHRASE that directly answers the question.
            For simple factual questions, extract just the essential information.
            
            Examples:
            - Question: "What color is the sky?" → Extract: "sky is blue"
            - Question: "When was it founded?" → Extract: "founded in 1990"
            - Question: "Who is the CEO?" → Extract: "CEO is John Smith"
            
            Text:
            {full_text[:1500]}
            
            Return ONLY the minimal phrase (5-50 words max) that answers the question:
            """
        
        extracted = get_ollama_response(extract_prompt)
        
        # Clean and validate the extracted phrase
        if extracted:
            extracted = extracted.strip()
            # Remove any quotation marks that LLM might have added
            extracted = extracted.strip('"\'')
            
            # Check if extracted phrase is reasonable length (adjusted for question type)
            min_length = 10
            adjusted_max_length = max_length + 100  # Allow some flexibility
            
            if min_length <= len(extracted) <= adjusted_max_length:
                # Try to find the exact phrase in the text
                if extracted.lower() in full_text.lower():
                    # Find the exact position (case-insensitive search)
                    idx = full_text.lower().find(extracted.lower())
                    if idx != -1:
                        # Return the original case version
                        return full_text[idx:idx + len(extracted)]
                
                # If exact match not found, try finding key parts
                # Split into meaningful chunks (3-5 words)
                words = extracted.split()
                if len(words) >= 3:
                    # Try to find the core phrase (middle portion often most relevant)
                    for window_size in [5, 4, 3]:
                        if len(words) >= window_size:
                            for i in range(len(words) - window_size + 1):
                                phrase = ' '.join(words[i:i + window_size])
                                if phrase.lower() in full_text.lower():
                                    idx = full_text.lower().find(phrase.lower())
                                    # Extend slightly to include meaningful context
                                    start_idx = idx
                                    end_idx = idx + len(phrase)
                                    
                                    # Add context based on question complexity
                                    if is_complex_question:
                                        # For complex questions, extend to sentence boundaries
                                        words_before = 50
                                        words_after = 100
                                    else:
                                        # For simple questions, minimal extension
                                        words_before = 10
                                        words_after = 10
                                    
                                    # Smart boundary detection
                                    if is_complex_question:
                                        # Extend to complete sentences for complex questions
                                        temp_start = max(0, start_idx - words_before)
                                        # Find sentence start (look for period, question mark, or exclamation)
                                        while temp_start > 0 and full_text[temp_start - 1] not in '.!?\n':
                                            temp_start -= 1
                                            if start_idx - temp_start > 200:  # Limit backward search
                                                break
                                        # Skip the punctuation and space
                                        while temp_start < start_idx and full_text[temp_start] in ' \n.!?':
                                            temp_start += 1
                                        start_idx = temp_start
                                        
                                        # Extend to sentence end
                                        temp_end = min(len(full_text), end_idx + words_after)
                                        # Find sentence end
                                        while temp_end < len(full_text) and full_text[temp_end - 1] not in '.!?':
                                            temp_end += 1
                                            if temp_end - end_idx > 300:  # Limit forward search
                                                break
                                        # Include the punctuation
                                        if temp_end < len(full_text) and full_text[temp_end - 1] in '.!?':
                                            end_idx = temp_end
                                        else:
                                            end_idx = temp_end
                                    else:
                                        # For simple questions, just extend to word boundaries
                                        temp_start = max(0, start_idx - words_before)
                                        while temp_start < start_idx and full_text[temp_start] not in ' \n':
                                            temp_start += 1
                                        if temp_start < start_idx:
                                            start_idx = temp_start
                                        
                                        temp_end = min(len(full_text), end_idx + words_after)
                                        while temp_end > end_idx and temp_end < len(full_text) and full_text[temp_end - 1] not in ' \n':
                                            temp_end -= 1
                                        if temp_end > end_idx:
                                            end_idx = temp_end
                                    
                                    return full_text[start_idx:end_idx].strip()
        
        # Fallback: Use precise keyword matching to find minimal phrase
        # Extract only important words from question
        stop_words = {'what', 'how', 'when', 'where', 'why', 'who', 'which', 'is', 'are', 'was', 'were',
                      'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with',
                      'from', 'does', 'do', 'did', 'will', 'would', 'could', 'should', 'may', 'might'}
        
        question_keywords = [word.lower() for word in question.split() 
                            if word.lower() not in stop_words and len(word) > 2]
        
        if not question_keywords:
            # If no keywords, use first N words from question
            question_keywords = question.lower().split()[:3]
        
        # Find the best text segments containing keywords
        best_excerpts = []  # Store multiple relevant excerpts for potential merging
        max_excerpt_length = max_length  # Use dynamic max length
        
        # Adjust window size based on question type
        if is_complex_question:
            min_window = 10
            max_window = min(50, len(words_in_text))
        else:
            min_window = 3
            max_window = min(20, len(words_in_text))
        
        # Slide through text with windows
        words_in_text = full_text.split()
        for window_size in range(min_window, max_window + 1):
            for i in range(len(words_in_text) - window_size + 1):
                window_text = ' '.join(words_in_text[i:i + window_size])
                window_lower = window_text.lower()
                
                # Count keyword matches
                matches = sum(1 for kw in question_keywords if kw in window_lower)
                
                if matches > 0:
                    # Calculate relevance score
                    score = matches * 100 / window_size  # Normalize by window size
                    
                    # Store excerpt with its position and score
                    best_excerpts.append({
                        'text': window_text,
                        'start': i,
                        'end': i + window_size,
                        'score': score,
                        'matches': matches
                    })
        
        # Sort excerpts by score
        best_excerpts.sort(key=lambda x: x['score'], reverse=True)
        
        if best_excerpts:
            # Merge nearby relevant excerpts
            merged_excerpt = merge_nearby_excerpts(best_excerpts, words_in_text, max_excerpt_length, is_complex_question)
            if merged_excerpt:
                return merged_excerpt
        
        # No good excerpts found with merging, try single best
        if best_excerpts:
            return best_excerpts[0]['text'][:max_excerpt_length]
        
        # Final fallback: Return first occurrence of any keyword with context
        for keyword in question_keywords:
            idx = full_text.lower().find(keyword.lower())
            if idx != -1:
                # Adjust context based on question type
                if is_complex_question:
                    before_context = 100
                    after_context = 200
                else:
                    before_context = 20
                    after_context = 50
                
                start = max(0, idx - before_context)
                end = min(len(full_text), idx + len(keyword) + after_context)
                
                # Adjust to word boundaries
                while start > 0 and full_text[start - 1] not in ' \n':
                    start -= 1
                while end < len(full_text) and full_text[end - 1] not in ' \n':
                    end += 1
                    
                return full_text[start:end].strip()
        
        # Absolute fallback: return first N characters based on question type
        return full_text[:max_excerpt_length].strip() + ('...' if len(full_text) > max_excerpt_length else '')
        
    except Exception as e:
        logger.error(f"Error extracting relevant excerpt: {str(e)}")
        # On error, return truncated text
        return full_text[:150] + '...' if len(full_text) > 150 else full_text


def merge_nearby_excerpts(excerpts: List[Dict], words_in_text: List[str], max_length: int, is_complex: bool) -> str:
    """
    Merge nearby relevant excerpts if they're within a certain distance of each other.
    This helps capture complete context for complex answers.
    """
    if not excerpts:
        return ""
    
    # Take top excerpts based on score
    top_excerpts = excerpts[:5]  # Consider top 5 excerpts for merging
    
    # Sort by position in text
    top_excerpts.sort(key=lambda x: x['start'])
    
    # Determine merge distance based on question complexity
    if is_complex:
        merge_distance = 15  # Merge if excerpts are within 15 words (about 100 chars)
    else:
        merge_distance = 7   # Merge if excerpts are within 7 words (about 50 chars)
    
    # Merge nearby excerpts
    merged_groups = []
    current_group = [top_excerpts[0]]
    
    for i in range(1, len(top_excerpts)):
        prev_excerpt = current_group[-1]
        curr_excerpt = top_excerpts[i]
        
        # Check if current excerpt is close enough to merge
        distance = curr_excerpt['start'] - prev_excerpt['end']
        
        if distance <= merge_distance:
            # Merge with current group
            current_group.append(curr_excerpt)
        else:
            # Start new group
            merged_groups.append(current_group)
            current_group = [curr_excerpt]
    
    # Add the last group
    if current_group:
        merged_groups.append(current_group)
    
    # Select the best merged group (highest combined score)
    best_group = None
    best_score = 0
    
    for group in merged_groups:
        # Calculate combined score with confidence boost for multiple excerpts
        combined_score = sum(e['score'] for e in group)
        # Boost score if multiple high-scoring excerpts are nearby (confidence indicator)
        if len(group) > 1:
            combined_score *= (1 + 0.2 * len(group))  # 20% boost per additional excerpt
        
        # Also consider total keyword matches
        total_matches = sum(e['matches'] for e in group)
        combined_score += total_matches * 10
        
        if combined_score > best_score:
            best_score = combined_score
            best_group = group
    
    if not best_group:
        return excerpts[0]['text'][:max_length] if excerpts else ""
    
    # Construct the merged text from the best group
    start_idx = best_group[0]['start']
    end_idx = best_group[-1]['end']
    
    # Extend to complete sentences if complex question
    if is_complex:
        # Look backward for sentence start
        while start_idx > 0 and start_idx < len(words_in_text):
            word = words_in_text[start_idx - 1] if start_idx > 0 else ""
            if any(punct in word for punct in ['.', '!', '?']):
                break
            start_idx -= 1
            if best_group[0]['start'] - start_idx > 20:  # Limit backward extension
                break
        
        # Look forward for sentence end
        while end_idx < len(words_in_text):
            word = words_in_text[end_idx - 1] if end_idx > 0 else ""
            if any(punct in word for punct in ['.', '!', '?']):
                break
            end_idx += 1
            if end_idx - best_group[-1]['end'] > 20:  # Limit forward extension
                break
    
    # Build the final merged text
    merged_text = ' '.join(words_in_text[start_idx:end_idx])
    
    # Trim to max length if needed, preserving sentence boundaries when possible
    if len(merged_text) > max_length:
        if is_complex:
            # Try to cut at sentence boundary
            sentences = merged_text.split('. ')
            trimmed = ""
            for sentence in sentences:
                if len(trimmed) + len(sentence) + 2 <= max_length:
                    trimmed += sentence + ". "
                else:
                    break
            merged_text = trimmed.strip() if trimmed else merged_text[:max_length]
        else:
            merged_text = merged_text[:max_length]
    
    return merged_text


def decompose_query_with_llm(question: str, chat_history: List[Dict] = None) -> Dict:
    """
    Decompose and analyze query using LLM for better retrieval.
    """
    history_str = ""
    if chat_history:
        history_str = "\n".join([
            f"{msg.get('sender', 'user')}: {msg.get('content', msg.get('text', ''))}"
            for msg in chat_history[-3:]
        ])
    
    prompt = f"""
    Analyze this question for information retrieval. Return a JSON object.
    
    Chat History:
    {history_str}
    
    Current Question: {question}
    
    Return JSON with:
    {{
        "main_intent": "what the user wants to know",
        "key_entities": ["important", "named", "entities"],
        "temporal_context": "any time references",
        "reformulated_query": "expanded version of the question for better search"
    }}
    
    Return ONLY valid JSON:
    """
    
    try:
        response = get_ollama_response(prompt)
        return json.loads(response)
    except:
        return {
            "main_intent": question,
            "key_entities": [],
            "temporal_context": "none",
            "reformulated_query": question
        }