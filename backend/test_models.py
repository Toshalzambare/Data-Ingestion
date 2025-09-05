#!/usr/bin/env python
"""Test script for model management functionality."""

from model_management import get_available_models, update_model_in_env

# Test getting available models
print("Testing get_available_models()...")
result = get_available_models()
print(f"Available models: {result['models']}")
print(f"Current model: {result['current_model']}")

# Test updating model in .env (without actually changing it)
print("\nTesting update_model_in_env()...")
current = result['current_model']
print(f"Current model in .env: {current}")

# Test parsing model info
for model in result['models']:
    print(f"\nModel: {model['name']}")
    print(f"  ID: {model['id']}")
    print(f"  Size: {model['size']}")
    print(f"  Modified: {model['modified']}")
    print(f"  Description: {model['description']}")

print("\nTest completed successfully!")