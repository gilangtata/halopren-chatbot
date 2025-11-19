"""
Security utilities for password hashing and JWT token management.

Provides bcrypt password hashing and JWT token generation/validation.
"""

import secrets
from datetime import datetime, timedelta
from typing import Any, Optional, Tuple

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# Password hashing context using bcrypt
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plain password against a hashed password.

    Args:
        plain_password: The plain text password
        hashed_password: The bcrypt hashed password

    Returns:
        bool: True if password matches, False otherwise
    """
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """
    Hash a password using bcrypt.

    Args:
        password: The plain text password to hash

    Returns:
        str: The bcrypt hashed password
    """
    return pwd_context.hash(password)


def create_access_token(
    subject: str | int, expires_delta: Optional[timedelta] = None
) -> str:
    """
    Create a JWT access token.

    Args:
        subject: The subject (usually user ID or email)
        expires_delta: Optional custom expiration time

    Returns:
        str: Encoded JWT token
    """
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(
            minutes=settings.access_token_expire_minutes
        )

    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt


def decode_access_token(token: str) -> Optional[dict[str, Any]]:
    """
    Decode and validate a JWT access token.

    Args:
        token: The JWT token to decode

    Returns:
        Optional[dict]: The decoded token payload, or None if invalid
    """
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=[settings.algorithm]
        )
        return payload
    except JWTError:
        return None


def create_refresh_token(subject: str | int, expires_days: int = 7) -> str:
    """
    Create a JWT refresh token with longer expiration.

    Args:
        subject: The subject (usually user ID or email)
        expires_days: Number of days until token expires

    Returns:
        str: Encoded JWT refresh token
    """
    expire = datetime.utcnow() + timedelta(days=expires_days)
    to_encode = {"exp": expire, "sub": str(subject), "type": "refresh"}
    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt


# ============================================================================
# API Key Generation and Hashing
# ============================================================================


def generate_api_key() -> Tuple[str, str, str]:
    """
    Generate a new API key with secure random data.
    
    The API key consists of:
    - Prefix: Configurable prefix (default: "rag_")
    - Random part: 48 characters of URL-safe base64 encoded random data
    
    The key is hashed using bcrypt for secure storage, and a prefix
    is extracted for fast database lookups.
    
    Returns:
        Tuple[str, str, str]: A tuple containing:
            - full_key: The complete API key (shown only once to user)
            - key_hash: Bcrypt hash of the full key (stored in database)
            - key_prefix: First 12 characters for identification (stored in database)
    
    Example:
        >>> full_key, key_hash, key_prefix = generate_api_key()
        >>> print(full_key)
        'rag_abc123def456ghi789jkl012mno345pqr678stu901vwx234'
        >>> print(key_prefix)
        'rag_abc12345'
        >>> print(key_hash)
        '$2b$12$...'
    
    Security Notes:
        - The full key should be shown to the user only once at generation
        - Only the key_hash and key_prefix are stored in the database
        - The key_prefix enables fast lookups without exposing the full key
        - Bcrypt hashing makes brute-force attacks computationally expensive
    """
    # Get prefix from settings
    prefix = settings.api_key_prefix
    
    # Generate random part (36 bytes = 48 characters in base64)
    # Using secrets.token_urlsafe for cryptographically strong random data
    random_bytes = 36  # Will produce ~48 characters in base64
    random_part = secrets.token_urlsafe(random_bytes)
    
    # Construct full key
    full_key = prefix + random_part
    
    # Hash the full key using bcrypt
    key_hash = pwd_context.hash(full_key)
    
    # Extract prefix for fast lookup (first 12 characters)
    key_prefix = full_key[:12]
    
    return full_key, key_hash, key_prefix


def verify_api_key(plain_key: str, hashed_key: str) -> bool:
    """
    Verify a plain API key against a hashed API key.
    
    Uses bcrypt verification to check if the provided plain key
    matches the stored hash.
    
    Args:
        plain_key: The plain text API key from the request
        hashed_key: The bcrypt hashed API key from the database
    
    Returns:
        bool: True if the key matches, False otherwise
    
    Example:
        >>> full_key, key_hash, key_prefix = generate_api_key()
        >>> verify_api_key(full_key, key_hash)
        True
        >>> verify_api_key("wrong_key", key_hash)
        False
    
    Security Notes:
        - Uses constant-time comparison to prevent timing attacks
        - Bcrypt's built-in verification handles salt extraction
        - Failed verifications should be rate-limited to prevent brute-force
    """
    return pwd_context.verify(plain_key, hashed_key)


def extract_key_prefix(api_key: str) -> str:
    """
    Extract the key prefix from a full API key.
    
    The prefix is used for fast database lookups before performing
    the expensive bcrypt verification.
    
    Args:
        api_key: The full API key
    
    Returns:
        str: The first 12 characters of the key
    
    Example:
        >>> extract_key_prefix("rag_abc123def456ghi789jkl012mno345pqr678")
        'rag_abc12345'
    """
    return api_key[:12] if len(api_key) >= 12 else api_key
