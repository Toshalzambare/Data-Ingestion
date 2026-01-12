# In backend/llm_services.py

import os
import requests
import json
from dotenv import load_dotenv
from sqlalchemy.orm import Session
from models import SystemSettings
from database import get_db
# import google.generativeai as genai
# from google.generativeai.types import HarmCategory, HarmBlockThreshold


# Load environment variables from .env file
load_dotenv()

# --- Google Gemini API Configuration ---
# GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
# if GOOGLE_API_KEY:
#     genai.configure(api_key=GOOGLE_API_KEY)
#     gemini_model = genai.GenerativeModel(
#         'gemini-1.5-flash',
#         # This tells the API to be less strict with its safety filtering.
#         # For a personal, non-public app, this is safe and necessary for performance.
#         safety_settings={
#             HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
#             HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
#             HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
#             HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
#         }
#     ) # Use the fast and capable Flash model
# else:
#     print("WARNING: GOOGLE_API_KEY not found in .env file. Gemini functions will not work.")
#     gemini_model = None

# --- Ollama Local Model Configuration ---
OLLAMA_API_URL = os.getenv("OLLAMA_API_URL")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL")

# def get_gemini_response(prompt: str) -> str:
#     """
#     Gets a response from the configured Google Gemini model.
#     Used for high-quality reasoning tasks like RAG answers and query decomposition.
#     """
#     if not gemini_model:
#         return "Error: Google API Key not configured."
#     try:
#         response = gemini_model.generate_content(prompt)
#         return response.text
#     except Exception as e:
#         print(f"An error occurred with the Gemini API: {e}")
#         return f"Error: Could not get a response from Gemini. Details: {e}"

#     return get_ollama_response(prompt, is_json=True)

def get_model_from_db():
    """Get the current model setting from database."""
    try:
        db = next(get_db())
        setting = db.query(SystemSettings).filter(SystemSettings.key == "ollama_model").first()
        if setting:
            return setting.value
        return "llama3:8b"  # Default fallback
    except Exception as e:
        print(f"Error reading model from database: {e}")
        return "llama3:8b"  # Default fallback
    finally:
        if 'db' in locals():
            db.close()

def get_ollama_response(prompt: str, is_json: bool = False) -> str:
    """
    Gets a response from the local Ollama model.
    This is now the single point of contact for all LLM tasks.
    """
    # Get model from database (production approach)
    current_model = get_model_from_db()
    
    # COMMENTED OUT: Old approach using environment variable
    # current_model = os.getenv("OLLAMA_MODEL", OLLAMA_MODEL)  # Fallback to initial value if not set
    
    print(f"--- Sending prompt to local model: {current_model} ---")
    try:
        payload = {
            "model": current_model,
            "prompt": prompt,
            "stream": False
        }
        if is_json:
            payload["format"] = "json"

        response = requests.post(OLLAMA_API_URL, json=payload)
        response.raise_for_status()

        response_json = json.loads(response.text)
        return response_json.get("response", "").strip()

    except requests.exceptions.ConnectionError as e:
        print(f"!!!!!! ERROR: Could not connect to Ollama. Is the Ollama server running? Details: {e} !!!!!!")
        return "Error: Could not connect to local Ollama server."
    except Exception as e:
        print(f"!!!!!! ERROR occurred with Ollama: {e} !!!!!!")
        return f"Error: Could not get a response from Ollama."
    
# def get_ollama_response(prompt: str, is_json: bool = False) -> str:
#     """
#     Unified LLM Interface.
#     Checks for 'AI_API' in .env. If found, uses it as a cloud API key.
#     Otherwise, falls back to the local Ollama instance.
#     """
#     # 1. Check for the single Cloud API key
#     ai_api_key = os.getenv("AI_API")
    
#     if ai_api_key:
#         print("--- Routing to Cloud AI Service (AI_API detected) ---")
#         try:
#             # We use the OpenAI standard as it's the industry baseline for generic 'AI_API' usage
#             client = OpenAI(api_key=ai_api_key)
            
#             # Standard high-performance model (e.g., GPT-4o)
#             # You can also move this model name to .env as AI_MODEL
#             model_name = os.getenv("AI_MODEL", "gpt-4o")
            
#             response_format = {"type": "json_object"} if is_json else None
            
#             completion = client.chat.completions.create(
#                 model=model_name,
#                 messages=[{"role": "user", "content": prompt}],
#                 response_format=response_format,
#                 temperature=0.1 # Low temperature for consistent metadata extraction
#             )
            
#             # Return identical format to Ollama: a stripped string
#             return completion.choices[0].message.content.strip()
            
#         except Exception as e:
#             print(f"!!!!!! Cloud AI Error: {e}. Attempting local fallback... !!!!!!")

#     # 2. Fallback to Local Ollama Logic
#     # (Matches your existing structure perfectly)
#     from database import get_db
#     from models import SystemSettings
    
#     # Logic to get model name from DB
#     current_model = "llama3:8b" # Default fallback
#     try:
#         db = next(get_db())
#         setting = db.query(SystemSettings).filter(SystemSettings.key == "ollama_model").first()
#         if setting:
#             current_model = setting.value
#     except Exception as e:
#         print(f"Error reading model from database: {e}")
#     finally:
#         if 'db' in locals(): db.close()

#     OLLAMA_API_URL = os.getenv("OLLAMA_API_URL", "http://localhost:11434/api/generate")
#     print(f"--- Sending prompt to local Ollama model: {current_model} ---")
    
#     try:
#         payload = {
#             "model": current_model,
#             "prompt": prompt,
#             "stream": False
#         }
#         if is_json:
#             payload["format"] = "json"

#         response = requests.post(OLLAMA_API_URL, json=payload, timeout=60)
#         response.raise_for_status()

#         response_json = json.loads(response.text)
#         # Return identical format: a stripped string
#         return response_json.get("response", "").strip()

#     except Exception as e:
#         print(f"!!!!!! CRITICAL AI ERROR: {e} !!!!!!")
#         return "Error: Could not obtain AI response from Cloud or Local sources."