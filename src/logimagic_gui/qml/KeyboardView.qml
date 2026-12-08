import QtQuick

// Draws a keyboard from layout data and reports keys touched by click or drag.
Item {
    id: board
    property QtObject theme
    property var keys: []          // [{label, usage, x, y, w, h}] in key units
    property var colors: ({})      // usage (string) → "rrggbb"
    property var selected: ({})    // usage (string) → true
    property var marked: ({})      // usage (string) → "user" | "default" | "locked" (Game Mode)
    property var markColors: ({ user: "#f54155", default: "#f5a524", locked: "#6b6f78" })
    property bool interactive: true
    signal keyTouched(int usage, bool first)

    readonly property real unitsWide: keys.reduce((m, k) => Math.max(m, k.x + k.w), 1)
    readonly property real unitsHigh: keys.reduce((m, k) => Math.max(m, k.y + k.h), 1)
    readonly property real unit: Math.min((width - 24) / unitsWide, (height - 24) / unitsHigh)
    implicitHeight: 280

    function keyAt(px, py) {
        var ux = (px - plate.x - 12) / unit, uy = (py - plate.y - 12) / unit
        for (var i = 0; i < keys.length; i++) {
            var k = keys[i]
            if (ux >= k.x && ux < k.x + k.w && uy >= k.y && uy < k.y + k.h) return k.usage
        }
        return -1
    }

    Rectangle {
        id: plate
        width: board.unitsWide * board.unit + 24
        height: board.unitsHigh * board.unit + 24
        x: (board.width - width) / 2
        y: (board.height - height) / 2
        radius: 12
        color: "#121318"
        border.color: board.theme.line

        Repeater {
            model: board.keys
            delegate: Rectangle {
                required property var modelData
                readonly property string hex: board.colors[String(modelData.usage)] || "000000"
                readonly property bool isSelected: board.selected[String(modelData.usage)] === true
                readonly property string mark: board.marked[String(modelData.usage)] || ""
                readonly property color markColor: board.markColors[mark] || "transparent"
                x: 12 + modelData.x * board.unit + 2
                y: 12 + modelData.y * board.unit + 2
                width: modelData.w * board.unit - 4
                height: modelData.h * board.unit - 4
                radius: 5
                color: "#1d1f25"
                border.width: isSelected || mark !== "" ? 2 : 1
                border.color: mark !== "" ? markColor : (isSelected ? board.theme.accent : "#2c2f37")

                // Glow from the key's colour, like light through the switch.
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 2
                    radius: 4
                    color: "#" + parent.hex
                    opacity: parent.hex === "000000" ? 0 : 0.22
                }
                Text {
                    anchors.centerIn: parent
                    text: modelData.label
                    opacity: parent.mark !== "" ? 0.55 : 1
                    color: parent.mark !== "" ? parent.markColor
                         : parent.hex === "000000" ? "#555a64" : "#" + parent.hex
                    font.pixelSize: Math.max(8, board.unit * (modelData.label.length > 3 ? 0.22 : 0.3))
                    font.weight: Font.DemiBold
                }
                // A marked (disabled) key is struck through corner to corner.
                Item {
                    anchors.fill: parent
                    anchors.margins: 3
                    clip: true
                    visible: parent.mark !== ""
                    Rectangle {
                        anchors.centerIn: parent
                        width: Math.sqrt(parent.width * parent.width + parent.height * parent.height)
                        height: 2
                        radius: 1
                        rotation: -Math.atan2(parent.height, parent.width) * 180 / Math.PI
                        color: parent.parent.markColor
                    }
                }
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        enabled: board.interactive
        property int last: -1
        cursorShape: Qt.PointingHandCursor
        onPressed: (mouse) => {
            last = board.keyAt(mouse.x, mouse.y)
            if (last >= 0) board.keyTouched(last, true)
        }
        onPositionChanged: (mouse) => {
            var usage = board.keyAt(mouse.x, mouse.y)
            if (usage >= 0 && usage !== last) {
                last = usage
                board.keyTouched(usage, false)
            }
        }
        onReleased: last = -1
    }
}
