"""
Password utility module that handles bcrypt with warning suppression
"""
import warnings
from passlib.context import CryptContext

# Suppress the known bcrypt version warning
warnings.filterwarnings("ignore", message=".*error reading bcrypt version.*")

# Create password context with bcrypt
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=12
)

def get_password_hash(password: str) -> str:
    """Hash a password for storing."""
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a stored password against provided password."""
    return pwd_context.verify(plain_password, hashed_password)