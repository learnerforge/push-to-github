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

    def test_rename_sanitizes_remote_url_before_persisting_and_setting_origin(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = root / "managed"
            old_path = workspace / "old-name"
            old_path.mkdir(parents=True)
            (old_path / ".git").mkdir()
            discovery = self.make_discovery(workspace, root / "deleted")
            discovery.github_urls = {
                "new-name": "https://user:secret@github.com/owner/new-name.git?token=private"
            }
            discovery.owner = "owner"
            discovery.registry = Mock()
            discovery.registry.get.return_value = None
            entry = {"path": str(old_path), "url": "https://github.com/owner/old-name"}
            success = SimpleNamespace(returncode=0, stdout="", stderr="", stdout_truncated=False)

            with patch.object(discovery, "_is_managed_repo_path", return_value=True), \
                 patch("urgithub_core.discovery.gitops.run_git", return_value=success) as run_git:
                discovery._rename_repo("old-name", "new-name", entry, old_path)

            target = workspace / "new-name"
            self.assertTrue(target.is_dir())
            self.assertEqual(entry["path"], str(target))
            self.assertEqual(entry["url"], "https://github.com/owner/new-name")
            self.registry_set = discovery.registry.set
            self.registry_set.assert_called_once_with("new-name", entry)
            args = run_git.call_args.args[0]
            self.assertEqual(args, [
                "remote", "set-url", "origin", "https://github.com/owner/new-name.git"
            ])
            self.assertNotIn("secret", repr(args))
            self.assertNotIn("private", repr(args))

    def test_clone_uses_and_stores_credential_free_remote_url(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = root / "managed"
            workspace.mkdir()
            discovery = self.make_discovery(workspace, root / "deleted")
            discovery.owner = ""
            url = "https://user:secret@github.com/owner/demo.git?token=private"
            entry = {"url": url}
            target = workspace / "demo"
            success = SimpleNamespace(returncode=0, stdout="", stderr="", stdout_truncated=False)

            with patch("urgithub_core.discovery.gitops.run_git", return_value=success) as run_git:
                discovery._clone("demo", url, target, entry)

            args = run_git.call_args.args[0]
            self.assertEqual(args, [
                "clone", "https://github.com/owner/demo.git", str(target)
            ])
            self.assertEqual(entry["url"], "https://github.com/owner/demo")
            self.assertNotIn("secret", repr(args))
            self.assertNotIn("private", repr(args))

    def test_repository_name_validation_rejects_path_traversal(self):
        self.assertTrue(Discovery._safe_repo_name("valid-repo_1.0"))
        self.assertFalse(Discovery._safe_repo_name("../outside"))
        self.assertFalse(Discovery._safe_repo_name("nested/repo"))
        self.assertFalse(Discovery._safe_repo_name(".."))


if __name__ == "__main__":
    unittest.main()
