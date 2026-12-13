"""Tests for app profiles: key specs, profile matching and menu merging.

Run with: python3 -m unittest discover -s tests
"""

import importlib.util
import json
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

BRIDGE = Path(__file__).resolve().parents[1] / "bin" / "omarchy-global-menu-bridge"

_loader = SourceFileLoader("global_menu_bridge_profiles", str(BRIDGE))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
bridge = importlib.util.module_from_spec(_spec)
_loader.exec_module(bridge)


def window(cls, tags=(), title="t"):
    return {"class": cls, "initialClass": cls, "title": title, "address": "0xabc", "pid": 0, "tags": list(tags)}


class KeySpecTests(unittest.TestCase):
    def test_letter_with_mods(self):
        self.assertEqual(bridge.parse_key_spec("Shift+Ctrl+t"), ("CTRL SHIFT", "T", "Ctrl+Shift+T"))

    def test_punctuation(self):
        self.assertEqual(bridge.parse_key_spec("Ctrl+="), ("CTRL", "equal", "Ctrl+="))
        self.assertEqual(bridge.parse_key_spec("Ctrl+-"), ("CTRL", "minus", "Ctrl+-"))
        self.assertEqual(bridge.parse_key_spec("Ctrl++"), ("CTRL", "plus", "Ctrl++"))

    def test_named_keys(self):
        self.assertEqual(bridge.parse_key_spec("Alt+Left"), ("ALT", "Left", "Alt+←"))
        self.assertEqual(bridge.parse_key_spec("Shift+PgUp"), ("SHIFT", "Prior", "Shift+PgUp"))
        self.assertEqual(bridge.parse_key_spec("f11"), ("", "F11", "F11"))
        self.assertEqual(bridge.parse_key_spec("Space"), ("", "space", "Space"))

    def test_invalid(self):
        self.assertIsNone(bridge.parse_key_spec(""))
        self.assertIsNone(bridge.parse_key_spec("Hyper+X"))
        self.assertIsNone(bridge.parse_key_spec(None))


class ProfileTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.builtin = root / "builtin"
        self.user = root / "user"
        self.builtin.mkdir()
        self.user.mkdir()
        self.patches = [
            mock.patch.object(bridge, "BUILTIN_PROFILE_DIR", self.builtin),
            mock.patch.object(bridge, "USER_PROFILE_DIR", self.user),
            mock.patch.object(bridge, "find_desktop_file", lambda app_id: None),
        ]
        for p in self.patches:
            p.start()
        bridge._profile_cache.update({"signature": None, "profiles": []})

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def write(self, directory, name, data):
        (directory / name).write_text(json.dumps(data))


class MatchTests(ProfileTestCase):
    def test_class_tag_and_order(self):
        self.write(self.builtin, "10-webapp.json", {"match": {"class": ["^chrome-.+__"]}, "menus": []})
        self.write(self.builtin, "20-browser.json", {"match": {"tag": ["chromium-based-browser"]}, "menus": []})
        web = bridge.match_app_profile(window("chrome-app.hey.com__-Default", ["chromium-based-browser*"]))
        self.assertEqual(web["name"], "10-webapp")
        chrome = bridge.match_app_profile(window("google-chrome", ["chromium-based-browser*"]))
        self.assertEqual(chrome["name"], "20-browser")
        self.assertIsNone(bridge.match_app_profile(window("other")))

    def test_user_profile_wins_and_replaces_same_name(self):
        self.write(self.builtin, "20-x.json", {"name": "builtin", "match": {"class": "^x$"}, "menus": []})
        self.write(self.user, "20-x.json", {"name": "user", "match": {"class": "^x$"}, "menus": []})
        self.assertEqual(bridge.match_app_profile(window("x"))["name"], "user")
        self.assertEqual(len(bridge.load_app_profiles()), 1)

    def test_title_narrows(self):
        self.write(self.builtin, "a.json", {"match": {"class": "^x$", "title": "Inbox"}, "menus": []})
        self.assertIsNone(bridge.match_app_profile(window("x", title="Settings")))
        self.assertIsNotNone(bridge.match_app_profile(window("x", title="Inbox — Mail")))

    def test_broken_files_are_skipped(self):
        (self.builtin / "bad.json").write_text("{nope")
        self.write(self.builtin, "nomatch.json", {"menus": []})
        self.assertEqual(bridge.load_app_profiles(), [])


