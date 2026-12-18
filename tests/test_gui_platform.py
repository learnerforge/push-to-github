import unittest

from urgithub_core.gui import _folder_open_command


class FolderOpenPlatformTests(unittest.TestCase):
    def test_windows_uses_native_shell_open(self):
        self.assertIsNone(_folder_open_command("C:/repo", "win32"))

    def test_macos_uses_open(self):
        self.assertEqual(_folder_open_command("/repo", "darwin"), ["open", "/repo"])

    def test_linux_uses_xdg_open(self):
        self.assertEqual(_folder_open_command("/repo", "linux"), ["xdg-open", "/repo"])


if __name__ == "__main__":
    unittest.main()
