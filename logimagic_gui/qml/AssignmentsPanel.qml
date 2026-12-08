import QtQuick
import QtQuick.Controls

// Assignments: pick a button on the canvas, then a Macro or System action.
// Like G HUB's library, with search. Keyboards: not decoded yet (see text).
Column {
    id: panel
    required property var ctx
    spacing: 16

    property int tab: 0                 // 0 macros, 1 system
    readonly property bool mouse: backend.lightDevice === "g502"
    readonly property var current: backend.assignments[ctx.button] || {}
    readonly property var systemGroups: [
        { name: "Mouse", ids: ["primary_click", "secondary_click", "middle_click", "back", "forward", "scroll_left", "scroll_right"] },
        { name: "DPI", ids: ["dpi_up", "dpi_down", "dpi_cycle", "dpi_shift", "dpi_default"] },
        { name: "Other", ids: ["none"] }
    ]

    // ---- keyboards -------------------------------------------------------
    Text {
        visible: !panel.mouse
        width: parent.width
        wrapMode: Text.Wrap
        lineHeight: 1.3
        color: Theme.textSoft
        font.family: Theme.font; font.pixelSize: 13
        text: backend.lightDevice === "g512"
              ? "G HUB turns F1–F12 into G-keys on this keyboard. LogiMagic can already divert the keys, but the press events haven't been captured yet, so assignments aren't available. Use Macro Dev to try macros meanwhile."
              : "KEYCONTROL remaps are stored on the keyboard as tables. The table entry format isn't decoded yet, so remapping isn't available."
    }

    // ---- G502 -------------------------------------------------------------
    Rectangle {
        visible: panel.mouse
        width: parent.width; height: 74; radius: 6
        color: Theme.panelRaised
        Column {
            anchors.verticalCenter: parent.verticalCenter
            x: 14; spacing: 4
            SectionLabel { text: ctx.button ? ctx.button + " is assigned to" : "Select a button" }
            Text {
                text: ctx.button ? (panel.current.label || "—") : "Click a button or label on the mouse"
                color: panel.current.macro ? Theme.secondary : Theme.text
                font.family: Theme.font; font.pixelSize: 16; font.weight: Font.DemiBold
            }
        }
        GButton {
            anchors.right: parent.right; anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            label: "Use default"
            visible: ctx.button !== "" && panel.current.custom === true
            onClicked: backend.assign(ctx.button, "default", "")
        }
    }
    Text {
        visible: panel.mouse && panel.current.native === true
        width: parent.width
        wrapMode: Text.Wrap
        color: Theme.muted; font.family: Theme.font; font.pixelSize: 12
        text: "G1–G5 are the mouse's own clicks. An assignment here is added on top of the click."
    }

    Row {
        visible: panel.mouse
        spacing: 24
        TabText { text: "Macros"; active: panel.tab === 0; onClicked: panel.tab = 0 }
        TabText { text: "System"; active: panel.tab === 1; onClicked: panel.tab = 1 }
    }
    TextField {
        id: search
        visible: panel.mouse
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
        width: panel.width; height: 40; radius: 4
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

    Column {
        visible: panel.mouse && panel.tab === 0
        width: parent.width
        spacing: 8
        GButton { label: "Create macro"; onClicked: backend.showMacroEditor("+new") }
        Repeater {
            model: backend.macros.filter(m => m.name.toLowerCase().indexOf(search.text.toLowerCase()) >= 0)
            delegate: Item_ {
                required property var modelData
                title: modelData.name
                detail: ({ once: "No repeat", held: "Repeat while holding", toggle: "Toggle", sequence: "Sequence" })[modelData.mode] || modelData.mode
                active: panel.current.macro === modelData.name
                enabled: ctx.button !== "" && ctx.button !== "G1" && ctx.button !== "G2"
                onPicked: backend.assign(ctx.button, "macro", modelData.name)
            }
        }
        Text {
            visible: backend.macros.length === 0
            text: "No macros yet"
            color: Theme.muted; font.family: Theme.font; font.pixelSize: 12
        }
    }
    Column {
        visible: panel.mouse && panel.tab === 1
        width: parent.width
        spacing: 10
        Repeater {
            model: panel.systemGroups
            delegate: Column {
                required property var modelData
                width: panel.width
                spacing: 2
                SectionLabel { text: modelData.name; bottomPadding: 4 }
                Repeater {
                    model: modelData.ids.filter(id => (backend.systemActions[id] || "").toLowerCase().indexOf(search.text.toLowerCase()) >= 0)
                    delegate: Item_ {
                        required property var modelData
                        title: backend.systemActions[modelData] || modelData
                        active: panel.current.system === modelData
                        enabled: ctx.button !== ""
                        onPicked: backend.assign(ctx.button, "system", modelData)
                    }
                }
            }
        }
    }
}
