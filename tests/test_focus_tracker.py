"""Unit tests for FocusTracker: which window the bar's menu belongs to.

Run with: python3 -m unittest discover -s tests
"""

import importlib.util
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

BRIDGE = Path(__file__).resolve().parents[1] / "bin" / "omarchy-global-menu-bridge"

_loader = SourceFileLoader("global_menu_focus_bridge", str(BRIDGE))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
bridge = importlib.util.module_from_spec(_spec)
_loader.exec_module(bridge)


def win(address, x, y, w=400, h=300, cls="app"):
    return {"address": address, "pid": int(address, 16), "class": cls,
            "at": [x, y], "size": [w, h]}


# Two windows side by side below a bar at y < 40.
A = win("0xa", 0, 40)
B = win("0xb", 400, 40)
SHELL = {"address": "0xf", "pid": 15, "class": "org.quickshell"}
ON_BAR = (450, 10)
IN_A = (100, 200)
IN_B = (500, 200)


class FakeHypr:
    def __init__(self, active, cursor, follow_mouse=1):
        self.active = active
        self.cursor = cursor
        self.follow_mouse = follow_mouse

    def tracker(self, committed):
        return bridge.FocusTracker(committed, settle=0.3,
                                   cursor=lambda: self.cursor,
                                   active=lambda: self.active,
                                   hover_focus=lambda: self.follow_mouse == 1)


class FocusTrackerTests(unittest.TestCase):
    def test_window_crossed_on_the_way_to_the_bar_never_takes_the_menu(self):
        hypr = FakeHypr(A, IN_A)
        t = hypr.tracker(A)
        # Cursor enters B: hover focus moves to B.
        hypr.active, hypr.cursor = B, IN_B
        self.assertIsNone(t.on_focus(B, 0.0))
        # 0.1 s later the cursor is on the bar; B keeps focus.
        hypr.cursor = ON_BAR
        for step in range(1, 30):
            self.assertIsNone(t.poll(0.1 * step))
        self.assertIs(t.committed, A)

    def test_hovered_window_takes_the_menu_once_the_cursor_settles(self):
        hypr = FakeHypr(B, IN_B)
        t = hypr.tracker(A)
        self.assertIsNone(t.on_focus(B, 0.0))
        self.assertIsNone(t.poll(0.1))
        self.assertIsNone(t.poll(0.2))
        self.assertEqual(t.poll(0.31), B)
        self.assertIs(t.committed, B)

    def test_parked_window_takes_the_menu_when_the_cursor_comes_back(self):
        hypr = FakeHypr(B, ON_BAR)
        t = hypr.tracker(A)
        self.assertIsNone(t.on_focus(SHELL, 0.0))  # menu popup opened
        self.assertIsNone(t.on_focus(B, 0.0))  # popup closed, cursor on bar
        self.assertIsNone(t.poll(1.0))
        hypr.cursor = IN_B  # no focus event: B already has focus
        self.assertIsNone(t.poll(2.0))
        self.assertEqual(t.poll(2.35), B)

    def test_focus_change_with_cursor_elsewhere_is_immediate(self):
        # Keyboard focus, or a dispatcher, with the cursor in another window.
        hypr = FakeHypr(B, IN_A)
        t = hypr.tracker(A)
        self.assertEqual(t.on_focus(B, 0.0), B)

    def test_focus_back_from_menu_popup_waits_even_with_cursor_on_bar(self):
        hypr = FakeHypr(SHELL, ON_BAR)
        t = hypr.tracker(A)
        self.assertIsNone(t.on_focus(SHELL, 0.0))
        hypr.active = B
        self.assertIsNone(t.on_focus(B, 0.5))
        self.assertIs(t.committed, A)

    def test_opened_or_closed_window_is_immediate(self):
        hypr = FakeHypr(B, IN_B)
        t = hypr.tracker(A)
        self.assertEqual(t.on_focus(B, 0.0, immediate=True), B)

    def test_no_window_switches_to_desktop_at_once(self):
        hypr = FakeHypr({}, IN_A)
        t = hypr.tracker(A)
        self.assertEqual(t.on_focus({}, 0.0), {})

    def test_clicked_desktop_keeps_the_menu_until_it_loses_focus(self):
        hypr = FakeHypr(A, IN_A, follow_mouse=2)
        t = hypr.tracker(A)
        self.assertEqual(t.on_desktop(True, 0.0), {})
        # A's title changes, and a menu popup opens and closes.
        self.assertIsNone(t.on_focus(A, 0.1))
        self.assertIsNone(t.on_focus(SHELL, 0.2))
        self.assertIsNone(t.on_focus(A, 0.3))
        self.assertEqual(t.committed, {})
        self.assertEqual(t.on_desktop(False, 0.4), A)

    def test_another_window_takes_the_menu_from_the_desktop(self):
        hypr = FakeHypr(A, IN_A, follow_mouse=2)
        t = hypr.tracker(A)
        t.on_desktop(True, 0.0)
        hypr.active = B
        self.assertEqual(t.on_focus(B, 0.1), B)
        self.assertIsNone(t.on_desktop(False, 0.2))
        self.assertIs(t.committed, B)

    def test_desktop_losing_focus_it_never_had_changes_nothing(self):
        hypr = FakeHypr(B, IN_B)
        t = hypr.tracker(A)
        self.assertIsNone(t.on_desktop(False, 0.0))
        self.assertIs(t.committed, A)

    def test_returning_to_the_committed_window_cancels_the_wait(self):
        hypr = FakeHypr(B, IN_B)
        t = hypr.tracker(A)
        t.on_focus(B, 0.0)
        hypr.active, hypr.cursor = A, IN_A
        self.assertIsNone(t.on_focus(A, 0.1))
        self.assertIsNone(t.candidate)
        self.assertIsNone(t.poll(1.0))

    def test_click_to_focus_switches_at_once(self):
        # With follow_mouse 0, 2 or 3 the cursor cannot focus a window by
        # itself, so a click that focuses the window under it needs no wait.
        for value in (0, 2, 3):
            hypr = FakeHypr(B, IN_B, follow_mouse=value)
            t = hypr.tracker(A)
            self.assertEqual(t.on_focus(B, 0.0), B)

    def test_cursor_in_window_uses_geometry(self):
        self.assertTrue(bridge.cursor_in_window(A, IN_A))
        self.assertFalse(bridge.cursor_in_window(A, IN_B))
        self.assertFalse(bridge.cursor_in_window(A, None))
        self.assertFalse(bridge.cursor_in_window({}, IN_A))


if __name__ == "__main__":
    unittest.main()
