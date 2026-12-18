import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from urgithub_core.discovery import Discovery


class DiscoveryPathSafetyTests(unittest.TestCase):
    def make_discovery(self, workspace, deleted):
        discovery = object.__new__(Discovery)
        discovery.paths = SimpleNamespace(repos=workspace, deleted=deleted)
        discovery.log = Mock()
        discovery.event = Mock()
        discovery._j = Mock()
        return discovery

    def test_external_registry_path_is_not_a_managed_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = root / "managed"
            external = root / "external"
            workspace.mkdir()
            external.mkdir()
            (external / ".git").mkdir()
            discovery = self.make_discovery(workspace, root / "deleted")
            self.assertFalse(discovery._is_managed_repo_path(external))

    def test_nested_directory_is_not_accepted_as_worktree_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = root / "managed"
            repo = workspace / "repo"
            nested = repo / "nested"
            nested.mkdir(parents=True)
            (repo / ".git").mkdir()
            discovery = self.make_discovery(workspace, root / "deleted")
            top = SimpleNamespace(
                returncode=0, stdout=str(repo), stdout_truncated=False
            )
            with patch("urgithub_core.discovery.gitops.run_git", return_value=top):
                self.assertTrue(discovery._is_managed_repo_path(repo))
                self.assertFalse(discovery._is_managed_repo_path(nested))

    def test_quarantine_refuses_path_that_fails_identity_check(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = root / "managed"
            external = root / "external"
            deleted = root / "deleted"
            workspace.mkdir()
            external.mkdir()
            deleted.mkdir()
            (external / ".git").mkdir()
            discovery = self.make_discovery(workspace, deleted)

            discovery._quarantine("demo", {}, external)

            self.assertTrue(external.exists())
            self.assertFalse((deleted / "demo").exists())
            discovery.event.assert_called_once()

    def test_repository_name_validation_rejects_path_traversal(self):
        self.assertTrue(Discovery._safe_repo_name("valid-repo_1.0"))
        self.assertFalse(Discovery._safe_repo_name("../outside"))
        self.assertFalse(Discovery._safe_repo_name("nested/repo"))
        self.assertFalse(Discovery._safe_repo_name(".."))


if __name__ == "__main__":
    unittest.main()
