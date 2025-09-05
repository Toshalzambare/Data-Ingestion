#!/usr/bin/env python
"""Test the smart excerpt extraction logic."""

def get_smart_excerpt(full_text: str, question: str, max_length: int = 500) -> str:
    """
    Extract a smart excerpt from the full text based on the question.
    Looks for keywords from the question and returns surrounding context.
    """
    if not full_text:
        return "No content available"
    
    # If text is short enough, return it all
    if len(full_text) <= max_length:
        return full_text
    
    # Extract keywords from question (remove common words)
    stop_words = {'what', 'how', 'when', 'where', 'why', 'who', 'which', 'is', 'are', 'was', 'were', 
                  'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with',
                  'from', 'up', 'about', 'into', 'through', 'during', 'before', 'after', 'above',
                  'below', 'between', 'under', 'again', 'further', 'then', 'once', 'much', 'many'}
    
    question_words = [word.lower() for word in question.split() 
                      if word.lower() not in stop_words and len(word) > 2]
    
    # Find the best matching section
    best_score = 0
    best_excerpt = ""
    
    # Check each possible excerpt position
    sentences = full_text.split('.')
    for i, sentence in enumerate(sentences):
        score = 0
        sentence_lower = sentence.lower()
        
        # Count keyword matches
        for keyword in question_words:
            if keyword in sentence_lower:
                score += 1
        
        if score > best_score:
            best_score = score
            # Get surrounding context (previous and next sentence)
            start_idx = max(0, i - 1)
            end_idx = min(len(sentences), i + 2)
            best_excerpt = '. '.join(sentences[start_idx:end_idx])
            
            # If we found a good match, return it
            if best_score > 0:
                return best_excerpt[:max_length].strip() + ('...' if len(best_excerpt) > max_length else '')
    
    # If no keywords matched, return the beginning with ellipsis
    return full_text[:max_length].strip() + '...'


# Test cases
test_cases = [
    {
        "full_text": "The Earth orbits around the Sun. It takes approximately 365 days to complete one orbit. This orbital period is what defines a year. The Moon orbits around the Earth.",
        "question": "How long does it take Earth to orbit the Sun?",
        "expected_keywords": ["365 days", "orbit"]
    },
    {
        "full_text": "Python is a high-level programming language. It was created by Guido van Rossum. Python emphasizes code readability. It supports multiple programming paradigms.",
        "question": "Who created Python programming language?",
        "expected_keywords": ["Guido van Rossum", "created"]
    }
]

print("Testing smart excerpt extraction...")
print("=" * 50)

for i, test in enumerate(test_cases, 1):
    print(f"\nTest Case {i}:")
    print(f"Question: {test['question']}")
    
    excerpt = get_smart_excerpt(test['full_text'], test['question'], max_length=200)
    print(f"Extracted: {excerpt}")
    
    # Check if key information is preserved
    found = any(kw.lower() in excerpt.lower() for kw in test['expected_keywords'])
    print(f"Result: {'PASS' if found else 'FAIL'}")

print("\nTest completed!")