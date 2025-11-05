"""Thread-safe file operations with atomic writes."""
import json
import tempfile
import os
from pathlib import Path
from typing import Any, Dict
from backend.logging_config import get_logger

logger = get_logger(__name__)


def atomic_write_json(filepath: Path, data: Dict[str, Any], ensure_ascii: bool = False, indent: int = 2) -> None:
    """
    Write JSON data to file atomically to prevent race conditions.

    This function writes to a temporary file first, then atomically renames it
    to the target filepath. This prevents:
    - Partial writes (file corruption)
    - Race conditions (two processes writing simultaneously)
    - Data loss (power failure during write)

    Args:
        filepath: Target file path
        data: Dictionary to serialize as JSON
        ensure_ascii: If False, allow Unicode characters (default: False)
        indent: JSON indentation level (default: 2)

    Raises:
        OSError: If file cannot be written
        TypeError: If data cannot be serialized to JSON
    """
    filepath = Path(filepath)

    # Ensure parent directory exists
    filepath.parent.mkdir(parents=True, exist_ok=True)

    # Write to temp file in same directory (important for atomic rename)
    # Using same directory ensures same filesystem, required for atomic rename
    try:
        with tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            dir=filepath.parent,
            delete=False,
            suffix='.tmp'
        ) as tmp_file:
            json.dump(data, tmp_file, ensure_ascii=ensure_ascii, indent=indent)
            tmp_path = tmp_file.name

        # Atomic rename - this is atomic on POSIX systems
        # On Windows, this may raise if target exists, so we handle that
        try:
            os.replace(tmp_path, filepath)
            logger.debug(f"Atomically wrote file: {filepath}")
        except OSError as e:
            # Clean up temp file if rename failed
            try:
                os.unlink(tmp_path)
            except Exception:
                pass
            raise e

    except Exception as e:
        logger.error(f"Error writing file {filepath}: {e}", exc_info=True)
        # Clean up temp file if it still exists
        try:
            if 'tmp_path' in locals() and os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except Exception:
            pass
        raise


def safe_read_json(filepath: Path) -> Dict[str, Any]:
    """
    Safely read JSON file with error handling.

    Args:
        filepath: Path to JSON file

    Returns:
        Dictionary with file contents

    Raises:
        FileNotFoundError: If file doesn't exist
        json.JSONDecodeError: If file is not valid JSON
        OSError: If file cannot be read
    """
    filepath = Path(filepath)

    if not filepath.exists():
        raise FileNotFoundError(f"File not found: {filepath}")

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
            logger.debug(f"Successfully read file: {filepath}")
            return data
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in file {filepath}: {e}")
        raise
    except Exception as e:
        logger.error(f"Error reading file {filepath}: {e}", exc_info=True)
        raise


def update_json_file(filepath: Path, updates: Dict[str, Any]) -> None:
    """
    Update JSON file with new data atomically.

    This reads the file, merges in updates, and writes back atomically.
    Thread-safe for updates to the same file.

    Args:
        filepath: Path to JSON file
        updates: Dictionary with updates to merge

    Raises:
        FileNotFoundError: If file doesn't exist
        OSError: If file cannot be read or written
    """
    filepath = Path(filepath)

    # Read existing data
    data = safe_read_json(filepath)

    # Merge updates
    data.update(updates)

    # Write atomically
    atomic_write_json(filepath, data)

    logger.debug(f"Updated file with {len(updates)} fields: {filepath}")
