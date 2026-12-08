import QtQuick
import QtQuick.Controls

// Game Mode panel: the keys the keyboard disables while its own Game
// Mode key is on. Keys are chosen by clicking them on the keyboard canvas.
Column {
    id: panel
    spacing: 18

    readonly property var game: backend.gameMode
    readonly property bool g515: backend.lightDevice === "g515"
    readonly property var keys: game.keys || []
    readonly property var labels: {
        var names = {}
        for (var i = 0; i < backend.layoutKeys.length; i++) {
            var k = backend.layoutKeys[i]
            var label = k.label === "" ? "Space" : k.label
            // Two keys share some labels (Shift, Ctrl, Alt, Win): tell them apart.
            if (k.usage >= 0xE0) label = (k.usage >= 0xE4 ? "Right " : "Left ") + label
            names[k.usage] = label
        }
        return names
    }

    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: (panel.g515 ? "Click Caps Lock or F12 to add them to the default blocked keys. "
                          : "Click keys on the keyboard to disable them while Game Mode is on. ")
              + "The Game Mode key on the keyboard turns it on and off."
        color: Theme.textSoft; font.family: Theme.font; font.pixelSize: 13
        lineHeight: 1.2
    }

    Row {
        visible: !panel.g515
        spacing: 12
        Toggle {
            anchors.verticalCenter: parent.verticalCenter
            checked: panel.game.enabled !== false
            enabled: panel.game.device !== undefined
            onToggled: (value) => backend.setGameModeEnabled(value)
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: panel.game.enabled === false ? "Key list off" : "Key list on"
            color: Theme.text; font.family: Theme.font; font.pixelSize: 13; font.weight: Font.DemiBold
        }
    }
    Text {
        width: parent.width
        wrapMode: Text.Wrap
        visible: panel.game.enabled === false
        text: "The keyboard gets an empty list, so Game Mode disables nothing. Your keys stay saved."
        color: Theme.muted; font.family: Theme.font; font.pixelSize: 12
    }

    Column {
        spacing: 4
        SectionLabel { text: panel.g515 ? "Additional disabled keys" : "Disabled keys" }
        Text {
            text: panel.game.device === undefined ? "…" : panel.keys.length + (panel.keys.length === 1 ? " key" : " keys")
            color: Theme.text; font.family: Theme.font; font.pixelSize: 26; font.weight: Font.DemiBold
        }
    }
    Flow {
        width: parent.width
        spacing: 6
        visible: panel.keys.length > 0
        Repeater {
            model: panel.keys
            delegate: Rectangle {
                required property var modelData
                readonly property bool byDefault: (panel.game.default_keys || []).indexOf(modelData) >= 0
                implicitWidth: keyName.implicitWidth + 30
                height: 26
                radius: 4
                color: "transparent"
                border.color: byDefault ? Theme.warn : Theme.bad
                Text {
                    id: keyName
                    anchors.verticalCenter: parent.verticalCenter
                    x: 9
                    text: panel.labels[modelData] || ("0x" + modelData.toString(16))
                    color: Theme.textSoft; font.family: Theme.font; font.pixelSize: 12
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: parent.right; anchors.rightMargin: 7
                    text: "×"
                    color: Theme.muted; font.family: Theme.font; font.pixelSize: 13
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: backend.setGameKey(modelData, false)
                }
                ToolTip.visible: hover.hovered
                ToolTip.text: "Enable this key again"
                ToolTip.delay: 400
                HoverHandler { id: hover }
            }
        }
    }

    // legend, as in G HUB
    Column {
        visible: !panel.g515
        width: parent.width
        spacing: 10
        SectionLabel { text: "Legend" }
        Repeater {
            model: [
                { color: Theme.bad, label: "Disabled by you" },
                { color: Theme.warn, label: "Disabled by default" },
                { color: "#6b6f78", label: "Can't be modified (Fn, Game Mode and media keys)" }
            ]
            delegate: Row {
                required property var modelData
                spacing: 10
                Rectangle {
                    width: 22; height: 18; radius: 4
                    color: "#1d1f25"
                    border.width: 2
                    border.color: modelData.color
                    clip: true
                    Rectangle {
                        anchors.centerIn: parent
                        width: 26; height: 2
                        rotation: -39
                        color: modelData.color
                    }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    width: panel.width - 32
                    wrapMode: Text.Wrap
                    text: modelData.label
                    color: Theme.textSoft; font.family: Theme.font; font.pixelSize: 12
                }
            }
        }
    }

    GButton {
        label: "Restore default settings"
        enabled: panel.game.device !== undefined && !panel.game.pending
        onClicked: backend.restoreGameModeDefaults()
    }
    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: (panel.g515 ? "Windows and Menu keys are blocked by default. "
                         : "By default both Windows keys are disabled. ")
              + "The keyboard can't report whether Game Mode "
              + "is on, so check the light on its Game Mode key. LogiMagic sends the list again when "
              + "its service starts."
        color: Theme.muted; font.family: Theme.font; font.pixelSize: 12
        lineHeight: 1.2
    }
}
