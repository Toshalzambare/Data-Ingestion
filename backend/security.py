import os
import warnings
from cryptography.fernet import Fernet
from dotenv import load_dotenv
from passlib.context import CryptContext

load_dotenv()

# Load the encryption key from the environment
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY")
if not ENCRYPTION_KEY:
    raise ValueError("No ENCRYPTION_KEY set for Flask application")

fernet = Fernet(ENCRYPTION_KEY.encode())

# Suppress the known bcrypt version warning that occurs with newer bcrypt versions
warnings.filterwarnings("ignore", message=".*error reading bcrypt version.*")
warnings.filterwarnings("ignore", category=UserWarning, module="passlib")

# Password hashing context - use bcrypt with proper configuration
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=12  # Explicitly set bcrypt rounds
)

def encrypt_token(token: str) -> bytes:
    """Encrypts a token."""
    return fernet.encrypt(token.encode())

def decrypt_token(encrypted_token: bytes) -> str:
    """Decrypts a token."""
    return fernet.decrypt(encrypted_token).decode()

def get_password_hash(password: str) -> str:
    """Hash a password for storing."""
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a stored password against provided password."""
    return pwd_context.verify(plain_password, hashed_password)