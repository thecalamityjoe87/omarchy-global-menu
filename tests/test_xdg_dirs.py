"""Unit tests for XDG application and user folder lookup.

Run with: python3 -m unittest discover -s tests
"""

import importlib.util
import os
import subprocess
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"

_loader = SourceFileLoader("global_menu_xdg_bridge", str(BIN / "omarchy-global-menu-bridge"))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
bridge = importlib.util.module_from_spec(_spec)
_loader.exec_module(bridge)


class XdgDirsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        (self.home / ".config").mkdir()
        env = patch.dict(os.environ, {"HOME": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_DATA_DIRS"):
            os.environ.pop(name, None)

    def user_dirs(self, text):
        (self.home / ".config/user-dirs.dirs").write_text(text)

    def test_application_dirs_order(self):
        os.environ["XDG_DATA_HOME"] = "/data"
        os.environ["XDG_DATA_DIRS"] = "/nix/share:relative::/usr/share/"
        dirs = bridge.application_dirs()
        self.assertEqual(dirs[:3], [Path("/data/applications"),
                                    Path("/nix/share/applications"),
                                    Path("/usr/share/applications")])
        self.assertEqual(len(dirs), len(set(dirs)))
        self.assertTrue(all(d.is_absolute() for d in dirs))

    def test_application_dirs_without_environment(self):
        dirs = bridge.application_dirs()
        self.assertEqual(dirs[0], self.home / ".local/share/applications")
        self.assertIn(Path("/usr/share/applications"), dirs)

    def test_user_dir(self):
        self.user_dirs('# XDG_MUSIC_DIR="/no"\n'
                       'XDG_DOCUMENTS_DIR="$HOME/Dokumente"\n'
                       'XDG_VIDEOS_DIR="/mnt/My \\"Videos\\""\n'
                       'XDG_DESKTOP_DIR="$HOME/"\n')
        self.assertEqual(bridge.user_dir("DOCUMENTS", "Documents"), self.home / "Dokumente")
        self.assertEqual(bridge.user_dir("VIDEOS", "Videos"), Path('/mnt/My "Videos"'))
        self.assertEqual(bridge.user_dir("DESKTOP", "Desktop"), self.home / "Desktop")
        self.assertEqual(bridge.user_dir("MUSIC", "Music"), self.home / "Music")

    def new_folder(self):
        subprocess.run([str(BIN / "omarchy-global-menu-desktop"), "new-folder"], check=True)

    def test_desktop_script_uses_configured_folder(self):
        self.user_dirs('XDG_DESKTOP_DIR="$HOME/Schreibtisch"\n')
        self.new_folder()
        self.assertTrue((self.home / "Schreibtisch/New Folder").is_dir())
        self.assertFalse((self.home / "Desktop").exists())

    def test_desktop_script_never_uses_home(self):
        self.user_dirs('XDG_DESKTOP_DIR="$HOME/"\n')
        self.new_folder()
        self.assertTrue((self.home / "Desktop/New Folder").is_dir())
        self.assertFalse((self.home / "New Folder").exists())


if __name__ == "__main__":
    unittest.main()
