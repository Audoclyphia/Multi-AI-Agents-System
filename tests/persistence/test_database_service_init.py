import os
import pytest
from unittest.mock import patch
from app.infrastructure.persistence.relational_db.database_service import DatabaseService

@pytest.fixture(autouse=True)
def wipe_singleton():
    DatabaseService._instance = None
    yield
    DatabaseService._instance = None

@patch.dict(os.environ, {}, clear=True)
def test_missing_url_raises_error():
    with pytest.raises(ValueError, match="SUPABASE_POSTGRES_PROJECT_URL must be set"):
        DatabaseService.get_client()

@patch.dict(os.environ, {"SUPABASE_POSTGRES_PROJECT_URL": "http://localhost"}, clear=True)
def test_missing_keys_raises_error():
    with pytest.raises(ValueError, match="set either SUPABASE_SERVICE_ROLE_KEY or SUPABASE_ANON_KEY"):
        DatabaseService.get_client()

@patch.dict(os.environ, {
    "SUPABASE_POSTGRES_PROJECT_URL": "http://localhost",
    "SUPABASE_SERVICE_ROLE_KEY": "secret",
    "SUPABASE_ANON_KEY": "anon"
}, clear=True)
@patch("app.infrastructure.persistence.relational_db.database_service.create_client")
def test_prefers_service_role_key(mock_create_client):
    DatabaseService.get_client()
    # Supabase client now includes options parameter
    mock_create_client.assert_called_once()
    args, kwargs = mock_create_client.call_args
    assert args[0] == "http://localhost"
    assert args[1] == "secret"
    assert "options" in kwargs
