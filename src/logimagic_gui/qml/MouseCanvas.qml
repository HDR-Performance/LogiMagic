import QtQuick

// G502-style mouse drawn from our own outline, with G HUB-like callouts:
// a label per button joined to the button by a line. View 1 is the top,
// View 2 the left side with the thumb buttons.
Item {
    id: canvas
    property int view: 1
    onAssignmentsChanged: lines.requestPaint()
    property var assignments: ({})     // "G8" → {label, system | macro, custom}
    property string selected: ""
    property bool shiftLayer: false     // G-Shift layer: unassigned callouts are greyed
    property bool callouts: true
    property color primary: "#3a3c42"
    property color logo: "#3a3c42"
    signal buttonClicked(string button)

    // Button hot spots in drawing units (MouseArt: top 240 × 420, side 420 × 220),
    // and which side of the drawing each callout sits on.
    readonly property var topButtons: [
        { id: "G1", x: 72, y: 75, w: 36, h: 120, side: "left" },
        { id: "G2", x: 158, y: 61, w: 42, h: 126, side: "right" },
        { id: "G3", x: 118, y: 92, w: 27, h: 62, side: "right" },
        { id: "G11", x: 105, y: 111, w: 12, h: 19, side: "left" },
        { id: "G10", x: 146, y: 111, w: 12, h: 19, side: "right" },
        { id: "G9", x: 123, y: 185, w: 22, h: 21, side: "right" },
        { id: "G8", x: 46, y: 103, w: 17, h: 41, side: "left" },
        { id: "G7", x: 43, y: 149, w: 20, h: 44, side: "left" }
    ]
    readonly property var sideButtons: [
        { id: "G5", x: 149, y: 112, w: 55, h: 23, side: "left" },
        { id: "G4", x: 209, y: 113, w: 54, h: 21, side: "right" },
        { id: "G6", x: 93, y: 129, w: 45, h: 32, side: "left" }
    ]
    readonly property var buttons: view === 1 ? topButtons : sideButtons
    readonly property real dw: view === 1 ? 240 : 420
    readonly property real dh: view === 1 ? 420 : 220
    readonly property real calloutWidth: callouts ? 190 : 0
    readonly property real s: Math.min((width - 2 * calloutWidth - 40) / dw, (height - 20) / dh)
    readonly property real ox: (width - dw * s) / 2
    readonly property real oy: (height - dh * s) / 2

    function isDpi(b) {
        var a = assignments[b]
        return a && a.system && a.system.indexOf("dpi") === 0
    }

    onViewChanged: lines.requestPaint()
    onSelectedChanged: lines.requestPaint()
    onShiftLayerChanged: lines.requestPaint()
    onWidthChanged: lines.requestPaint()
    onHeightChanged: lines.requestPaint()

    Item {
        id: body
        x: canvas.ox; y: canvas.oy
        width: canvas.dw * canvas.s; height: canvas.dh * canvas.s

        MouseArt {
            view: canvas.view
            primary: canvas.primary
            logo: canvas.logo
            selected: canvas.selected
            selectColor: canvas.shiftLayer ? Theme.bad : Theme.accent
            buttons: canvas.buttons
            transform: Scale { xScale: canvas.s; yScale: canvas.s }
        }

        // click a button on the drawing
        Repeater {
            model: canvas.buttons
            delegate: MouseArea {
                required property var modelData
                x: modelData.x * canvas.s; y: modelData.y * canvas.s
                width: modelData.w * canvas.s; height: modelData.h * canvas.s
                enabled: canvas.callouts
                cursorShape: Qt.PointingHandCursor
                onClicked: canvas.buttonClicked(modelData.id)
            }
        }
    }

    // callout lines
    Canvas {
        id: lines
        anchors.fill: parent
        visible: canvas.callouts
        onPaint: {
            var c = getContext("2d")
            c.reset()
            for (var i = 0; i < canvas.buttons.length; i++) {
                var b = canvas.buttons[i]
                var label = labels.itemAt(i)
                if (!label) continue
                var bx = canvas.ox + (b.x + b.w / 2) * canvas.s
                var by = canvas.oy + (b.y + b.h / 2) * canvas.s
                var lx = b.side === "left" ? label.x + label.width : label.x
                var ly = label.y + label.height / 2
                var info = canvas.assignments[b.id] || {}
                c.strokeStyle = b.id === canvas.selected ? (canvas.shiftLayer ? "#f54155" : "#1196ff")
                              : (info.unassigned ? "rgba(255,255,255,0.10)" : "rgba(255,255,255,0.28)")
                c.lineWidth = 1
                c.beginPath(); c.moveTo(lx, ly)
                c.lineTo(b.side === "left" ? lx + 16 : lx - 16, ly)
                c.lineTo(bx, by); c.stroke()
                c.fillStyle = c.strokeStyle
                c.beginPath(); c.arc(bx, by, 2.5, 0, Math.PI * 2); c.fill()
            }
        }
    }

    // callout labels, stacked down each side
    Repeater {
        id: labels
        model: canvas.callouts ? canvas.buttons : []
        onItemAdded: lines.requestPaint()
        delegate: Rectangle {
            id: callout
            required property var modelData
            required property int index
            readonly property var info: canvas.assignments[modelData.id] || {}
            readonly property bool chosen: canvas.selected === modelData.id
            readonly property var sameSide: canvas.buttons.filter(b => b.side === modelData.side)
                                                .sort((a, b) => (a.y + a.h / 2) - (b.y + b.h / 2)).map(b => b.id)
            readonly property int slot: sameSide.indexOf(modelData.id)
            width: canvas.calloutWidth - 20
            height: 48
            x: modelData.side === "left" ? 10 : canvas.width - width - 10
            y: canvas.height / 2 - sameSide.length * 30 + slot * 60
            onYChanged: lines.requestPaint()
            radius: 4
            opacity: info.unassigned && !chosen ? 0.4 : 1
            color: chosen ? (canvas.shiftLayer ? Qt.rgba(245 / 255, 65 / 255, 85 / 255, 0.16) : Qt.rgba(17 / 255, 150 / 255, 1, 0.16))
                          : (area.containsMouse ? Theme.panelRaised : Theme.panel)
            border.color: chosen ? (canvas.shiftLayer ? Theme.bad : Theme.accent) : Theme.line
            Column {
                anchors.verticalCenter: parent.verticalCenter
                anchors.left: parent.left; anchors.leftMargin: 12
                anchors.right: parent.right; anchors.rightMargin: 10
                spacing: 2
                Text {
                    text: callout.modelData.id + (callout.info.native && !callout.info.custom ? "" : (callout.info.custom ? "  ·  custom" : ""))
                    color: Theme.muted
                    font.family: Theme.font; font.pixelSize: 10; font.weight: Font.DemiBold
                }
                Text {
                    width: parent.width
                    elide: Text.ElideRight
                    text: callout.info.label || "—"
                    color: callout.info.unassigned ? Theme.muted
                         : callout.info.system === "g_shift" ? Theme.bad
                         : canvas.isDpi(callout.modelData.id) ? Theme.dpi
                         : (callout.info.macro ? Theme.secondary : Theme.text)
                    font.family: Theme.font; font.pixelSize: 13; font.weight: Font.DemiBold
                }
            }
            MouseArea {
                id: area
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: canvas.buttonClicked(callout.modelData.id)
            }
        }
    }
}
