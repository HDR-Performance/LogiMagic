import QtQuick
import QtQuick.Controls

// Assignments: pick a button on the canvas, then something from the library:
// Commands, Keys, Macros or System, like G HUB's tabs, with search. The
// Default/G-Shift switch under the canvas picks the layer being edited.
// Keyboards: not decoded yet (see text).
Column {
    id: panel
    required property var ctx
    spacing: 16

    readonly property bool keyboard: backend.lightDevice === "g512"
    readonly property bool available: keyboard || backend.lightDevice === "g502"
    readonly property bool shift: ctx.assignLayer === "gshift"
    readonly property var layerAssignments: keyboard ? backend.g512Assignments
                                                    : shift ? backend.gshiftAssignments : backend.assignments
    readonly property var current: layerAssignments[ctx.button] || {}
    readonly property bool clickOnly: ctx.button === "G1" || ctx.button === "G2"
    readonly property bool canPick: ctx.button !== "" && current.locked !== true
    readonly property string query: search.text.toLowerCase()

    function matches(text) { return (text || "").toLowerCase().indexOf(panel.query) >= 0 }
    function assign(kind, value) { backend.assignOn(ctx.assignLayer, ctx.button, kind, value) }

    // ---- keyboards -------------------------------------------------------
    Text {
        visible: !panel.available
        width: parent.width
        wrapMode: Text.Wrap
        lineHeight: 1.3
        color: Theme.textSoft
        font.family: Theme.font; font.pixelSize: 13
        text: "KEYCONTROL remaps are stored on the keyboard as tables. The table entry format isn't decoded yet, so remapping isn't available."
    }

    // ---- G502: what the selected button does --------------------------------
    Rectangle {
        visible: panel.available
        width: parent.width
        height: summary.implicitHeight + 28
        radius: 6
        color: Theme.panelRaised
        border.color: panel.shift ? Theme.bad : "transparent"
        Column {
            id: summary
            anchors.verticalCenter: parent.verticalCenter
            x: 14; width: parent.width - 28
            spacing: 4
            SectionLabel {
                text: !ctx.button ? "Select a button"
                      : ctx.button + (panel.shift ? " with G-Shift" : "") + " is assigned to"
                color: panel.shift ? Theme.bad : Theme.muted
            }
            Text {
                width: parent.width
                elide: Text.ElideRight
                text: ctx.button ? (panel.current.label || "—")
                      : panel.keyboard ? "Click F1–F12 on the keyboard" : "Click a button or label on the mouse"
                color: panel.current.unassigned ? Theme.muted
                     : panel.current.macro ? Theme.secondary : Theme.text
                font.family: Theme.font; font.pixelSize: 16; font.weight: Font.DemiBold
            }
            Text {
                visible: text !== ""
                text: panel.current.shortcut || ""
                color: Theme.muted; font.family: Theme.font; font.pixelSize: 12
            }
            Row {
                visible: ctx.button !== "" && panel.current.locked !== true
                spacing: 8
                topPadding: 6
                GButton {
                    label: panel.shift ? "Clear" : "Use default"
                    visible: panel.current.custom === true
                    onClicked: panel.assign("default", "")
                }
                GButton {
                    label: "Disable"
                    visible: panel.current.native !== true && !panel.current.unassigned && panel.current.system !== "none"
                    onClicked: panel.assign("system", "none")
                }
            }
        }
    }
    Text {
        visible: panel.available && text !== ""
        width: parent.width
        wrapMode: Text.Wrap
        color: backend.assignError || (panel.keyboard && backend.g512AssignmentError) ? Theme.bad : Theme.muted
        font.family: Theme.font; font.pixelSize: 12
        text: backend.assignError ? backend.assignError
              : panel.keyboard && backend.g512AssignmentError ? backend.g512AssignmentError
              : panel.current.locked ? ctx.button + " holds G-Shift. Change it on the Default layer."
              : panel.clickOnly ? "G1 and G2 keep their native clicks and accept additional System assignments."
              : panel.current.native === true ? "G3–G5 are the mouse's own clicks. An assignment here is added on top of the click."
              : panel.shift ? "This layer applies while the G-Shift button is held. Unassigned G6–G11 do nothing."
              : ""
    }

    Row {
        visible: panel.available
        spacing: 18
        TabText { text: "Commands"; active: ctx.assignTab === 0; onClicked: ctx.assignTab = 0 }
        TabText { text: "Keys"; active: ctx.assignTab === 1; onClicked: ctx.assignTab = 1 }
        TabText { text: "Macros"; active: ctx.assignTab === 2; onClicked: ctx.assignTab = 2 }
        TabText { text: "System"; active: ctx.assignTab === 3; onClicked: ctx.assignTab = 3 }
    }
    TextField {
        id: search
        visible: panel.available && ctx.assignTab !== 1
        width: parent.width
        placeholderText: "Search"
        placeholderTextColor: Theme.faint
        color: Theme.text
        font.family: Theme.font
        background: Rectangle { color: Theme.background; radius: 4; border.color: Theme.lineHigh }
    }

    component Item_: Rectangle {
        id: entry
        property string title
        property string detail
        property bool active
        signal picked
        width: panel.width; height: 36; radius: 4
        color: active ? Qt.rgba(17 / 255, 150 / 255, 1, 0.16) : (entryArea.containsMouse ? Theme.panelRaised : "transparent")
        border.color: active ? Theme.accent : "transparent"
        opacity: enabled ? 1 : 0.4
        Text {
            anchors.verticalCenter: parent.verticalCenter
            x: 12
            text: entry.title
            color: Theme.text; font.family: Theme.font; font.pixelSize: 13
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right; anchors.rightMargin: 12
            text: entry.detail
            color: Theme.muted; font.family: Theme.font; font.pixelSize: 11
        }
        MouseArea {
            id: entryArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: entry.picked()
        }
    }

    // ---- Commands ----------------------------------------------------------
    Column {
        visible: panel.available && ctx.assignTab === 0
        width: parent.width
        spacing: 10
        Repeater {
            model: backend.commandGroups
            delegate: Column {
                id: group
                required property var modelData
                readonly property var ids: modelData.ids.filter(id => {
                    var c = backend.commands[id] || {}
                    return panel.matches(c.name) || panel.matches(c.shortcut) || panel.matches(group.modelData.name)
                })
                visible: ids.length > 0
                width: panel.width
                spacing: 2
                SectionLabel { text: group.modelData.name; bottomPadding: 4 }
                Repeater {
                    model: group.ids
                    delegate: Item_ {
                        required property string modelData
                        title: backend.commands[modelData].name
                        detail: backend.commands[modelData].shortcut
                        active: panel.current.command === modelData
                        enabled: panel.canPick && !panel.clickOnly
                        onPicked: panel.assign("command", modelData)
                    }
                }
            }
        }
    }

    // ---- Keys ----------------------------------------------------------------
    Column {
        id: keysTab
        visible: panel.available && ctx.assignTab === 1
        width: parent.width
        spacing: 12

        readonly property var modCodes: [29, 42, 56, 125]
        readonly property var modNames: ({ 29: "Ctrl", 42: "Shift", 56: "Alt", 125: "Super" })
        property var mods: ({})
        property int key: 0
        readonly property var codes: modCodes.filter(c => mods[c]).concat(key && modCodes.indexOf(key) < 0 ? [key] : [])

        function name(code) { return backend.keyNames[String(code)] || ("Key " + code) }
        function toggleMod(code) {
            var m = Object.assign({}, mods)
            m[code] = !m[code]
            mods = m
        }
        function load() {
            var m = {}, k = 0
            var keys = panel.current.keys || []
            for (var i = 0; i < keys.length; i++) {
                if (modCodes.indexOf(keys[i]) >= 0) m[keys[i]] = true
                else k = keys[i]
            }
            mods = m
            key = k
        }
        // Qt key → Linux key code, used when the platform gives no scan code.
        readonly property var qtKeys: {
            var map = {}
            var letters = [30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50, 49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44]
            for (var i = 0; i < 26; i++) map[Qt.Key_A + i] = letters[i]
            for (i = 1; i <= 9; i++) map[Qt.Key_0 + i] = 1 + i
            map[Qt.Key_0] = 11
            for (i = 0; i < 10; i++) map[Qt.Key_F1 + i] = 59 + i
            map[Qt.Key_F11] = 87; map[Qt.Key_F12] = 88
            map[Qt.Key_Escape] = 1; map[Qt.Key_Tab] = 15; map[Qt.Key_Backspace] = 14
            map[Qt.Key_Return] = 28; map[Qt.Key_Enter] = 28; map[Qt.Key_Space] = 57
            map[Qt.Key_Insert] = 110; map[Qt.Key_Delete] = 111; map[Qt.Key_Home] = 102; map[Qt.Key_End] = 107
            map[Qt.Key_PageUp] = 104; map[Qt.Key_PageDown] = 109
            map[Qt.Key_Left] = 105; map[Qt.Key_Right] = 106; map[Qt.Key_Up] = 103; map[Qt.Key_Down] = 108
            map[Qt.Key_Control] = 29; map[Qt.Key_Shift] = 42; map[Qt.Key_Alt] = 56; map[Qt.Key_Meta] = 125
            map[Qt.Key_Super_L] = 125
            return map
        }

        Connections {
            target: panel.ctx
            function onButtonChanged() { keysTab.load() }
            function onAssignLayerChanged() { keysTab.load() }
        }
        Component.onCompleted: load()

        Rectangle {
            id: capture
            width: parent.width; height: 56; radius: 4
            color: Theme.background
            border.color: activeFocus ? Theme.accent : Theme.lineHigh
            activeFocusOnTab: true
            Text {
                anchors.centerIn: parent
                width: parent.width - 20
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                text: keysTab.codes.length ? keysTab.codes.map(keysTab.name).join(" + ")
                      : (capture.activeFocus ? "Press a key" : "Click here, then press a key")
                color: keysTab.codes.length ? Theme.text : Theme.muted
                font.family: Theme.font; font.pixelSize: keysTab.codes.length ? 16 : 13
                font.weight: keysTab.codes.length ? Font.DemiBold : Font.Normal
            }
            MouseArea { anchors.fill: parent; onClicked: capture.forceActiveFocus() }
            Keys.onPressed: (event) => {
                event.accepted = true
                if (event.isAutoRepeat) return
                var code = event.nativeScanCode > 8 ? event.nativeScanCode - 8 : (keysTab.qtKeys[event.key] || 0)
                var sides = { 97: 29, 54: 42, 100: 56, 126: 125 }
                if (sides[code]) code = sides[code]
                if (keysTab.modCodes.indexOf(code) >= 0) {
                    keysTab.toggleMod(code)
                    return
                }
                if (!code) return
                var m = {}
                if (event.modifiers & Qt.ControlModifier) m[29] = true
                if (event.modifiers & Qt.ShiftModifier) m[42] = true
                if (event.modifiers & Qt.AltModifier) m[56] = true
                if (event.modifiers & Qt.MetaModifier) m[125] = true
                if (Object.keys(m).length) keysTab.mods = m
                keysTab.key = code
            }
        }
        Row {
            spacing: 6
            Repeater {
                model: keysTab.modCodes
                delegate: Chip {
                    required property int modelData
                    label: keysTab.modNames[modelData]
                    on: keysTab.mods[modelData] === true
                    onClicked: keysTab.toggleMod(modelData)
                }
            }
        }
        // a small keyboard to click
        Column {
            id: picker
            spacing: 3
            readonly property real unit: (panel.width - 2) / 15
            Repeater {
                model: backend.keyPicker
                delegate: Row {
                    required property var modelData
                    required property int index
                    topPadding: index === 6 || index === 7 ? 6 : 0
                    Repeater {
                        model: parent.modelData
                        delegate: Item {
                            required property var modelData
                            width: modelData.width * picker.unit
                            height: 22
                            Rectangle {
                                readonly property bool on: keysTab.key === modelData.code || keysTab.mods[modelData.code] === true
                                anchors.fill: parent; anchors.margins: 1
                                radius: 3
                                color: on ? Theme.accent : (keyArea.containsMouse ? Theme.panelRaised : Theme.background)
                                border.color: on ? Theme.accent : Theme.line
                                Text {
                                    anchors.centerIn: parent
                                    width: parent.width - 2
                                    horizontalAlignment: Text.AlignHCenter
                                    elide: Text.ElideRight
                                    text: modelData.label
                                    color: Theme.textSoft
                                    font.family: Theme.font; font.pixelSize: 9
                                }
                                MouseArea {
                                    id: keyArea
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: keysTab.modCodes.indexOf(modelData.code) >= 0
                                               ? keysTab.toggleMod(modelData.code)
                                               : (keysTab.key = keysTab.key === modelData.code ? 0 : modelData.code)
                                }
                            }
                        }
                    }
                }
            }
        }
        Text {
            width: parent.width
            wrapMode: Text.Wrap
            color: Theme.muted; font.family: Theme.font; font.pixelSize: 12
            text: "The keys stay down while the button is held."
        }
        Row {
            spacing: 8
            GButton {
                label: "Assign " + (keysTab.codes.length ? keysTab.codes.map(keysTab.name).join("+") : "")
                primary: true
                enabled: panel.canPick && !panel.clickOnly && keysTab.codes.length > 0
                onClicked: backend.assignKeys(ctx.assignLayer, ctx.button, keysTab.codes)
            }
            GButton {
                label: "Clear"
                enabled: keysTab.codes.length > 0
                onClicked: { keysTab.mods = ({}); keysTab.key = 0 }
            }
        }
    }

    // ---- Macros --------------------------------------------------------------
    Column {
        visible: panel.available && ctx.assignTab === 2
        width: parent.width
        spacing: 8
        GButton { label: "Create macro"; onClicked: backend.showMacroEditor("+new") }
        Repeater {
            model: backend.macros.filter(m => panel.matches(m.name))
            delegate: Item_ {
                required property var modelData
                title: modelData.name
                detail: ({ once: "No repeat", held: "Repeat while holding", toggle: "Toggle", sequence: "Sequence" })[modelData.mode] || modelData.mode
                active: panel.current.macro === modelData.name
                enabled: panel.canPick && !panel.clickOnly
                onPicked: panel.assign("macro", modelData.name)
            }
        }
        Text {
            visible: backend.macros.length === 0
            text: "No macros yet"
            color: Theme.muted; font.family: Theme.font; font.pixelSize: 12
        }
    }

    // ---- System --------------------------------------------------------------
    Column {
        visible: panel.available && ctx.assignTab === 3
        width: parent.width
        spacing: 10
        Repeater {
            model: backend.systemGroups
            delegate: Column {
                id: sgroup
                required property var modelData
                function title(item) {
                    return item.system ? (backend.systemActions[item.system] || item.system)
                                       : ((backend.commands[item.command] || {}).name || item.command)
                }
                readonly property var items: modelData.items.filter(item =>
                    (!panel.keyboard || item.command || item.system === "none") && panel.matches(title(item)))
                visible: items.length > 0
                width: panel.width
                spacing: 2
                SectionLabel { text: sgroup.modelData.name; bottomPadding: 4 }
                Repeater {
                    model: sgroup.items
                    delegate: Item_ {
                        required property var modelData
                        title: sgroup.title(modelData)
                        detail: modelData.command ? ((backend.commands[modelData.command] || {}).shortcut || "") : ""
                        active: modelData.system ? panel.current.system === modelData.system
                                                 : panel.current.command === modelData.command
                        enabled: panel.canPick
                                 && !(panel.clickOnly && (modelData.command || modelData.system === "g_shift"))
                                 && !(panel.shift && modelData.system === "g_shift")
                        onPicked: modelData.system ? panel.assign("system", modelData.system)
                                                   : panel.assign("command", modelData.command)
                    }
                }
            }
        }
    }
}
