"""Tests for the generic menu sources: tray menus, playback, command buttons.

Run with: python3 -m unittest discover -s tests
"""

import importlib.util
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

BRIDGE = Path(__file__).resolve().parents[1] / "bin" / "omarchy-global-menu-bridge"

_loader = SourceFileLoader("global_menu_bridge_generic", str(BRIDGE))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
bridge = importlib.util.module_from_spec(_spec)
_loader.exec_module(bridge)


def make(app_id="x"):
    with mock.patch.object(bridge, "find_desktop_file", lambda app_id: None), \
            mock.patch.object(bridge, "match_app_profile", lambda win: None):
        builder = bridge.SnapshotBuilder({"class": app_id, "address": "0xabc", "pid": 7})
    menubar = builder.fallback_menubar()
    return builder, menubar, bridge.MenuMerger(builder, menubar)


def labels(menubar, title):
    return [i["label"] for m in menubar if m["label"] == title for i in m["items"] if i["type"] != "separator"]


class ClassifyTests(unittest.TestCase):
    def route(self, *args, **kwargs):
        entry = bridge.classify_button(*args, **kwargs)
        return entry and entry[0]

    def test_known_commands(self):
        for name, route in (("Settings", "app"), ("About X", "app"), ("Save As…", "file"), ("New chat", "file"),
                            ("Undo", "edit"), ("Toggle sidebar", "view"), ("Show as columns", "view"), ("Back", "go")):
            self.assertEqual(self.route(name), route, name)

    def test_content_is_left_out(self):
        for name in ("Mum", "Documents", "Portfolio Verified Manage files", "Settings for Bob", "Open Bob's letter",
                     "Reset settings", "Delete", "Close", "Cancel", "Sign in", "", "3"):
            self.assertIsNone(self.route(name), name)

    def test_declared_shortcut_is_evidence(self):
        self.assertEqual(bridge.classify_button("Paintbrush\nShortcut key: B\n\nLeft click", content=True),
                         ("tools", "Paintbrush", "B"))
        self.assertEqual(bridge.classify_button("", "Save\nShortcut key: Ctrl+S"), ("file", "Save", "Ctrl+S"))
        self.assertEqual(bridge.classify_button("Bold (Ctrl+B)"), ("tools", "Bold", "Ctrl+B"))
        self.assertIsNone(bridge.classify_button("Discard", binding="Alt+D"))

    def test_toolbar_is_evidence(self):
        self.assertEqual(self.route("Crop", toolbar=True), "tools")
        self.assertIsNone(self.route("Crop"))

    def test_commands_inside_content_need_a_shortcut(self):
        self.assertIsNone(self.route("Open", content=True))


class MergeTests(unittest.TestCase):
    def test_buttons_do_not_repeat_menu_items(self):
        builder, menubar, merger = make()
        button = {"shortcut": "", "enabled": True, "check": "none"}
        found = [{**button, "route": "edit", "label": "Undo"}, {**button, "route": "app", "label": "About"},
                 {**button, "route": "app", "label": "Settings"}, {**button, "route": "go", "label": "Back"}]
        with mock.patch.object(bridge, "scan_buttons", lambda pid, web: found), \
                mock.patch.dict(bridge._scan_cache, clear=True):
            bridge.add_command_buttons(builder, merger)
        self.assertEqual(labels(menubar, "Edit").count("Undo"), 1)
        self.assertEqual(labels(menubar, "x"), ["Settings", "About", "Close Window", "Quit"])
        self.assertEqual(labels(menubar, "Go"), ["Back"])
        self.assertGreater(builder.rescan_at, 0)

    def test_browsers_are_not_scanned(self):
        for app_id in ("google-chrome", "chrome-discord.com__-Default", "firefox"):
            builder, _, merger = make(app_id)
            with mock.patch.object(bridge, "scan_buttons", side_effect=AssertionError):
                bridge.add_command_buttons(builder, merger)

    def tray(self, entries):
        builder, menubar, merger = make()
        items = [{"id": "dbm.1", "label": label, "type": "item", "enabled": True, "icon": "", "checkState": "none",
                  "shortcut": "", "action": {"kind": "dbusmenu-event", "id": n}} for n, label in enumerate(entries)]
        with mock.patch.object(bridge, "find_tray_menus", lambda pid: [(":1.5", "/Menu")]), \
                mock.patch.object(bridge.DbusMenuExtractor, "build_at", lambda self, name, path, flat: items):
            bridge.add_tray_menu(builder, merger)
        return menubar

    def test_tray_menu(self):
        menubar = self.tray(["Lock", "Quit"])
        self.assertEqual(labels(menubar, "x"), ["Lock", "Close Window", "Quit"])
        self.assertEqual(menubar[0]["items"][-1]["action"], {"kind": "dbusmenu-event", "id": 1})

    def test_long_tray_menu_is_a_submenu(self):
        menubar = self.tray([f"Item {n}" for n in range(12)])
        self.assertEqual(labels(menubar, "x"), ["Tray Menu", "Close Window", "Quit"])

    def test_item_ids_are_unique(self):
        menubar = self.tray(["One", "Two", "Three"])
        ids = [i["id"] for m in menubar for i in m["items"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_playback(self):
        builder, menubar, merger = make()
        props = {"PlaybackStatus": "Playing", "Shuffle": True, "LoopStatus": "Track", "CanGoNext": False}

        def call(name, path, interface, method, *args, **kwargs):
            return (["org.mpris.MediaPlayer2.x"],) if method == "ListNames" else (props,)

        with mock.patch.object(bridge, "_bus_call", call), mock.patch.object(bridge, "_bus_name_pid", lambda n: 7):
            self.assertTrue(bridge.add_playback(builder, merger))
        items = {i["label"]: i for m in menubar if m["label"] == "Playback" for i in m["items"]}
        self.assertFalse(items["Next"]["enabled"])
        self.assertEqual(items["Shuffle"]["action"]["value"], False)
        self.assertEqual([i["checkState"] for i in items["Repeat"]["items"]], ["none", "none", "radio"])
        self.assertIn("Pause", items)


if __name__ == "__main__":
    unittest.main()
