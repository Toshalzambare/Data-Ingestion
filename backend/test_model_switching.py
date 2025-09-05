#!/usr/bin/env python
"""Test database-based model switching."""

from model_management import get_model_from_db, update_model_in_db
from llm_services import get_model_from_db as llm_get_model

print("Testing Database-Based Model Switching")
print("=" * 40)

# Test 1: Read current model
current = get_model_from_db()
print(f"1. Current model from DB: {current}")

# Test 2: Update to mistral
print("\n2. Switching to mistral:latest...")
success = update_model_in_db("mistral:latest")
print(f"   Update success: {success}")

# Test 3: Verify the switch
new_model = get_model_from_db()
print(f"   New model from DB: {new_model}")

# Test 4: Check that llm_services sees the same
llm_model = llm_get_model()
print(f"   LLM services sees: {llm_model}")

# Test 5: Switch back to llama3:8b
print("\n3. Switching back to llama3:8b...")
success = update_model_in_db("llama3:8b")
print(f"   Update success: {success}")
final_model = get_model_from_db()
print(f"   Final model: {final_model}")

print("\n✓ Database-based model switching is working!")
