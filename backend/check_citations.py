from models import ChatSession, ChatMessage, ChatCitation
from database import SessionLocal
import json

db = SessionLocal()

# Find a session with citations
sessions = db.query(ChatSession).all()
for session in sessions:
    for msg in session.messages:
        if msg.citations:
            print(f"Session ID: {session.id}")
            print(f"Message ID: {msg.id}")
            print(f"Citations found: {len(msg.citations)}")
            for i, c in enumerate(msg.citations[:3]):
                print(f"  Citation {i+1}:")
                print(f"    Database ID (c.id): {c.id}")
                print(f"    File name: {c.file_name}")
            break
    if any(m.citations for m in session.messages):
        break

db.close()