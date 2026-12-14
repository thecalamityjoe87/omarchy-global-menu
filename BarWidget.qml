import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// macOS-style app menu bar: shows the focused window's menu strip (from the
// omarchy-global-menu-bridge snapshot) in the bar, with click-to-open popups
// and hover-to-switch submenus. The bar slot renders the strip; a separate
// PopupWindow hosts the open menu so clicking outside dismisses it.
BarWidget {
  id: root
  moduleName: "thecalamityjoe87.global-menu"

  // Off by default: colored app icons keep their own palette unless the user
  // asks for monochrome icons to follow the Omarchy theme accent.
  readonly property bool tintMonochromeIcons: setting("tintMonochromeIcons", false) === true

  // Keyboard shortcut hints in menu rows. On by default; apps only provide
  // them when their menu model/accessibility tree carries accelerator text.
  readonly property bool showShortcuts: setting("showShortcuts", true) === true

  readonly property var dataLoaderItem: dataLoader.item
  readonly property var record: dataLoaderItem ? dataLoaderItem.record : null
  readonly property var menubar: dataLoaderItem ? dataLoaderItem.menubar : []
  readonly property string appIcon: dataLoaderItem ? dataLoaderItem.icon : ""
  readonly property string appName: dataLoaderItem ? dataLoaderItem.appName : ""
  // No window focused: the bridge publishes the Desktop menus (source
  // "none"), and the icon slot becomes the Omarchy logo, which opens the
  // Omarchy menu like the Apple menu on macOS.
  readonly property bool onDesktop: dataLoaderItem ? dataLoaderItem.source === "none" : false

  function toggleOmarchyMenu() {
    root.setOpenIndex(-1)
    var payload = JSON.stringify({ menu: "root" })
    if (root.bar && root.bar.shell && typeof root.bar.shell.toggle === "function"
        && root.bar.shell.toggle("omarchy.menu", payload)) return
    Quickshell.execDetached(["omarchy-menu", "toggle"])
  }

  property int openIndex: -1
  property var openEntry: null

  // Overflow: the strip only gets the room between where it starts and the
  // center of the bar (the clock), less any widgets after it in the left
  // section. Menus that don't fit move into a trailing "»" menu, which opens
  // like any other with OVERFLOW as its index.
  readonly property int overflowIndex: 10000
  property real availableWidth: -1   // -1: unknown, no limit
  property int visibleCount: root.menubar.length
  readonly property bool overflowing: !root.vertical && root.visibleCount < root.menubar.length
  readonly property var overflowMenu: {
    var items = []
    for (var i = root.visibleCount; i < root.menubar.length; i++) {
      var m = root.menubar[i]
      if (!m || String(m.label || "") === "|") continue
      if (m.items && m.items.length > 0) {
        items.push({ id: "overflow." + String(m.id || i), label: String(m.label || ""), type: "menu",
                     enabled: true, icon: "", checkState: "none", shortcut: "", action: null, items: m.items })
      } else if (m.action && m.action.kind) {
        items.push(m)
      }
    }
    return { id: "overflow", label: "", type: "menu", items: items }
  }

  function menuAt(index) {
    return index === root.overflowIndex ? root.overflowMenu : root.menubar[index]
  }
  function entryAt(index) {
    if (index === root.overflowIndex) return overflowEntry
    return (index >= 0 && entryRepeater && entryRepeater.itemAt) ? entryRepeater.itemAt(index) : null
  }

  // The bar's active center sections (centerBegin, the center box, centerEnd)
  // on this widget's surface. The bar API handed to widgets doesn't expose
  // them, so look through this widget's ancestors for the item that holds
  // them: it has a `besideRight` property, and only one per surface is active.
  function findCenterSections() {
    for (var p = root.parent; p; p = p.parent) {
      var kids = p.children || []
      for (var i = 0; i < kids.length; i++) {
        var found = root.centerSectionsIn(kids[i])
        if (found) return found
      }
    }
    return null
  }
  function centerSectionsIn(item) {
    if (!item) return null
    if (item.besideRight !== undefined && item.active === true) return item
    var kids = item.children || []
    for (var i = 0; i < kids.length; i++) {
      var k = kids[i]
      if (k && k.besideRight !== undefined && k.active === true) return k
    }
    return null
  }

  // Room for the strip: from where it starts to the leftmost drawn piece of
  // the center sections, less a gap and any widgets after it in the left
  // section.
  function measureRoom() {
    var sections = root.vertical ? null : root.findCenterSections()
    if (!sections) { root.availableWidth = -1; return }
    var obstacle = Infinity
    var boxX = NaN
    var kids = sections.children || []
    for (var i = 0; i < kids.length; i++) {
      var kid = kids[i]
      if (!kid) continue
      if (kid.crossSize !== undefined) boxX = kid.mapToItem(null, 0, 0).x
      if (!kid.visible || kid.width <= 0) continue
      obstacle = Math.min(obstacle, kid.mapToItem(null, 0, 0).x)
    }
    // An empty center takes no room: stop where the center box would be.
    if (obstacle === Infinity) obstacle = isNaN(boxX) ? sections.mapToItem(null, sections.width, 0).x : boxX
    var myLeft = root.mapToItem(null, 0, 0).x
    // Widgets after this one in the left section move with the strip, so
    // their width comes out of its room too.
    var trailing = 0
    for (var p = root.parent; p; p = p.parent) {
      if (p.region === "left") {
        trailing = Math.max(0, p.mapToItem(null, 0, 0).x + p.width - (myLeft + root.width))
        break
      }
    }
    root.availableWidth = Math.max(0, obstacle - Style.space(16) - myLeft - trailing)
  }

  function fitEntries() {
    var n = root.menubar.length
    if (root.vertical || root.availableWidth < 0) { root.visibleCount = n; return }
    var spacing = stripRow.spacing
    var widths = []
    for (var i = 0; i < n; i++) {
      var it = entryRepeater.itemAt(i)
      if (!it) { root.visibleCount = n; return }
      widths.push(it.implicitWidth)
    }
    var used = iconWrap.visible ? iconWrap.width + spacing : 0
    var total = used
    for (var j = 0; j < n; j++) total += widths[j] + (j > 0 ? spacing : 0)
    if (total <= root.availableWidth) { root.visibleCount = n; return }
    var room = root.availableWidth - overflowEntry.implicitWidth - spacing
    var k = 0
    var acc = used
    while (k < n && acc + widths[k] + (k > 0 ? spacing : 0) <= room) {
      acc += widths[k] + (k > 0 ? spacing : 0)
      k++
    }
    k = Math.max(1, k)
    // Don't leave the "|" after the app menu dangling before the "»".
    while (k > 1 && String((root.menubar[k - 1] || {}).label || "") === "|") k--
    if (root.openIndex >= k && root.openIndex < n) root.setOpenIndex(-1)
    root.visibleCount = k
  }

  function relayout() {
    root.measureRoom()
    root.fitEntries()
  }

  Timer {
    id: relayoutSoon
    interval: 30
    onTriggered: root.relayout()
  }
  // The clock and other center widgets change width on their own; there is
  // no signal for that on the bar, so check the room again every second.
  Timer {
    interval: 1000
    repeat: true
    running: !root.vertical
    onTriggered: root.relayout()
  }
  onWidthChanged: relayoutSoon.restart()
  Component.onCompleted: relayoutSoon.restart()
  property string lastAppId: ""

  // The bridge ships with this plugin, so resolve it relative to the
  // plugin directory instead of relying on ~/.local/bin being on PATH.
  readonly property string bridgePath: String(Qt.resolvedUrl("bin/omarchy-global-menu-bridge")).replace(/^file:\/\//, "")

  // Registered with the bar as our popout identity instead of the widget
  // itself: the bar lights its open-panel indicator when activePopout matches
  // the slot's item, which would underline the whole menubar strip. The proxy
  // never matches, so the host indicator stays hidden while every switching
  // contract (closeForPopoutSwitch / popoutSwitchClosing) still works.
  readonly property var popoutOwner: ({
    popoutSwitchClosing: false,
    // The bar can call this after the widget is torn down (plugin reload,
    // monitor unplug), when `root` is already null.
    closeForPopoutSwitch: function() { if (root) root.setOpenIndex(-1) }
  })

  function iconSource(icon) {
    var value = String(icon || "")
    if (value.length === 0) return ""
    if (value.indexOf("file://") === 0 || value.indexOf("image://") === 0) return value
    if (value.charAt(0) === "/") return Util.fileUrl(value)
    var themed = Quickshell.iconPath(value, true)
    if (themed.length > 0) return themed
    return ""
  }

  readonly property string appIconUrl: root.iconSource(root.appIcon)

  function setOpenIndex(index) {
    var opening = root.openIndex < 0 && index >= 0
    var closing = root.openIndex >= 0 && index < 0
    root.openEntry = index >= 0 ? root.entryAt(index) : null
    root.openIndex = index
    if (root.bar) {
      if (opening) root.bar.requestPopout(root.popoutOwner)
      else if (closing && root.bar.activePopout === root.popoutOwner) root.bar.releasePopout(root.popoutOwner)
    }
    var pop = popupLoader.active ? popupLoader.item : null
    if (pop && pop.visible && pop.anchor) Qt.callLater(function() { pop.anchor.updateAnchor() })
  }

  function activate(item) {
    var action = item && item.action
    if (!action || !action.kind) return
    root.setOpenIndex(-1)
    var kind = action.kind
    if (kind === "exec") {
      Quickshell.execDetached(["sh", "-c", String(action.command || "")])
    } else if (kind === "hypr") {
      Quickshell.execDetached(["hyprctl", "dispatch", String(action.lua || "")])
    } else {
      Quickshell.execDetached([root.bridgePath, "activate", "--action-json", JSON.stringify(action)])
    }
  }

  function syncOpenEntry() {
    if (root.openIndex >= 0) {
      var openItem = root.menuAt(root.openIndex)
      var stillOpenable = openItem && openItem.items && openItem.items.length > 0
      var inRange = root.openIndex === root.overflowIndex ? root.overflowing : root.openIndex < root.menubar.length
      if (!inRange || !stillOpenable) {
        root.setOpenIndex(-1)
      } else {
        root.openEntry = root.entryAt(root.openIndex)
        var pop = popupLoader.active ? popupLoader.item : null
        if (pop && pop.visible && pop.anchor) Qt.callLater(function() { pop.anchor.updateAnchor() })
      }
    }
  }

  onMenubarChanged: {
    root.syncOpenEntry()
    relayoutSoon.restart()
  }

  Loader {
    id: dataLoader
    active: true
    source: Qt.resolvedUrl("GlobalMenuData.qml")
  }

  Connections {
    target: dataLoader.item
    function onRecordChanged() {
      var next = dataLoader.item ? dataLoader.item.appId : ""
      if (root.lastAppId !== "" && next !== root.lastAppId) root.setOpenIndex(-1)
      root.lastAppId = next
    }
  }

  function firstSubmenuIndex() {
    for (var i = 0; i < root.menubar.length; i++) {
      var m = root.menubar[i]
      if (m && m.items && m.items.length > 0) return i
    }
    return -1
  }

  function open(): void {
    var i = root.openIndex >= 0 ? root.openIndex : firstSubmenuIndex()
    if (i < 0) return
    root.setOpenIndex(i)
  }
  function close(): void { root.setOpenIndex(-1) }
  function toggle(): void {
    if (root.openIndex >= 0) root.setOpenIndex(-1)
    else root.open()
  }

  IpcHandler {
    target: "thecalamityjoe87.global-menu"

    function open(): void { root.broadcast("open") }
    function close(): void { root.broadcast("close") }
    function toggle(): void { root.broadcast("toggle") }
  }

  implicitWidth: root.vertical ? root.barSize : stripRow.implicitWidth
  implicitHeight: root.barSize

  Item {
    id: strip
    anchors.fill: parent

    Row {
      id: stripRow
      anchors.left: parent.left
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.space(1)

      Item {
        id: iconWrap
        // Non-empty icons that don't resolve to an image (file path or theme
        // icon) are treated as Nerd Font glyphs and rendered as text.
        readonly property bool hasGlyph: !root.onDesktop && String(root.appIcon || "") !== "" && root.appIconUrl === ""
        // The shader decides from the pixels which parts are monochrome, so a
        // name-suffix check cannot miss path-based SVG/PNG app icons. The Image
        // stays visible underneath as a fallback if the shader cannot load.
        readonly property bool tintAppIcon: !root.onDesktop && root.tintMonochromeIcons
          && root.appIconUrl !== ""
        visible: (root.onDesktop || root.appIconUrl !== "" || iconWrap.hasGlyph) && !root.vertical
        width: Style.space(24)
        height: root.barSize
        implicitWidth: Style.space(24)

        Image {
          id: appIconImage
          anchors.centerIn: parent
          width: Style.space(16)
          height: Style.space(16)
          source: root.appIconUrl
          sourceSize.width: Style.space(16) * Screen.devicePixelRatio
          sourceSize.height: Style.space(16) * Screen.devicePixelRatio
          fillMode: Image.PreserveAspectFit
          asynchronous: true
          visible: !root.onDesktop && root.appIconUrl !== ""
        }

        // The Omarchy logo, from the omarchy font as the bar's own menu
        // button draws it, in the bar's text color so it stays visible on
        // light themes.
        Rectangle {
          visible: root.onDesktop && logoMouse.containsMouse
          anchors.fill: parent
          radius: Math.min(Style.cornerRadius, height / 2)
          color: Style.normalFill
        }

        Text {
          anchors.centerIn: parent
          visible: root.onDesktop
          text: "\ue900"
          color: root.bar ? root.bar.barForeground : Commons.Color.foreground
          font.family: "omarchy"
          font.pixelSize: Style.font.body
          renderType: Text.NativeRendering
        }

        MouseArea {
          id: logoMouse
          anchors.fill: parent
          enabled: root.onDesktop
          hoverEnabled: root.onDesktop
          cursorShape: root.onDesktop ? Qt.PointingHandCursor : Qt.ArrowCursor
          onClicked: root.toggleOmarchyMenu()
        }

        ShaderEffect {
          anchors.fill: appIconImage
          visible: iconWrap.tintAppIcon
          property variant sourceItem: appIconImage
          property color tintColor: Commons.Color.accent
          // Qt 6 requires a preprocessed .qsb shader (built from
          // shaders/monochrome-tint.frag with the Qt Shader Baker).
          fragmentShader: Qt.resolvedUrl("shaders/monochrome-tint.frag.qsb")
        }

        Text {
          anchors.centerIn: parent
          visible: iconWrap.hasGlyph
          text: root.appIcon
          color: root.tintMonochromeIcons && iconWrap.hasGlyph
            ? Commons.Color.accent
            : (root.bar ? root.bar.barForeground : Commons.Color.foreground)
          font.family: root.bar ? root.bar.fontFamily : Style.font.family
          font.pixelSize: Style.font.body
          renderType: Text.NativeRendering
        }
      }

      Repeater {
        id: entryRepeater
        model: root.menubar
        delegate: entryComponent
      }

      // The menus that don't fit, collected into one (see overflowMenu).
      Item {
        id: overflowEntry
        readonly property bool isOpen: root.openIndex === root.overflowIndex
        property bool hovered: false
        readonly property color foregroundColor: root.bar ? root.bar.barForeground : Commons.Color.foreground
        visible: root.overflowing
        implicitWidth: Math.max(Style.space(8), overflowLabel.implicitWidth + Style.space(16))
        width: implicitWidth
        implicitHeight: root.barSize
        height: root.barSize

        Rectangle {
          visible: overflowEntry.hovered || overflowEntry.isOpen
          anchors.fill: parent
          radius: Math.min(Style.cornerRadius, overflowEntry.height / 2)
          color: overflowEntry.hovered ? Style.normalFill : Style.selectedFill
        }

        Text {
          id: overflowLabel
          anchors.centerIn: parent
          text: "\u00bb"
          color: (overflowEntry.hovered || overflowEntry.isOpen) ? Commons.Color.menu.selectedText : overflowEntry.foregroundColor
          font.family: root.bar ? root.bar.fontFamily : Style.font.family
          font.pixelSize: Style.font.body
          renderType: Text.NativeRendering
        }

        MouseArea {
          anchors.fill: parent
          hoverEnabled: true
          onEntered: {
            overflowEntry.hovered = true
            if (root.openIndex >= 0 && root.openIndex !== root.overflowIndex) root.setOpenIndex(root.overflowIndex)
          }
          onExited: overflowEntry.hovered = false
          onClicked: root.setOpenIndex(root.openIndex === root.overflowIndex ? -1 : root.overflowIndex)
        }
      }
    }
  }

  Component {
    id: entryComponent

    Item {
      id: entry
      required property int index
      required property var modelData

      property bool hovered: false
      readonly property var entryItem: entry.modelData
      readonly property string label: String(entry.entryItem && entry.entryItem.label || "")
      readonly property bool hasSubmenu: !!(entry.entryItem && entry.entryItem.items && entry.entryItem.items.length > 0)
      readonly property bool hasAction: !!(entry.entryItem && entry.entryItem.action && entry.entryItem.action.kind)
      // Empty menus (and the injected '|') are shown but inert: no hover pill,
      // no popup, dimmed text, like a disabled item in a native menubar.
      readonly property bool isEmpty: !entry.hasSubmenu && !entry.hasAction
      readonly property color foregroundColor: root.bar ? root.bar.barForeground : Commons.Color.foreground
      readonly property color dimColor: Qt.rgba(entry.foregroundColor.r, entry.foregroundColor.g, entry.foregroundColor.b, 0.55)
      readonly property bool isOpen: root.openIndex === entry.index
      readonly property bool highlighted: !entry.isEmpty && (entry.hovered || entry.isOpen)

      visible: !root.vertical && entry.index < root.visibleCount
      implicitWidth: Math.max(Style.space(8), labelText.implicitWidth + Style.space(16))
      implicitHeight: root.barSize

      Rectangle {
        visible: entry.highlighted
        anchors.fill: parent
        radius: Math.min(Style.cornerRadius, entry.height / 2)
        color: entry.hovered ? Style.normalFill : Style.selectedFill
      }

      Text {
        id: labelText
        anchors.centerIn: parent
        text: entry.label
        color: entry.isEmpty
          ? entry.dimColor
          : (entry.highlighted ? Commons.Color.menu.selectedText : entry.foregroundColor)
        font.family: root.bar ? root.bar.fontFamily : Style.font.family
        font.pixelSize: Style.font.body
        renderType: Text.NativeRendering
      }

      MouseArea {
        anchors.fill: parent
        enabled: !entry.isEmpty
        hoverEnabled: !entry.isEmpty
        onEntered: {
          entry.hovered = true
          if (root.openIndex >= 0 && root.openIndex !== entry.index && entry.hasSubmenu) root.setOpenIndex(entry.index)
        }
        onExited: entry.hovered = false
        onClicked: {
          if (!entry.hasSubmenu) {
            if (entry.hasAction) root.activate(entry.entryItem)
            return
          }
          if (root.openIndex === entry.index) root.setOpenIndex(-1)
          else root.setOpenIndex(entry.index)
        }
      }
    }
  }

  Loader {
    id: popupLoader
    active: root.openIndex >= 0
    sourceComponent: popupComponent
  }

  Component {
    id: popupComponent

    PopupWindow {
      id: menuPopup

      readonly property var menu: root.menuAt(root.openIndex)
      readonly property var anchorItem: root.openEntry !== null ? root.openEntry : strip

      // Height budget for the menu list, derived from screen geometry so tall
      // menus scroll instead of running off-screen (mirrors PopupCard.qml).
      readonly property real maxListHeight: {
        var win = anchorItem && anchorItem.QsWindow ? anchorItem.QsWindow.window : null
        var scr = win && win.screen ? win.screen : null
        if (!scr || scr.height <= 0) return 0
        var margin = Style.space(8)
        // Reserve the bar strip, not the bar window: the bar surface spans the
        // whole screen (omarchy-bar reports 1920x1080), so subtracting
        // win.height left the 160px floor and every menu taller than five
        // rows scrolled inside a stub of a card. barSize is the strip.
        var reserved = 0
        if (root.bar && (root.bar.position === "top" || root.bar.position === "bottom"))
          reserved += root.bar.barSize
        return Math.max(Style.space(160), scr.height - reserved - margin * 2)
      }

      function applyListCap(list) {
        if (!list) return
        list.maxListHeight = Math.max(0, maxListHeight - popupCard.contentTopInset - popupCard.contentBottomInset)
      }

      onMaxListHeightChanged: applyListCap(menuListLoader.item)

      visible: true
      color: "transparent"
      implicitWidth: (menuListLoader.item ? menuListLoader.item.listWidth : Style.space(160))
        + popupCard.contentLeftInset + popupCard.contentRightInset
      implicitHeight: menuListLoader.item
        ? menuListLoader.item.implicitHeight + popupCard.contentTopInset + popupCard.contentBottomInset
        : popupCard.contentTopInset + popupCard.contentBottomInset

      HyprlandFocusGrab {
        active: menuPopup.visible
        windows: (function() {
          var list = [menuPopup]
          if (menuPopup.anchorItem && menuPopup.anchorItem.QsWindow) list.push(menuPopup.anchorItem.QsWindow.window)
          var menu = menuListLoader.item
          if (menu && menu.openFlyouts) list = list.concat(menu.openFlyouts)
          return list
        })()
        onCleared: root.setOpenIndex(-1)
      }

      anchor {
        id: menuAnchor
        window: menuPopup.anchorItem && menuPopup.anchorItem.QsWindow
          ? menuPopup.anchorItem.QsWindow.window : null
        edges: Edges.Bottom | Edges.Left
        gravity: Edges.Bottom | Edges.Right
        adjustment: PopupAdjustment.Slide

        onAnchoring: {
          var target = menuPopup.anchorItem
          if (!target || !target.QsWindow) return
          var win = target.QsWindow.window
          if (!win) return
          var rect = win.contentItem.mapFromItem(target, 0, 0, target.width, target.height)
          menuAnchor.rect.x = Math.round(rect.x)
          menuAnchor.rect.y = Math.round(rect.y)
          menuAnchor.rect.width = Math.round(rect.width)
          menuAnchor.rect.height = Math.round(rect.height)
        }
      }

      BorderSurface {
        id: popupCard
        anchors.fill: parent
        color: Commons.Color.popups.background
        borderSpec: Border.localOrSurfaceSpec("popups", "border", Commons.Color.popups.border, Commons.Color.popups.border, Math.max(1, Style.space(1)))
        padding: Style.space(4)
        radius: Style.cornerRadius
      }

      Loader {
        id: menuListLoader
        anchors.fill: popupCard
        anchors.topMargin: popupCard.contentTopInset
        anchors.rightMargin: popupCard.contentRightInset
        anchors.bottomMargin: popupCard.contentBottomInset
        anchors.leftMargin: popupCard.contentLeftInset
        source: "MenuList.qml"
        onLoaded: {
          menuPopup.applyListCap(item)
          menuPopup.wireMenuList(item)
        }
      }

      function wireMenuList(list) {
        if (!list) return
        list.fontFamily = root.bar ? root.bar.fontFamily : Style.font.family
        list.foreground = Commons.Color.popups.text
        list.selectedBackground = Commons.Color.menu.selectedBackground
        list.selectedText = Commons.Color.menu.selectedText
        list.separatorColor = Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.22)
        list.tintMonochromeIcons = root.tintMonochromeIcons
        list.showShortcuts = root.showShortcuts
        list.items = (menuPopup.menu && menuPopup.menu.items) ? menuPopup.menu.items : []
        list.activated.connect(function(item) { root.activate(item) })
      }

      onMenuChanged: if (menuListLoader.item) menuListLoader.item.items = (menuPopup.menu && menuPopup.menu.items) ? menuPopup.menu.items : []
    }
  }
}
 