import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from urgithub_core.config import Config, ConfigLoadError
from urgithub_core.paths import Paths
from urgithub_core.registry import Registry, RegistryLoadError


class PersistenceRecoveryTests(unittest.TestCase):
    def test_corrupt_config_is_backed_up_and_cannot_be_saved_over(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base = root / "base"
            config_path = Paths(base).config
            config_path.parent.mkdir(parents=True)
            original = "{ invalid json"
            config_path.write_text(original, encoding="utf-8")
            locator = root / "base.txt"
            locator.write_text(str(base), encoding="utf-8")

            with patch("urgithub_core.config.LOCATOR_FILE", locator):
                cfg = Config.load()
                self.assertTrue(cfg.load_error)
                with self.assertRaises(ConfigLoadError):
                    cfg.get("registered")
                with self.assertRaises(ConfigLoadError):
                    cfg.save()

            self.assertEqual(config_path.read_text(encoding="utf-8"), original)
            backups = list(config_path.parent.glob("config.json.corrupt-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), original)

    def test_legacy_shutdown_quick_push_setting_is_migrated_off(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base = root / "base"
            config_path = Paths(base).config
            config_path.parent.mkdir(parents=True)
            config_path.write_text(
                json.dumps({"registered": True, "shutdown": {"quick_push": True}}),
                encoding="utf-8",
            )
            locator = root / "base.txt"
            locator.write_text(str(base), encoding="utf-8")

            with patch("urgithub_core.config.LOCATOR_FILE", locator):
                cfg = Config.load()

            self.assertFalse(cfg.get("shutdown")["quick_push"])
            self.assertFalse(cfg.get("shutdown")["enabled"])
            self.assertFalse(cfg.get("triggers")["shutdown"])
            self.assertTrue(cfg.registered)

    def test_non_object_config_is_not_treated_as_defaults(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base = root / "base"
            config_path = Paths(base).config
            config_path.parent.mkdir(parents=True)
            config_path.write_text("[]", encoding="utf-8")
            locator = root / "base.txt"
            locator.write_text(str(base), encoding="utf-8")

            with patch("urgithub_core.config.LOCATOR_FILE", locator):
                cfg = Config.load()
            self.assertTrue(cfg.load_error)
            self.assertEqual(config_path.read_text(encoding="utf-8"), "[]")

    def test_corrupt_registry_is_preserved_and_mutations_are_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "registry.json"
            original = "{ broken"
            path.write_text(original, encoding="utf-8")
            registry = Registry(path).load()

            self.assertTrue(registry.load_error)
            with self.assertRaises(RegistryLoadError):
                _ = registry.data
            with self.assertRaises(RegistryLoadError):
                registry.save()

            self.assertEqual(path.read_text(encoding="utf-8"), original)
            backups = list(path.parent.glob("registry.json.corrupt-*"))
            self.assertEqual(len(backups), 1)

    def test_oversized_config_is_backed_up_and_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base = root / "base"
            config_path = Paths(base).config
            config_path.parent.mkdir(parents=True)
            original = "x" * 65
            config_path.write_text(original, encoding="utf-8")
            locator = root / "base.txt"
            locator.write_text(str(base), encoding="utf-8")

            with patch("urgithub_core.config.LOCATOR_FILE", locator), \
                 patch("urgithub_core.config.MAX_CONFIG_BYTES", 64):
                cfg = Config.load()
                self.assertTrue(cfg.load_error)

            self.assertEqual(config_path.read_text(encoding="utf-8"), original)
            self.assertEqual(len(list(config_path.parent.glob("config.json.corrupt-*"))), 1)

    def test_oversized_registry_is_backed_up_and_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "registry.json"
            original = "x" * 65
            path.write_text(original, encoding="utf-8")
            with patch("urgithub_core.registry.MAX_REGISTRY_BYTES", 64):
                registry = Registry(path).load()
                self.assertTrue(registry.load_error)
                with self.assertRaises(RegistryLoadError):
                    registry.save()
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertEqual(len(list(path.parent.glob("registry.json.corrupt-*"))), 1)

    def test_oversized_registry_write_is_rejected_before_replace(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "registry.json"
            with patch("urgithub_core.registry.MAX_REGISTRY_BYTES", 64):
                registry = Registry(path).load()
                registry.set("payload", "x" * 100)
                with self.assertRaises(ValueError):
                    registry.save()
            self.assertFalse(path.exists())

    def test_valid_registry_round_trips_atomically(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "registry.json"
            registry = Registry(path).load()
            registry.set("sample", {"path": "/tmp/sample", "status": "active"})
            registry.save()
            loaded = Registry(path).load()
            self.assertEqual(loaded.get("sample")["status"], "active")


if __name__ == "__main__":
    unittest.main()
