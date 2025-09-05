# Model Management Module
import os
import subprocess
import json
import logging
from typing import Dict, List, Any
from fastapi import HTTPException
from sqlalchemy.orm import Session
from models import SystemSettings
from database import get_db
from datetime import datetime

logger = logging.getLogger(__name__)

def get_model_from_db():
    """Get the current model setting from database."""
    try:
        db = next(get_db())
        setting = db.query(SystemSettings).filter(SystemSettings.key == "ollama_model").first()
        if setting:
            return setting.value
        return "llama3:8b"  # Default fallback
    except Exception as e:
        logger.error(f"Error reading model from database: {e}")
        return "llama3:8b"  # Default fallback
    finally:
        if 'db' in locals():
            db.close()

def update_model_in_db(model_name: str) -> bool:
    """Update the model setting in database."""
    try:
        db = next(get_db())
        setting = db.query(SystemSettings).filter(SystemSettings.key == "ollama_model").first()
        if setting:
            setting.value = model_name
            setting.updated_at = datetime.utcnow()
        else:
            # Create new setting if it doesn't exist
            setting = SystemSettings(
                key="ollama_model",
                value=model_name,
                description="The Ollama model to use for LLM operations"
            )
            db.add(setting)
        db.commit()
        return True
    except Exception as e:
        logger.error(f"Error updating model in database: {e}")
        if 'db' in locals():
            db.rollback()
        return False
    finally:
        if 'db' in locals():
            db.close()

def get_available_models() -> Dict[str, Any]:
    """Get list of available Ollama models and current model."""
    try:
        # Get list of available models from Ollama
        result = subprocess.run(
            ["ollama", "list"], 
            capture_output=True, 
            text=True
        )
        
        if result.returncode != 0:
            raise HTTPException(status_code=500, detail="Failed to get models from Ollama")
        
        # Parse the output
        lines = result.stdout.strip().split('\n')
        models = []
        
        # Skip header line if present
        for line in lines[1:] if len(lines) > 1 and 'NAME' in lines[0] else lines:
            if line.strip():
                # Parse model info (format: name ID size modified)
                parts = line.split()
                if len(parts) >= 2:
                    name = parts[0]
                    model_id = parts[1] if len(parts) > 1 else ""
                    
                    # Parse size (might be in format "4.7 GB")
                    size = ""
                    if len(parts) > 2:
                        size = parts[2]
                        if len(parts) > 3 and parts[3] in ["GB", "MB", "KB"]:
                            size = f"{parts[2]} {parts[3]}"
                    
                    # Parse modified date
                    modified = ""
                    if "ago" in " ".join(parts):
                        # Find where "ago" appears and get that phrase
                        for i, part in enumerate(parts):
                            if "ago" in part or (i > 0 and parts[i-1].isdigit()):
                                # Reconstruct the time phrase (e.g., "3 weeks ago")
                                if i >= 2:
                                    modified = " ".join(parts[i-2:i+1]) if "ago" in part else " ".join(parts[i-1:i+2])
                                    break
                    
                    # Add model descriptions
                    description = ""
                    if "llama3" in name.lower() or "llama" in name.lower():
                        if "8b" in name:
                            description = "Meta's Llama 3 8B - Balanced model with strong reasoning capabilities"
                        else:
                            description = "Meta's Llama 3 - Advanced language model with strong reasoning capabilities"
                    elif "mistral" in name.lower():
                        description = "Mistral AI's efficient model - Fast and accurate for general tasks"
                    elif "codellama" in name.lower():
                        description = "Meta's Code Llama - Specialized for code generation and analysis"
                    elif "phi" in name.lower():
                        description = "Microsoft's Phi model - Compact and efficient for various tasks"
                    
                    models.append({
                        "name": name,
                        "id": model_id,
                        "size": size,
                        "modified": modified,
                        "description": description
                    })
        
        # Get current model from database (production approach)
        current_model = get_model_from_db()
        
        # COMMENTED OUT: Old .env approach
        # env_path = os.path.join(os.path.dirname(__file__), '.env')
        # current_model = "llama3:8b"  # Default
        # 
        # if os.path.exists(env_path):
        #     with open(env_path, 'r') as f:
        #         for line in f:
        #             if line.startswith('OLLAMA_MODEL'):
        #                 # Extract model name from OLLAMA_MODEL = "model_name"
        #                 parts = line.split('=', 1)
        #                 if len(parts) > 1:
        #                     model_value = parts[1].strip()
        #                     # Remove quotes if present
        #                     if model_value.startswith('"') and model_value.endswith('"'):
        #                         current_model = model_value[1:-1]
        #                     else:
        #                         current_model = model_value
        #                 break
        
        return {
            "models": models,
            "current_model": current_model
        }
        
    except subprocess.SubprocessError as e:
        raise HTTPException(status_code=500, detail=f"Failed to get models: {str(e)}")
    except Exception as e:
        logger.error(f"Error getting models: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting models: {str(e)}")


