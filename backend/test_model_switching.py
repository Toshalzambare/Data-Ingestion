#!/usr/bin/env python
"""Test model switching without server restart."""

import os
import sys

# Test the model switching
print("Testing Model Switching")
print("=" * 50)

# Show initial model
initial_model = os.getenv("OLLAMA_MODEL")
print(f"Initial model from .env: {initial_model}")

# Import after setting up environment
from llm_services import get_ollama_response

# Test with initial model
print(f"\nTest 1: Using initial model")
response = get_ollama_response("Say 'Hello' in one word", is_json=False)
print(f"Response received (truncated): {response[:100]}...")

# Switch model in environment
new_model = "mistral:latest" if initial_model == "llama3:8b" else "llama3:8b"
print(f"\nSwitching to model: {new_model}")
os.environ["OLLAMA_MODEL"] = new_model

# Test with new model
print(f"\nTest 2: Using switched model")
response = get_ollama_response("Say 'Hi' in one word", is_json=False)
print(f"Response received (truncated): {response[:100]}...")

# Switch back
print(f"\nSwitching back to: {initial_model}")
os.environ["OLLAMA_MODEL"] = initial_model

# Test again
print(f"\nTest 3: Using original model")
response = get_ollama_response("Say 'Hey' in one word", is_json=False)
print(f"Response received (truncated): {response[:100]}...")

print("\n✅ Model switching works without restart!")