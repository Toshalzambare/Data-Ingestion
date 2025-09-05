#!/usr/bin/env python
"""Test the citation extraction improvements."""

from retrieval_v2 import get_smart_excerpt

# Test cases for smart excerpt extraction
test_cases = [
    {
        "full_text": "The Earth orbits around the Sun. It takes approximately 365 days to complete one orbit. This orbital period is what defines a year. The Moon orbits around the Earth.",
        "question": "How long does it take Earth to orbit the Sun?",
        "expected_keywords": ["365 days", "orbit", "year"]
    },
    {
        "full_text": "Python is a high-level programming language. It was created by Guido van Rossum. Python emphasizes code readability. It supports multiple programming paradigms.",
        "question": "Who created Python programming language?",
        "expected_keywords": ["Guido van Rossum", "created"]
    },
    {
        "full_text": "Machine learning is a subset of artificial intelligence. It enables systems to learn from data. Deep learning is a subset of machine learning. Neural networks are used in deep learning.",
        "question": "What is the relationship between machine learning and AI?",
        "expected_keywords": ["subset", "artificial intelligence"]
    }
]

print("Testing get_smart_excerpt function...")
print("=" * 50)

for i, test in enumerate(test_cases, 1):
    print(f"\nTest Case {i}:")
    print(f"Question: {test['question']}")
    
    excerpt = get_smart_excerpt(test['full_text'], test['question'], max_length=200)
    print(f"Extracted excerpt: {excerpt}")
    
    # Check if key information is preserved
    found_keywords = []
    for keyword in test['expected_keywords']:
        if keyword.lower() in excerpt.lower():
            found_keywords.append(keyword)
    
    if found_keywords:
        print(f"✓ Found keywords: {', '.join(found_keywords)}")
    else:
        print(f"✗ No expected keywords found")
    
    print("-" * 40)

# Test edge cases
print("\nEdge Cases:")
print("=" * 50)

# Empty text
excerpt = get_smart_excerpt("", "Any question", 100)
print(f"Empty text result: {excerpt}")

# Very short text
short_text = "Brief content."
excerpt = get_smart_excerpt(short_text, "What is this?", 100)
print(f"Short text result: {excerpt}")

# No matching keywords
excerpt = get_smart_excerpt("Apples are fruits. Oranges are also fruits.", "What is quantum physics?", 100)
print(f"No match result: {excerpt}")

print("\n✅ Test completed!")