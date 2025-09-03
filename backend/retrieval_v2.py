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

# Initialize models and clients
embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
reranker = CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')
qdrant_client = QdrantClient(url="http://localhost:6333")
TEXT_COLLECTION_NAME = "sources_text"
MEDIA_COLLECTION_NAME = "sources_media"
minio_client = Minio("localhost:9000", access_key="minioadmin", secret_key="minioadmin", secure=False)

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
    session_id: int = None
) -> Dict[str, Any]:
    """
    Answer questions across the entire knowledge base with citation tracking.
    """
    try:
        # Step 1: Query decomposition for better retrieval
        decomposition = decompose_query_with_llm(question, chat_history)
        
        # Step 2: Generate multiple search queries
        search_queries = [question]  # Original query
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
            
            # Extract the most relevant sentences from the chunk
            # Split into sentences and take the most relevant ones
            sentences = content.replace('\n', ' ').split('. ')
            relevant_excerpt = content
            
            # If the chunk is too long, try to extract the most relevant part
            if len(content) > 500:
                # Take the first 2-3 sentences that likely contain the answer
                if len(sentences) > 2:
                    relevant_excerpt = '. '.join(sentences[:3]) + '.'
                else:
                    relevant_excerpt = content[:500] + '...'
            
            citations.append({
                'id': i + 1,
                'file_name': file_name,
                'file_id': result.payload['metadata'].get('file_id', result.payload['metadata'].get('google_file_id', '')),
                'chunk_content': relevant_excerpt,  # Store only the relevant excerpt
                'full_chunk': content,  # Store full chunk separately if needed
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
        
        # Step 5: Build focused context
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
                
                # Extract the most relevant excerpt from the chunk
                relevant_excerpt = content
                if len(content) > 500:
                    sentences = content.replace('\n', ' ').split('. ')
                    if len(sentences) > 2:
                        relevant_excerpt = '. '.join(sentences[:3]) + '.'
                    else:
                        relevant_excerpt = content[:500] + '...'
                
                citations.append({
                    'id': citation_id,
                    'file_name': file_name,
                    'file_id': chunk.payload['metadata'].get('file_id', chunk.payload['metadata'].get('google_file_id', '')),
                    'chunk_content': relevant_excerpt,  # Store only the relevant excerpt
                    'full_chunk': content,  # Store full chunk if needed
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
        
        # Step 7: Filter to used citations and ensure they have file_id
        used_citations = []
        for citation in citations:
            if f"[{citation['id']}]" in answer:
                # Ensure file_id is set from our mapping
                if not citation.get('file_id') and citation.get('file_name') in file_ids_map:
                    citation['file_id'] = file_ids_map[citation['file_name']]
                used_citations.append(citation)
        
        # Ensure at least some citations if answer was generated
        if not used_citations and citations and "I" not in answer[:50]:
            for citation in citations[:2]:
                if not citation.get('file_id') and citation.get('file_name') in file_ids_map:
                    citation['file_id'] = file_ids_map[citation['file_name']]
            used_citations = citations[:2]
        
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
    context_lines: int = 10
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
        
        # Find the target chunk
        target_index = -1
        for i, chunk in enumerate(sorted_chunks):
            if chunk_text in chunk.payload['page_content']:
                target_index = i
                break
        
        if target_index == -1:
            # Fallback: return first chunk with partial match
            for i, chunk in enumerate(sorted_chunks):
                if chunk_text[:100] in chunk.payload['page_content']:
                    target_index = i
                    break
        
        if target_index == -1:
            target_index = 0  # Default to first chunk
        
        # Get surrounding context
        start_idx = max(0, target_index - context_lines // 2)
        end_idx = min(len(sorted_chunks), target_index + context_lines // 2 + 1)
        
        # Build full text with markers
        full_text = ""
        highlight_start = 0
        highlight_end = 0
        current_pos = 0
        
        for i in range(start_idx, end_idx):
            chunk_content = sorted_chunks[i].payload['page_content']
            
            if i == target_index:
                # Find exact position of chunk_text within chunk_content
                exact_pos = chunk_content.find(chunk_text)
                if exact_pos != -1:
                    # Only highlight the specific chunk_text
                    highlight_start = current_pos + exact_pos
                    highlight_end = highlight_start + len(chunk_text)
                else:
                    # Try to find a partial match (first 50 characters of chunk_text)
                    partial_text = chunk_text[:min(50, len(chunk_text))]
                    partial_pos = chunk_content.find(partial_text)
                    if partial_pos != -1:
                        highlight_start = current_pos + partial_pos
                        # Find the end of the relevant sentence or paragraph
                        remaining_text = chunk_content[partial_pos:]
                        # Look for sentence ending or paragraph break
                        sentence_end = -1
                        for delimiter in ['. ', '.\n', '?\n', '?\n', '!\n', '! ', '\n\n']:
                            pos = remaining_text.find(delimiter)
                            if pos != -1 and (sentence_end == -1 or pos < sentence_end):
                                sentence_end = pos + len(delimiter) - 1
                        
                        if sentence_end != -1:
                            highlight_end = current_pos + partial_pos + sentence_end
                        else:
                            # Highlight up to 200 characters if no sentence end found
                            highlight_end = current_pos + partial_pos + min(200, len(remaining_text))
                    else:
                        # No match found - don't highlight anything
                        highlight_start = -1
                        highlight_end = -1
            
            full_text += chunk_content + "\n\n"
            current_pos = len(full_text)
        
        return {
            "status": "success",
            "file_name": sorted_chunks[0].payload['metadata']['file_name'],
            "full_content": full_text.strip(),
            "preview_text": full_text.strip(),
            "highlight_start": highlight_start,
            "highlight_end": highlight_end,
            "total_chunks": len(sorted_chunks),
            "location": {
                "start_index": highlight_start,
                "end_index": highlight_end,
                "page_number": target_index + 1
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting file preview: {str(e)}")
        return {
            "status": "error",
            "message": str(e)
        }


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