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