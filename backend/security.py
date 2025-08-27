import os
from cryptography.fernet import Fernet
from dotenv import load_dotenv

load_dotenv()

# Load the encryption key from the environment
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY")
if not ENCRYPTION_KEY:
    raise ValueError("No ENCRYPTION_KEY set for Flask application")

fernet = Fernet(ENCRYPTION_KEY.encode())

def encrypt_token(token: str) -> bytes:
    """Encrypts a token."""
    return fernet.encrypt(token.encode())

def decrypt_token(encrypted_token: bytes) -> str:
    """Decrypts a token."""
    return fernet.decrypt(encrypted_token).decode()