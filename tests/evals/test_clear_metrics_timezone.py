"""Test for CLEAR metrics timezone import fix.

Verifies that the timezone import is present and get_current_timestamp works.
"""

from datetime import datetime, timezone
from evals.schemas.clear_metrics_schema import get_current_timestamp


def test_timezone_import_works():
    """Test that timezone is imported and can be used."""
    # This test verifies the fix for: name 'timezone' is not defined
    timestamp = get_current_timestamp()
    assert timestamp is not None
    assert isinstance(timestamp, str)
    # Should be a valid ISO format timestamp
    assert "T" in timestamp or "Z" in timestamp


def test_datetime_now_timezone_utc_works():
    """Test that datetime.now(timezone.utc) works correctly."""
    # This is the pattern used in clear_metrics_schema.py
    now = datetime.now(timezone.utc)
    assert now is not None
    assert now.tzinfo is not None
