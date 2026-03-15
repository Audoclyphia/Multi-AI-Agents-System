"""
Util Helping functions
"""

from typing import List, Any, Union, Optional
import logging
import json
# Configuration: set to False to use compact JSON instead
USE_TOON = False

# Try importing pytoon_encoder
try:
    from pytoon_encoder import encode as toon_encode, decode as toon_decode
    TOON_AVAILABLE = True
except ImportError:
    logging.warning("pytoon-encoder not installed. Falling back to JSON only.")
    TOON_AVAILABLE = False
    # Define dummy functions so code doesn't break
    def toon_encode(*args, **kwargs):
        raise NotImplementedError
    def toon_decode(*args, **kwargs):
        raise NotImplementedError


def safe_json_loads(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return None
    return value

def to_list(value: Any) -> List[Any]:
    if isinstance(value, list):
        return value
    if value is None:
        return []
    return [value]

def format_context(data: Union[dict, list], use_toon: Optional[bool] = None) -> str:
    """
    Format context data using either TOON or compact JSON.
    
    Args:
        data: Python data structure (dict/list) to format
        use_toon: Override the global USE_TOON flag
    
    Returns:
        Formatted string in either TOON or compact JSON
    """
    if use_toon is None:
        use_toon = USE_TOON

    if use_toon and TOON_AVAILABLE:
        return _format_as_toon(data)
    else:
        return _format_as_json(data)


def _format_as_toon(data: Union[dict, list]) -> str:
    """Convert Python data to TOON format using pytoon-encoder."""
    try:
        # You can adjust indent and delimiter as needed
        toon_str = toon_encode(data, indent=2, delimiter=',')
        # Wrap in code block for clarity (LLMs recognise ```toon)
        return f"```toon\n{toon_str}\n```"
    except Exception as e:
        logging.error(f"TOON encoding failed: {e}. Falling back to JSON.")
        return _format_as_json(data)


def _format_as_json(data: Union[dict, list]) -> str:
    """Convert Python data to compact JSON (no extra whitespace)."""
    return json.dumps(data, separators=(',', ':'))


def toon_to_python(toon_str: str) -> Any:
    """
    Convert TOON string back to Python data structure.
    Useful for parsing LLM responses that may be in TOON.
    """
    if not TOON_AVAILABLE:
        logging.error("TOON decode not available: pytoon-encoder not installed.")
        return None

    try:
        # Remove code block markers if present
        clean_str = toon_str.replace('```toon\n', '').replace('\n```', '')
        return toon_decode(clean_str)
    except Exception as e:
        logging.error(f"TOON decode failed: {e}")
        return None


# Optional: token savings tracker (requires tiktoken)
def track_token_savings(original_json: str, toon_str: str) -> dict:
    """
    Estimate token savings when using TOON vs JSON.
    Requires `pip install tiktoken`.
    """
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")  # GPT-4 tokenizer

        json_tokens = len(enc.encode(original_json))
        # Remove code block markers before counting toon tokens
        clean_toon = toon_str.replace('```toon\n', '').replace('\n```', '')
        toon_tokens = len(enc.encode(clean_toon))

        return {
            "json_tokens": json_tokens,
            "toon_tokens": toon_tokens,
            "savings": json_tokens - toon_tokens,
            "savings_percent": round((1 - toon_tokens/json_tokens) * 100, 1)
        }
    except ImportError:
        logging.warning("tiktoken not installed. Install with `pip install tiktoken` to use token tracking.")
        return {}