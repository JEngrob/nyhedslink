"""Security utilities for the Randers news scraper."""
import re
import secrets
import hashlib
from pathlib import Path
from typing import Optional
from fastapi import HTTPException, Header, Security
from fastapi.security import APIKeyHeader

from backend.config import DATA_DIR
from backend.logging_config import get_logger

logger = get_logger(__name__)

# API Key security scheme
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def validate_filename(filename: str) -> str:
    """
    Validate filename to prevent path traversal attacks.

    Args:
        filename: The filename to validate

    Returns:
        Validated filename

    Raises:
        HTTPException: If filename is invalid or contains path traversal
    """
    if not filename:
        logger.warning("Empty filename provided")
        raise HTTPException(status_code=400, detail="Filename cannot be empty")

    # Remove any URL encoding remnants
    if '%' in filename:
        logger.warning(f"URL-encoded characters in filename: {filename}")
        raise HTTPException(status_code=400, detail="Filename contains invalid characters")

    # Check for path traversal sequences
    if '..' in filename:
        logger.error(f"Path traversal attempt detected: {filename}")
        raise HTTPException(status_code=400, detail="Invalid filename: path traversal detected")

    # Check for absolute paths
    if filename.startswith('/') or filename.startswith('\\'):
        logger.error(f"Absolute path attempt detected: {filename}")
        raise HTTPException(status_code=400, detail="Invalid filename: absolute paths not allowed")

    # Only allow alphanumeric, hyphen, underscore, dot
    # This regex allows Danish characters and common filename chars
    if not re.match(r'^[a-zA-Z0-9æøåÆØÅ._-]+$', filename):
        logger.warning(f"Invalid characters in filename: {filename}")
        raise HTTPException(status_code=400, detail="Filename contains invalid characters")

    # Ensure filename ends with .json
    if not filename.endswith('.json'):
        logger.warning(f"Filename doesn't end with .json: {filename}")
        raise HTTPException(status_code=400, detail="Filename must end with .json")

    # Additional safety check - resolve path and ensure it's within DATA_DIR
    # This is the ultimate protection against path traversal
    try:
        # This will be checked later with actual year/month, but we can validate the filename itself
        test_path = Path(filename).resolve()
        if '..' in test_path.parts:
            logger.error(f"Path traversal in resolved path: {filename}")
            raise HTTPException(status_code=400, detail="Invalid filename")
    except Exception as e:
        logger.error(f"Error resolving filename {filename}: {e}")
        raise HTTPException(status_code=400, detail="Invalid filename format")

    logger.debug(f"Filename validated: {filename}")
    return filename


def validate_year(year: int) -> int:
    """
    Validate year parameter.

    Args:
        year: Year to validate

    Returns:
        Validated year

    Raises:
        HTTPException: If year is invalid
    """
    if year < 1970 or year > 2100:
        logger.warning(f"Invalid year provided: {year}")
        raise HTTPException(
            status_code=400,
            detail=f"Year must be between 1970 and 2100, got {year}"
        )
    return year


def validate_month(month: int) -> int:
    """
    Validate month parameter.

    Args:
        month: Month to validate

    Returns:
        Validated month

    Raises:
        HTTPException: If month is invalid
    """
    if month < 1 or month > 12:
        logger.warning(f"Invalid month provided: {month}")
        raise HTTPException(
            status_code=400,
            detail=f"Month must be between 1 and 12, got {month}"
        )
    return month


def validate_article_path(year: int, month: int, filename: str) -> Path:
    """
    Validate and construct safe article file path.

    This is the final safeguard - even if individual validations are bypassed,
    this function ensures the resolved path is within DATA_DIR.

    Args:
        year: Article year
        month: Article month
        filename: Article filename

    Returns:
        Safe, validated Path object

    Raises:
        HTTPException: If path is invalid or outside DATA_DIR
    """
    # Validate individual components
    validate_year(year)
    validate_month(month)
    validate_filename(filename)

    # Construct path
    filepath = DATA_DIR / str(year) / f"{month:02d}" / filename

    # Resolve to absolute path and verify it's within DATA_DIR
    try:
        resolved_path = filepath.resolve()
        resolved_data_dir = DATA_DIR.resolve()

        # Check if resolved path is within DATA_DIR
        if not str(resolved_path).startswith(str(resolved_data_dir)):
            logger.error(f"Path traversal detected: {resolved_path} not in {resolved_data_dir}")
            raise HTTPException(
                status_code=400,
                detail="Invalid path: outside data directory"
            )

        logger.debug(f"Article path validated: {resolved_path}")
        return resolved_path

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error validating article path: {e}", exc_info=True)
        raise HTTPException(status_code=400, detail="Invalid article path")


def generate_api_key() -> str:
    """
    Generate a secure random API key.

    Returns:
        64-character hexadecimal API key
    """
    return secrets.token_hex(32)


def hash_api_key(api_key: str) -> str:
    """
    Hash an API key for secure storage.

    Args:
        api_key: The API key to hash

    Returns:
        SHA256 hash of the API key
    """
    return hashlib.sha256(api_key.encode()).hexdigest()


async def verify_api_key(api_key: Optional[str] = Security(api_key_header)) -> str:
    """
    Verify API key from request header.

    Args:
        api_key: API key from X-API-Key header

    Returns:
        Validated API key

    Raises:
        HTTPException: If API key is missing or invalid
    """
    from backend.config import API_KEY, REQUIRE_API_KEY

    # If API key requirement is disabled, allow access
    if not REQUIRE_API_KEY:
        logger.debug("API key requirement disabled, allowing access")
        return "disabled"

    if not api_key:
        logger.warning("API key missing from request")
        raise HTTPException(
            status_code=401,
            detail="API key required. Include X-API-Key header."
        )

    if not API_KEY:
        logger.error("API_KEY not configured in environment")
        raise HTTPException(
            status_code=500,
            detail="API authentication not configured"
        )

    # Compare hashed values to prevent timing attacks
    provided_hash = hash_api_key(api_key)
    expected_hash = hash_api_key(API_KEY)

    if not secrets.compare_digest(provided_hash, expected_hash):
        logger.warning(f"Invalid API key attempt: {api_key[:8]}...")
        raise HTTPException(
            status_code=401,
            detail="Invalid API key"
        )

    logger.debug("API key validated successfully")
    return api_key


def sanitize_input(text: str, max_length: int = 1000) -> str:
    """
    Sanitize text input to prevent injection attacks.

    Args:
        text: Text to sanitize
        max_length: Maximum allowed length

    Returns:
        Sanitized text

    Raises:
        HTTPException: If input is too long or contains dangerous patterns
    """
    if not text:
        return text

    if len(text) > max_length:
        logger.warning(f"Input too long: {len(text)} > {max_length}")
        raise HTTPException(
            status_code=400,
            detail=f"Input too long (max {max_length} characters)"
        )

    # Check for common injection patterns
    dangerous_patterns = [
        r'<script[^>]*>.*?</script>',  # XSS
        r'javascript:',  # JavaScript protocol
        r'on\w+\s*=',  # Event handlers
        r'eval\s*\(',  # Code evaluation
        r'exec\s*\(',  # Code execution
    ]

    for pattern in dangerous_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            logger.error(f"Dangerous pattern detected in input: {pattern}")
            raise HTTPException(
                status_code=400,
                detail="Input contains potentially dangerous content"
            )

    return text
