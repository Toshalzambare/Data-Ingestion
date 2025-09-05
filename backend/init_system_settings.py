#!/usr/bin/env python
"""Initialize system_settings table with default model."""

from database import get_db
from models import SystemSettings
from datetime import datetime

def init_system_settings():
    db = next(get_db())
    try:
        # Check if ollama_model setting exists
        setting = db.query(SystemSettings).filter(SystemSettings.key == "ollama_model").first()
        
        if not setting:
            # Create default setting
            setting = SystemSettings(
                key="ollama_model",
                value="llama3:8b",
                description="The Ollama model to use for LLM operations"
            )
            db.add(setting)
            db.commit()
            print("Created default ollama_model setting: llama3:8b")
        else:
            print(f"Current model in database: {setting.value}")
            
    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    init_system_settings()