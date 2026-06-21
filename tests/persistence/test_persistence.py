import os
import sys
import unittest
from unittest.mock import patch, MagicMock

# Add app to Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.infrastructure.persistence.relational_db.repository_store import RepositoryStore
from app.infrastructure.persistence.relational_db.document_store import DocumentStore

class TestPersistence(unittest.TestCase):
    @patch('app.infrastructure.persistence.relational_db.repository_store.DatabaseService.table')
    def test_repository_store_fallback_insert(self, mock_table):
        # Setup mock for fallback path
        mock_execute = MagicMock()
        mock_execute.execute.side_effect = TypeError("not supported")
        
        mock_select = MagicMock()
        mock_select_execute = MagicMock()
        mock_select_execute.data = [] # No existing row, should do insert
        mock_select.execute.return_value = mock_select_execute
        
        mock_chain = MagicMock()
        mock_chain.upsert.return_value = mock_execute
        mock_chain.select.return_value.eq.return_value = mock_select
        
        mock_table.return_value = mock_chain
        
        # Test fallback
        result = RepositoryStore.upsert_repository_config("test-id", {"format": "HTML"})
        self.assertTrue(result)
        
        # Verify insert was called
        mock_chain.insert.assert_called_once()

    @patch('app.infrastructure.persistence.relational_db.repository_store.DatabaseService.table')
    def test_repository_store_fallback_update(self, mock_table):
        # Setup mock for fallback path update
        mock_execute = MagicMock()
        mock_execute.execute.side_effect = TypeError("not supported")
        
        mock_select_execute = MagicMock()
        mock_select_execute.data = [{"id": "1"}] # Existing row, should do update
        
        mock_chain = MagicMock()
        mock_chain.upsert.return_value = mock_execute
        mock_chain.select.return_value.eq.return_value.execute.return_value = mock_select_execute
        
        mock_table.return_value = mock_chain
        
        # Test fallback
        result = RepositoryStore.upsert_repository_config("test-id", {"format": "HTML"})
        self.assertTrue(result)
        
        # Verify update was called
        mock_chain.update.assert_called_once()
        
    @patch('app.infrastructure.persistence.relational_db.document_store.DatabaseService.table')
    def test_document_store_lookup(self, mock_table):
        # Setup mocks for project document lookup
        mock_repos_execute = MagicMock()
        mock_repos_execute.data = [{"id": "repo-1"}]
        
        mock_docs_execute = MagicMock()
        mock_docs_execute.data = [{"id": "doc-1"}]
        
        # Mock the repositories query chain: .select().eq(project_id).eq(is_main=True).execute()
        mock_chain = MagicMock()
        mock_chain.select.return_value.eq.return_value.eq.return_value.execute.return_value = mock_repos_execute
        
        # Mock the generated_documents query chain: .select().eq(repo_id).eq(doc_type).eq(file_path).order().limit().execute()
        mock_docs_chain = MagicMock()
        mock_docs_chain.select.return_value.eq.return_value.eq.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = mock_docs_execute
        
        def table_side_effect(name):
            if name == "repositories":
                return mock_chain
            elif name == "generated_documents":
                return mock_docs_chain
            return MagicMock()
            
        mock_table.side_effect = table_side_effect
        
        doc = DocumentStore.get_latest_project_document("proj-1", "README")
        self.assertEqual(doc, {"id": "doc-1"})

if __name__ == "__main__":
    unittest.main()