class MenubarTests(ProfileTestCase):
    def labels(self, menubar):
        return [m["label"] for m in menubar]

    def test_no_profile_gives_generic_with_working_edit(self):
        bar = bridge.SnapshotBuilder(window("thing")).fallback_menubar()
        self.assertEqual(self.labels(bar)[1:], ["File", "Edit", "View", "Window", "Help"])
        edit = bar[2]["items"]
        copy = next(i for i in edit if i["label"] == "Copy")
        self.assertEqual(copy["action"], {"kind": "keys", "mods": "CTRL", "key": "C", "window": "0xabc"})
        self.assertEqual(copy["shortcut"], "Ctrl+C")

    def test_terminal_edit_uses_ctrl_shift(self):
        bar = bridge.SnapshotBuilder(window("term", ["terminal*"])).fallback_menubar()
        copy = next(i for i in bar[2]["items"] if i["label"] == "Copy")
        self.assertEqual(copy["action"]["mods"], "CTRL SHIFT")

    def test_replace_append_insert_hide(self):
        self.write(self.builtin, "p.json", {
            "match": {"class": "^app$"},
            "hide": ["Help"],
            "appMenu": [{"label": "Settings…", "keys": "Ctrl+,"}],
            "menus": [
                {"label": "File", "items": [{"label": "New Tab", "keys": "Ctrl+T"}, "-", "-", {"label": "Run", "exec": "echo {address}"}, "-"]},
                {"label": "Edit", "mode": "append", "items": [{"label": "Find…", "keys": "Ctrl+F"}]},
                {"label": "History", "items": [{"label": "Back", "keys": "Alt+Left"},
                                               {"label": "More", "items": [{"label": "Deep", "hypr": "x"}]}]},
            ],
        })
        bar = bridge.SnapshotBuilder(window("app")).fallback_menubar()
        self.assertEqual(self.labels(bar)[1:], ["File", "Edit", "View", "History", "Window"])
        file_items = bar[1]["items"]
        self.assertEqual([i["type"] for i in file_items], ["item", "separator", "item"])
        self.assertEqual(file_items[2]["action"]["command"], "echo 0xabc")
        self.assertEqual(bar[2]["items"][-1]["label"], "Find…")
        self.assertEqual(bar[2]["items"][-2]["type"], "separator")
        sub = bar[4]["items"][1]
        self.assertEqual(sub["type"], "menu")
        self.assertEqual(sub["items"][0]["label"], "Deep")
        self.assertIn("Settings…", [i["label"] for i in bar[0]["items"]])

    def test_item_ids_are_unique_and_mapped(self):
        self.write(self.builtin, "p.json", {"match": {"class": "^app$"}, "menus": [
            {"label": "Tab", "items": [{"label": "Go", "items": [{"label": f"T{i}", "keys": f"Ctrl+{i}"} for i in range(1, 4)]}]}]})
        snap = bridge.SnapshotBuilder(window("app")).build()
        mapping = bridge.load_item_map(snap)
        ids = []

        def walk(items):
            for it in items:
                ids.append(it["id"])
                walk(it.get("items", []))
        walk(snap["menubar"])
        self.assertEqual(len(ids), len(set(ids)))
        tab = next(m for m in snap["menubar"] if m["label"] == "Tab")
        leaf = tab["items"][0]["items"][2]
        self.assertEqual(mapping[leaf["id"]]["action"]["key"], "3")


class BuiltinProfilesTests(unittest.TestCase):
    def test_builtin_profiles_are_valid(self):
        directory = Path(__file__).resolve().parents[1] / "apps"
        files = sorted(directory.glob("*.json"))
        self.assertTrue(files)
        for path in files:
            data = json.loads(path.read_text())
            self.assertTrue(data.get("match"), path.name)

            def walk(items):
                for it in items:
                    if it == "-":
                        continue
                    if "items" in it:
                        walk(it["items"])
                    elif "keys" in it:
                        self.assertIsNotNone(bridge.parse_key_spec(it["keys"]), f"{path.name}: {it}")
            for menu in data["menus"]:
                walk(menu["items"])
            walk(data.get("appMenu", []))


if __name__ == "__main__":
    unittest.main()
