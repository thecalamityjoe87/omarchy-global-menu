"""Tests for GNOME menus read from an app's bundled GtkBuilder files.

Run with: python3 -m unittest discover -s tests
"""

import importlib.util
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

BRIDGE = Path(__file__).resolve().parents[1] / "bin" / "omarchy-global-menu-bridge"

_loader = SourceFileLoader("global_menu_bridge_gnome", str(BRIDGE))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
bridge = importlib.util.module_from_spec(_spec)
_loader.exec_module(bridge)


def item(label, action, extra=""):
    return f'<item><attribute name="label">{label}</attribute><attribute name="action">{action}</attribute>{extra}</item>'


UI = f"""<interface>
<object class="GtkMenuButton"><property name="primary">true</property><property name="menu-model">stuff</property></object>
<object class="GtkPopoverMenu"><property name="menu-model">rows</property></object>
<object class="GtkShortcut"><property name="trigger">&lt;Control&gt;p</property><property name="action">action(doc.print)</property></object>
<object class="GtkShortcut"><property name="trigger">r</property><property name="action">action(doc.rotate)</property></object>
<menu id="stuff">
 <section>{item("_New Window", "app.new-window")}{item("_Export…", "win.export")}{item("_Print…", "doc.print")}{item("Rotate", "doc.rotate")}{item("Gone", "app.gone")}</section>
 <section>{item("Night Mode", "win.night-mode")}{item("List", "win.mode", '<attribute name="target">list</attribute>')}</section>
 <section>{item("_Preferences", "app.preferences")}{item("_Help", "app.help")}{item("_About X", "app.about")}</section>
</menu>
<menu id="rows">{item("Row thing", "app.about")}</menu>
<menu id="drive-menu">{item("Format", "win.format")}{item("Needs target", "win.mode")}</menu>
</interface>""".encode()


def actions():
    group = bridge.GnomeActions(0, [])
    group.bus = "org.example.X"
    group.paths = {"app": "/org/example/X", "win": "/org/example/X/window/1"}
    group.groups = {
        "app": {n: (True, "", None) for n in ("new-window", "preferences", "help", "about", "quit")},
        "win": {"export": (False, "", None), "night-mode": (True, "", True),
                "mode": (True, "s", "list"), "format": (True, "", None)},
    }
    return group


class GnomeMenuTests(unittest.TestCase):
    def build(self, group=None):
        win = {"class": "org.example.X", "address": "0xabc", "pid": 0}
        with mock.patch.object(bridge, "find_desktop_file", lambda app_id: None), \
                mock.patch.object(bridge, "match_app_profile", lambda win: None):
            builder = bridge.SnapshotBuilder(win)
        builder.app_exec = "x"
        menubar = builder.fallback_menubar()
        bridge.merge_gnome_menus(builder, menubar, bridge.parse_gnome_ui([("/x.ui", UI)]), group or actions())
        return {m["label"]: {i["label"]: i for i in m["items"] if i["type"] != "separator"} for m in menubar}

    def test_items_are_routed(self):
        menus = self.build()
        app = menus["org.example.X"]
        self.assertIn("Preferences", app)
        self.assertEqual(list(app)[-2:], ["Close Window", "Quit"])
        self.assertEqual(next(iter(menus["Help"])), "Help")
        self.assertIn("Night Mode", menus["View"])
        self.assertIn("Format", menus["Drive"])

    def test_only_triggerable_items(self):
        labels = {label for menu in self.build().values() for label in menu}
        self.assertFalse(labels & {"Rotate", "Gone", "Row thing", "Needs target"})

    def test_private_action_uses_shortcut(self):
        item = self.build()["File"]["Print…"]
        self.assertEqual((item["action"]["kind"], item["shortcut"]), ("keys", "Ctrl+P"))

    def test_states(self):
        menus = self.build()
        self.assertFalse(menus["File"]["Export…"]["enabled"])
        self.assertEqual(menus["View"]["Night Mode"]["checkState"], "check")
        radio = menus["File"]["List"]
        self.assertEqual((radio["checkState"], radio["action"]["target"]["type"]), ("radio", "s"))

    def test_generic_items_use_app_actions(self):
        menus = self.build()
        self.assertEqual(menus["File"]["New Window"]["action"]["action"], "new-window")
        self.assertEqual(menus["org.example.X"]["Quit"]["action"]["action"], "quit")

    def test_window_actions_dropped_without_window(self):
        group = actions()
        del group.groups["win"]
        menus = self.build(group)
        self.assertNotIn("Drive", menus)
        self.assertNotIn("Export…", menus["File"])

    def test_accels(self):
        self.assertEqual(bridge._accel_to_key_spec("<Control><Shift>g|F3"), "Ctrl+Shift+g")
        self.assertEqual(bridge._accel_to_key_spec("F9"), "F9")
        self.assertEqual(bridge._accel_to_key_spec("<Shift>a"), "")
        self.assertEqual(bridge._accel_to_key_spec(""), "")


if __name__ == "__main__":
    unittest.main()
