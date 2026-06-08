import pytest
from app.agents.QAVerifier.strategies.changelog import ChangelogStrategy
from app.agents.QAVerifier.state import QAVerifierState

@pytest.fixture
def changelog_strategy():
    return ChangelogStrategy()

@pytest.mark.asyncio
class TestChangelogStrategy:
    
    async def test_empty_document_passes_vacuously(self, changelog_strategy):
        state = QAVerifierState(document_content="   ", repository_id="repo1")
        result = await changelog_strategy.verify(state, config={})
        tier2 = result["tier2_result"]
        assert tier2["passed"] is True
        assert tier2["score"] == 1.0

    async def test_no_commit_delta_passes_with_warning(self, changelog_strategy):
        state = QAVerifierState(
            document_content="Added new SomeFeatureService.",
            repository_id="repo1",
            modified_nodes=[],
            added_nodes=[],
            deleted_nodes=[]
        )
        result = await changelog_strategy.verify(state, config={})
        tier2 = result["tier2_result"]
        assert tier2["passed"] is True
        assert tier2["score"] == 0.75
        assert any("No commit delta available" in issue for issue in tier2["issues"])

    async def test_all_mentions_in_delta_passes(self, changelog_strategy):
        doc = "UserAuthService ValidationUtils"
        state = QAVerifierState(
            document_content=doc,
            repository_id="repo1",
            modified_nodes=[{"name": "UserAuthService"}, {"name": "ValidationUtils"}],
            added_nodes=[],
            deleted_nodes=[]
        )
        result = await changelog_strategy.verify(state, config={})
        tier2 = result["tier2_result"]
        assert tier2["passed"] is True
        assert tier2["score"] == 1.0
        assert len(tier2["issues"]) == 0

    async def test_mentions_below_hallucination_threshold_passes(self, changelog_strategy):
        # Threshold is 0.25. We need 5 terms, 1 false mention => 0.20 hallucination rate.
        doc = "UserAuthService ValidationUtils ConfigLoader CacheManager GhostNode"
        state = QAVerifierState(
            document_content=doc,
            repository_id="repo1",
            modified_nodes=[{"name": "UserAuthService"}],
            added_nodes=[
                {"name": "ValidationUtils"},
                {"name": "ConfigLoader"},
                {"name": "CacheManager"},
            ],
            deleted_nodes=[]
        )
        result = await changelog_strategy.verify(state, config={})
        tier2 = result["tier2_result"]
        assert tier2["passed"] is True
        # Hallucination rate = 1 / 5 = 0.20
        assert 0.79 < tier2["score"] < 0.81
        assert len(tier2["issues"]) == 0

    async def test_mentions_above_hallucination_threshold_fails(self, changelog_strategy):
        # Threshold is 0.25. 4 terms, 2 false mentions => 0.50 hallucination rate.
        doc = "UserAuthService GhostNode FakeClass OtherFake"
        state = QAVerifierState(
            document_content=doc,
            repository_id="repo1",
            modified_nodes=[{"name": "UserAuthService"}],
            added_nodes=[{"name": "OtherFake"}],
            deleted_nodes=[]
        )
        result = await changelog_strategy.verify(state, config={})
        tier2 = result["tier2_result"]
        assert tier2["passed"] is False
        # rate = 2/4 = 0.50. score = 0.50
        assert 0.49 < tier2["score"] < 0.51
        assert len(tier2["issues"]) > 0
        assert "Changelog references 2 entities not in current commit" in tier2["issues"][0]

    async def test_mention_in_file_path_passes(self, changelog_strategy):
        """Even if the name doesn't match exactly, if the file_path matches, it's valid."""
        doc = "CoreEngine coreengine_py"
        # "CoreEngine" and "coreengine_py" will be extracted.
        # "coreengine_py" is matched because it's a substring of "src/coreengine_py/engine.py" perhaps? Wait, no, we need the exact token.
        # The token is checked via `any(e.lower() in fp for fp in changed_paths)`
        state = QAVerifierState(
            document_content=doc,
            repository_id="repo1",
            modified_nodes=[{"name": "SomeOtherName", "file_path": "src/coreengine_py/coreengine.py"}],
        )
        result = await changelog_strategy.verify(state, config={})
        tier2 = result["tier2_result"]
        assert tier2["passed"] is True

    async def test_build_commit_inventory(self, changelog_strategy):
        state = QAVerifierState(
            modified_nodes=[{"name": "ModNode", "file_path": "mod.py"}],
            added_nodes=[{"name": "AddNode"}],  # No file_path
            deleted_nodes=[{"file_path": "del.py"}],  # No name
            repository_id="repo1"
        )
        names, paths = changelog_strategy._build_commit_inventory(state)
        # Should be lowercased by the method
        assert names == {"modnode", "addnode"}
        assert paths == {"mod.py", "del.py"}