# COMMENTED OUT: Old .env approach (kept for reference)
# def update_model_in_env(model_name: str) -> bool:
#     """Update the OLLAMA_MODEL in .env file."""
#     try:
#         env_path = os.path.join(os.path.dirname(__file__), '.env')
#         
#         # Read current .env content
#         lines = []
#         if os.path.exists(env_path):
#             with open(env_path, 'r') as f:
#                 lines = f.readlines()
#         
#         # Update OLLAMA_MODEL line
#         updated = False
#         for i, line in enumerate(lines):
#             if line.strip().startswith('OLLAMA_MODEL'):
#                 # Format with quotes: OLLAMA_MODEL = "model_name"
#                 lines[i] = f'OLLAMA_MODEL = "{model_name}"\n'
#                 updated = True
#                 break
#         
#         # If OLLAMA_MODEL not found, add it
#         if not updated:
#             # Add a newline if file doesn't end with one
#             if lines and not lines[-1].endswith('\n'):
#                 lines[-1] += '\n'
#             lines.append(f'OLLAMA_MODEL = "{model_name}"\n')
#         
#         # Write back to .env
#         with open(env_path, 'w') as f:
#             f.writelines(lines)
#         
#         # Update environment variable for current session
#         os.environ['OLLAMA_MODEL'] = model_name
#         
#         # Also reload dotenv to ensure consistency
#         from dotenv import load_dotenv
#         load_dotenv(env_path, override=True)
#         
#         return True
#         
#     except Exception as e:
#         logger.error(f"Error updating .env file: {str(e)}")
#         return False


def select_model(model_name: str, user_email: str) -> Dict[str, str]:
    """Select and update the active Ollama model."""
    if not model_name:
        raise HTTPException(status_code=400, detail="Model name is required")
    
    try:
        # Verify model exists
        result = subprocess.run(
            ["ollama", "list"], 
            capture_output=True, 
            text=True
        )
        
        # Check if model exists in the output
        model_found = False
        for line in result.stdout.split('\n'):
            if line.strip().startswith(model_name):
                model_found = True
                break
        
        if not model_found:
            # Try to pull the model if it doesn't exist
            logger.info(f"Model {model_name} not found locally, attempting to pull...")
            pull_result = subprocess.run(
                ["ollama", "pull", model_name],
                capture_output=True,
                text=True,
                timeout=300  # 5 minute timeout for pulling
            )
            
            if pull_result.returncode != 0:
                raise HTTPException(
                    status_code=404, 
                    detail=f"Model {model_name} not found and could not be pulled: {pull_result.stderr}"
                )
        
        # Update model in database (production approach)
        if not update_model_in_db(model_name):
            raise HTTPException(status_code=500, detail="Failed to update model configuration")
        
        # COMMENTED OUT: Old .env approach
        # if not update_model_in_env(model_name):
        #     raise HTTPException(status_code=500, detail="Failed to update model configuration")
        
        # Log the change
        logger.info(f"User {user_email} switched to model: {model_name}")
        
        return {
            "status": "success",
            "message": f"Successfully switched to model: {model_name}",
            "model": model_name
        }
        
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=408, detail="Model pull operation timed out")
    except Exception as e:
        logger.error(f"Error selecting model: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to select model: {str(e)}")