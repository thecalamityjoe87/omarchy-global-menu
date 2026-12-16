# Global Menu

A macOS-style application menu bar for Omarchy. The bar shows the focused
window's own menu (File / Edit / View / …) and lets you trigger its items
with the mouse. With no window focused it shows a **Desktop** menu that works
like Files open on your desktop folder (`~/Desktop`, or the one set in
`~/.config/user-dirs.dirs`), and the white Omarchy logo opens the Omarchy
menu.

Forked from [primo.global-menu](https://github.com/PrimoGameStudio/primo.global-menu)
by PrimoGameStudio, and released under the same MIT license.

![screenshot](screenshot.jpg)

## Layout

```
BarWidget.qml        bar slot: renders the menu strip, owns the open popup
MenuList.qml         one vertical menu; self-nesting for submenus
GlobalMenuData.qml   watches the bridge snapshot (active.json)
apps/*.json          app profiles: menus for apps that export none
bin/omarchy-global-menu-bridge
                     the daemon: extracts the focused app's menu and
                     publishes it as JSON
systemd/omarchy-global-menu.service
                     user unit that runs the daemon
```

The daemon writes `~/.local/state/omarchy/global-menu/active.json`; the bar
widget `FileView`-watches that file and renders whatever it contains.

## Installation

```bash
omarchy plugin add https://github.com/thecalamityjoe87/global-menu.git --enable
```

The daemon has to run for the widget to show anything:

```bash
ln -sfn ~/.config/omarchy/plugins/thecalamityjoe87.global-menu/systemd/omarchy-global-menu.service \
        ~/.config/systemd/user/omarchy-global-menu.service
ln -sfn ~/.config/omarchy/plugins/thecalamityjoe87.global-menu/bin/omarchy-global-menu-bridge \
        ~/.local/bin/omarchy-global-menu-bridge
systemctl --user daemon-reload
systemctl --user enable --now omarchy-global-menu.service
```

The `~/.local/bin` symlink is only for calling the CLI by hand; the widget
resolves the bridge relative to the plugin directory.

## Which window the menu follows

The bar shows the menu of the window you are working in, which is normally the
focused window. Hyprland's `input:follow_mouse` setting decides what "focused"
means, and Omarchy's default, `1`, focuses any window the cursor enters. On
the way from a window up to the bar, the cursor crosses other windows and
focuses each of them in turn. If the menu simply followed focus, it would end
up showing the last window crossed, and its actions would go to that window.

### What the plugin does

The daemon reads `input:follow_mouse` from Hyprland. When it is anything but
`1`, the cursor cannot move focus by itself, so the menu follows every focus
change at once, with no delay. When it is `1`, the daemon tells apart the
focus changes the cursor caused from all others:

| Focus moved because…                                    | The menu switches                   |
| ------------------------------------------------------- | ----------------------------------- |
| the cursor entered a window                             | after the cursor stays there 0.35 s |
| the cursor only passed through a window to the bar      | never                               |
| the cursor returns to that window later                 | after it stays there 0.35 s         |
| of the keyboard (a binding, Alt+Tab) or a dispatcher    | at once                             |
| a window opened or closed                               | at once                             |
| a workspace was picked on the bar                       | at once                             |
| no window is left on the workspace                      | at once, to the Desktop menu        |
| a menu popup closed and focus fell back to a window     | only once the cursor settles in it  |

Clicking the desktop switches to the **Desktop** menu at once, even with windows
open, when the [Desktop Icons](https://github.com/thecalamityjoe87/omarchy-desktop-icons)
plugin 1.4.2 or later is running. The menu goes back when a window takes focus.

"Caused by the cursor" means the cursor is inside the newly focused window
when focus moves. Keyboard focus bindings warp the cursor into the window
they focus, so with hover focus on, they take the 0.35 s path too.

Menu actions always go to the window the menu belongs to, even when Hyprland
has focused another one meanwhile. Shortcut items send their keys to that
window, and the window items (**Toggle Floating**, **Toggle Fullscreen**,
**Move**, **Send to Scratchpad**) focus it before acting.

The bar can therefore show one window's menu while another has keyboard
focus: you moved the cursor to the bar across a window, and that window holds
focus until you click or move back. Typing then goes to the focused window,
not the one in the bar. With click-to-focus, below, this cannot happen.

The 0.35 s delay is `FocusTracker.SETTLE_SEC` in
`bin/omarchy-global-menu-bridge`.

### Recommended: click to focus

The plugin works with any `follow_mouse` value, but menus behave most like
macOS when focus only moves on a click. Add to `~/.config/hypr/input.lua`,
inside the `input = { … }` table:

```lua
hl.config({
  input = {
    follow_mouse = 2,
  },
})
```

Hyprland reloads the file on save; check with `hyprctl configerrors` and
`hyprctl getoption input:follow_mouse`. The values:

| `follow_mouse` | Behaviour                                                                    |
| -------------- | ---------------------------------------------------------------------------- |
| `0`            | moving the cursor never changes focus                                        |
| `1`            | hovering a window focuses it (Omarchy's default)                             |
| `2`            | clicking focuses; scrolling and hovering reach the window under the cursor   |
| `3`            | keyboard and mouse focus are fully separate; clicking does not focus either  |

Use `2`. With it, the menu switches only when you click a window, use a focus
binding, or open or close a window, and it switches at once: the daemon sees
that hover focus is off and skips the 0.35 s wait. Passing over windows on
the way to the bar changes nothing. The daemon re-reads the setting every
couple of seconds, so changing it needs no restart.

## Where menus come from

The daemon walks a cascade for the focused window and uses the first hit:

| source          | mechanism                                        |
| --------------- | ------------------------------------------------ |
| `org.gtk.Menus` | GTK3's exported menubar model                    |
| `dbusmenu`      | `com.canonical.dbusmenu` (KDE/Electron apps, and Qt apps when the registrar is opted in) |
| `at-spi`        | the accessibility tree (Qt, GTK4, Electron)      |
| `harvest`       | title-bar popovers, opened to be read (opt-in)   |
| `gnome-resources` | GTK4/GNOME apps' bundled menus, merged into the fallback |
| `desktop-fallback` | `.desktop` actions + window operations        |

`desktop-fallback` is the generic App/File/Edit/View/Window/Help menu. Seeing
it for an app that *does* have a menu bar means the extraction failed.

A `dbusmenu` root is only accepted as a menubar when most of its entries are
submenus. Some apps export a flat menu at `/MenuBar` — OBS publishes its tray
menu there — and rendering that as a menubar would show `Hide`, `Start
Streaming` and `Exit` as if they were File and Edit.

## GNOME menus

GTK4 and libadwaita apps don't export their menus, but they ship them in their
own resources and still export their actions over D-Bus. The daemon reads the
menus from the running app's executable and `.gresource` files (flatpaks
included) and merges them into the fallback menu, or into the app's profile if
it has one:

- Items of the app's main (☰) menu are spread over the app, **File**, **Edit**,
  **View** and **Help** menus. Other menus, such as **Drive** and **Volume** in
  Disks, get their own entry. Context menus are left out.
- Only items that can be triggered are shown: those with an exported `app.*` or
  `win.*` action, and those of private actions (`doc.*`, …) for which the app
  declares a keyboard shortcut.
- **Quit** asks the app to quit instead of killing it, when it exports `quit`.
- Enabled states and checkmarks follow the app live.

Limits: menus an app builds in code are not found; `win.*` items are left out
while the app has more than one window, because nothing tells which D-Bus
window object is which Hyprland window; and flatpak menus may stay in English.

## Generic additions

An app that ends up with the fallback menu, with or without a profile or GNOME
menus, also gets whatever these sources find. They know nothing about specific
apps, and only add items the menu doesn't have yet.

| source | adds | where |
| ------ | ---- | ----- |
| tray icon (StatusNotifierItem) | the app's tray menu; its Quit replaces the fallback's, which kills the process | app menu, as a **Tray Menu** submenu when longer than 8 items |
| media player (MPRIS) | Play/Pause, Next, Previous, Shuffle, Repeat | **Playback** |
| buttons in the window (AT-SPI) | Settings, About, New, Save, Back, Zoom, … | the matching menu, or **Tools** |

The accessibility tree can't tell a command from content: folders, songs and
chats are buttons too. A button is therefore only used when it has a well-known
(English) command name, declares a keyboard shortcut, or sits in a native
toolbar, and not when its name occurs more than once. Choosing the item presses
the button, so it works only while the button is on screen.

Electron apps are searched as well, browsers are not. An Electron app builds its
accessibility tree once something reads it, which costs it a little extra work.
To turn the button search off:

```json
// ~/.config/omarchy/global-menu.json
{ "commandButtons": false }
```

Apps that expose nothing on any of these, such as Spotify's window, need a
profile for the rest.

## App profiles

Apps that export no menu — browsers, web apps, terminals, Electron apps and
some GTK4 apps — would otherwise all get the same generic `desktop-fallback` menu. An
*app profile* gives such an app its own menus. Most items send one of the app's
keyboard shortcuts to the window the menu belongs to, so **History › Back** in
Chrome sends `Alt+Left` to that Chrome window. This works even though the bar
has focus, because Hyprland sends the keys to that window directly.

Built-in profiles live in `apps/`:

| file | apps | adds |
| ---- | ---- | ---- |
| `10-chromium-webapp.json` | Omarchy web apps (`chrome-<site>__…`) | Print, Find, Reload, Zoom, Back/Forward |
| `20-chromium.json` | Chrome, Chromium, Brave, Edge, Vivaldi | File, Find, View + Developer, History, Bookmarks, Tab |
| `20-firefox.json` | Firefox, LibreWolf, Zen, Floorp | the same, with Firefox's shortcuts |
| `30-foot.json` | foot (and the Omarchy agent window) | Copy/Paste, scrollback search, URL mode, zoom, Shell |
| `35-kitty.json`, `35-alacritty.json` | kitty, Alacritty | their own copy/paste, search and zoom keys |
| `39-terminal.json` | any window tagged `terminal` | Copy/Paste, zoom, Shell |
| `40-papers.json`, `40-pinta.json`, `40-mpv.json`, `40-obsidian.json`, `40-zapfast.json`, `40-spotify.json` | those apps | their main commands |

Apps with no profile still get a working generic **Edit** menu (Undo, Redo,
Cut, Copy, Paste, Select All), sent as the usual `Ctrl` shortcuts, or as
`Ctrl+Shift+C/V` for terminals.

Profiles only change the fallback menu. Apps whose real menu is extracted
keep it, unless the profile sets `"skipExtraction": true`.

### Writing a profile

Put a JSON file in `~/.config/omarchy/global-menu/apps/`. User profiles are
tried before the built-in ones, each set in filename order, and the first match
wins. A user file with the same name as a built-in one replaces it. Edits apply
the next time the window is focused, without restarting the daemon.

```json
{
  "name": "Discord",
  "match": { "class": "^chrome-discord\\.com__" },
  "hide": ["Help"],
  "appMenu": [ { "label": "Settings…", "keys": "Ctrl+," } ],
  "menus": [
    { "label": "Go", "items": [
      { "label": "Quick Switcher…", "keys": "Ctrl+K" },
      "-",
      { "label": "Previous Channel", "keys": "Alt+Up" },
      { "label": "Next Channel", "keys": "Alt+Down" }
    ]},
    { "label": "Edit", "mode": "append", "items": [
      { "label": "Mark Server Read", "keys": "Shift+Escape" }
    ]}
  ]
}
```

- `match` takes `class` (regexes, case-insensitive, tested against the class
  and initial class), `tag` (Hyprland window tags, such as `terminal`) and
  optionally `title` (regexes that must also match). Each can be a string or a
  list.
- A menu whose label matches a generic one (`File`, `Edit`, `View`, `Window`,
  `Help`) replaces it, or adds to it with `"mode": "append"` or `"prepend"`.
  Other menus go before `Window`. `hide` drops generic menus.
- An item has a `label` and one of:
  - `keys`: a shortcut such as `Ctrl+Shift+T`, `Alt+Left`, `Ctrl+=`, `F11`,
    `Space` or `PgUp`. Any xkb keysym name works as the key. Write shifted
    characters as their unshifted key plus `Shift` (`Shift+,` for `<`).
  - `exec`: a shell command.
  - `hypr`: a Hyprland Lua dispatcher expression.

  In `exec` and `hypr`, `{address}` is replaced with the window's address.
  Add `items` instead to make a submenu, and `shortcut` to override the hint
  shown on the right. `"-"` is a separator.
- `appMenu` items go into the app-name menu, after the `.desktop` actions.

The snapshot in `active.json` names the profile it used under `"profile"`.

## The AppMenu.Registrar

By default the daemon does **not** own `com.canonical.AppMenu.Registrar`. The
name is session-global, and Qt apps react to it by exporting their menu over
`com.canonical.dbusmenu` and hiding their own menubar. Whether an app's menubar
disappears is a decision for its developers and users, not this plugin, so the
bridge leaves the name alone and reads what apps expose through AT-SPI instead.
Qt apps such as OBS Studio and VLC therefore keep their native menus; the bar
shows their live menu via AT-SPI where one is exposed.

A few apps only export a DBusMenu when a registrar is listening:

- **Qt6/KDE** registers its window menu with a registrar, or with Plasma's
  `kded` appmenu module, and exports nothing when neither is present.
- **LibreOffice** (GTK3 VCL) is a registrar client, and hides its own menubar
  once a registrar answers.

If you deliberately want those menus moved into the bar, opt in:

```json
// ~/.config/omarchy/global-menu.json
{ "serveAppMenuRegistrar": true }
```

Restart the daemon for the change to take effect. Qt apps started afterwards
hide their native menubars and the bridge serves their menus from the
registrar. On a Plasma session the registrar is Plasma's; if another registrar
already owns the name, the daemon logs that and carries on unchanged — it never
displaces one.

LibreOffice's `gtk-shell-shows-menubar=1` in `~/.config/gtk-3.0/settings.ini`
is a separate, user-controlled choice; the plugin never sets it:

```ini
# ~/.config/gtk-3.0/settings.ini
[Settings]
gtk-shell-shows-menubar=1
```

## Harvesting title-bar menus

Some apps never expose a `MENU_BAR` accessible. Their menubar is a row of
title-bar buttons, and a dropdown exists only while its button is open: the
accessibility tree has nothing to read at rest. Zed is one of these.

Set `harvestMenus` to have the daemon open each title-bar entry, read the
popup, close it again, and publish what it found:

```json
// ~/.config/omarchy/global-menu.json
{ "harvestMenus": true }
```

It is off by default because those popups flash on screen while the snapshot
is built. Results are memoised per window title, so a focus change does not
re-flash them.

The strip is found by shape, not by app: a container whose accessible name
says "title" (never one saying "status", which holds toggle buttons), with at
least three sibling buttons. The first entry is treated as the application
menu, and the menubar ends at the first button that opens nothing.

Apps that need it also need accessibility switched on inside the app itself.
Zed only builds an accessible tree when the experimental adapter is enabled:

```bash
ZED_EXPERIMENTAL_A11Y=1 zeditor
```

## Live menu updates

Every snapshot is normalized to put a `|` top-level item between the app menu
and the rest of the strip (`App Name | File Edit …`). Extraction paths that
don't produce an app menu of their own (GTK, DBusMenu, AT-SPI and harvested
menus) get one synthesized from the app's desktop entry, so the separator always
lands after the app name rather than between `File` and `Edit`. Apps that already
ship both an app menu and a native `|` item (Devpad) are left as-is. The strip
therefore looks consistent regardless of the extraction source.

The bridge refreshes the focused app's menu when that menu changes, not just
on focus changes:

- GTK3 (`org.gtk.Menus`) and dbusmenu apps emit D-Bus change signals, which the
  daemon subscribes to directly.
- Apps that expose their menus only through AT-SPI — Qt Quick apps such as
  Devpad, GTK4 and Electron — are watched through AT-SPI `children-changed`,
  name and state events. Events are filtered to the focused window's process
  and debounced. A rebuild is published only when the menu content really
  changed, so a checkmark toggle or a growing "Recent Files" submenu updates
  the bar immediately without rewriting the snapshot for unrelated a11y
  traffic.

For apps that emit no usable change signal at all, periodic re-extraction can
be enabled with:

```json
// ~/.config/omarchy/global-menu.json
{ "pollIntervalSec": 5 }
```

`0` (the default) leaves refresh purely event-driven.

## Overflow

The strip stops short of the bar's center sections (the clock), leaving room
for any widgets after it in the left section. Menus that don't fit move into a
trailing `»` menu, where each one opens as a submenu. The room is checked again
whenever the menu changes and once a second, so the strip follows the clock
and other center widgets as their width changes.

## Shortcut hints

When a menu item carries a keyboard accelerator, the bar shows it dimmed in a
right-hand column of the menu, macOS-style (`Save…` … `Ctrl+Shift+S`). Hints
are taken from three sources, whichever the extraction path exposes:

- accelerator text after a tab in the item's label (`Open\tCtrl+O`) — GTK3,
  AT-SPI and harvested menus;
- the dbusmenu `shortcut` property, e.g. `["<Control>o"]` or
  `["Ctrl", "+", "O"]`;
- an AT-SPI action's key binding.

Single-key GTK spellings are normalized to the same form on Linux: `<Primary>`
and `<Control>` become `Ctrl`, modifiers are ordered `Ctrl+Alt+Shift+Super`,
and the key is capitalized (`<Primary><Shift>s` → `Ctrl+Shift+S`). Hints with
more than one key — compound keys like `Ctrl+Page Down` or sequences like
`Ctrl+K, Ctrl+C` — are shown verbatim so no part of them is lost. Underscore
mnemonics (`_File`) are access keys rather than full shortcuts and are not
shown as hints.

Hints are informational only. The open menu holds a focus grab, so pressing
the displayed combination does not activate the item while the menu is open;
dismiss the menu first, or click the item.

They are on by default. To hide them, set this in the widget's `shell.json`
entry (alongside `tintMonochromeIcons`):

```json
// ~/.config/omarchy/shell.json — under bar.layout.<section>
{ "id": "thecalamityjoe87.global-menu", "showShortcuts": false }
```

## Icon tinting

Monochrome icons can be recolored with the active Omarchy theme accent. It is
off by default; enable it in the widget's `shell.json` entry:

```json
// ~/.config/omarchy/shell.json — under bar.layout.<section>
{ "id": "thecalamityjoe87.global-menu", "tintMonochromeIcons": true }
```

The bar's app icon is tinted per pixel: desaturated (white/grey) parts follow
the accent, while colored parts keep their own palette. This works for any
source — a themed name, an absolute path to a single-color SVG, or a PNG — with
no reliance on the icon's name. Menu item icons still use the freedesktop
`-symbolic` convention, and the Nerd Font glyph fallback is tinted directly.

The accent follows theme changes live, so tinted icons restyle without a shell
restart.

## Redundant separators

Toolkits collapse redundant separators when they lay out a native menu: a
separator that directly follows another one gets no geometry, so the app
shows a single line. The accessibility tree still lists both actions, and
the bar draws one row per action — which would show a double gap the app
itself never renders.

The bridge therefore drops any separator that directly follows another one
(`normalize_menus()`), applied to every extraction path. Two things produce
them: an app that adds a separator twice, and an app that hides an action
that sat between two separators (Qt drops hidden actions from the tree but
keeps the separators).

## Accessibility is required

at-spi2-core 2.62 (shipped with the October 2026 update) removed
`org.a11y.Status.ScreenReaderEnabled` and re-purposed `IsEnabled` to mean
"some client registered for AT-SPI events". Qt reads that flag to decide
whether to activate its AT-SPI bridge:

```cpp
enabled = QT_LINUX_ACCESSIBILITY_ALWAYS_ON
          || status.ScreenReaderEnabled || status.IsEnabled
```

With no registered listener, Qt apps export an empty accessible tree, so the
daemon finds no menubar and falls back to `desktop-fallback`.

The daemon therefore registers itself as an AT-SPI event listener on the
accessibility bus at startup (and re-registers every few seconds, and after an
a11y bus restart). That keeps `IsEnabled` true for the whole session, which
turns the AT-SPI bridge on in every app.

`~/.config/environment.d/99-a11y-always-on.conf` sets
`QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` as a second line of defence: it forces
the bridge on even while the daemon is not running.

## Manual use

```bash
omarchy-global-menu-bridge --once      # write one snapshot and exit
omarchy-global-menu-bridge --debug     # verbose logging
omarchy-global-menu-bridge activate --action-json '{"kind":"exec","command":"true"}'
```

## Known limitations

- Apps that were already running when accessibility was enabled keep an empty
  accessible tree until they are restarted.
- Applications without a menu bar of their own (terminals, browsers) show
  the `desktop-fallback` menu, shaped by their app profile if one matches.
  Profile items are shortcuts, so they have no checkmarks or live state.
- GTK4/libadwaita apps (Nautilus, Papers, Pinta) have no menubar at all, only
  a hamburger popover. They show `desktop-fallback`; harvesting the popover
  would present an application menu as if it were File/Edit/View.
- Electron apps that hide their menu in the frame (GitHub Desktop, Obsidian,
  LocalSend) export nothing over any of these protocols.
- Harvesting needs the app's own accessible tree to be switched on, and on a
  freshly opened window some menubar entries open no popup at all — Zed's
  `Run`, `Window` and `Help` behave that way until the window has a project
  open. The harvest ends the menubar at that point rather than inventing
  entries.
- If `serveAppMenuRegistrar` is enabled, apps that registered with it keep a
  menu only as long as the daemon runs. It restarts on failure, and it never
  takes the name from a registrar that already owns it. Apps started while the
  registrar is owned keep their own menubars hidden until they are restarted
  after it is released.
