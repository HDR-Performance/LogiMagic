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
    property bool callouts: true
    property color primary: "#3a3c42"
    property color logo: "#3a3c42"
    signal buttonClicked(string button)

    // Button hot spots in drawing units (top view 240 × 360, side view 380 × 220),
    // and which side of the drawing each callout sits on.
    readonly property var topButtons: [
        { id: "G1", x: 72, y: 60, w: 40, h: 90, side: "left" },
        { id: "G2", x: 128, y: 60, w: 40, h: 90, side: "right" },
        { id: "G3", x: 112, y: 52, w: 16, h: 44, side: "right" },
        { id: "G10", x: 128, y: 70, w: 6, h: 18, side: "right" },
        { id: "G11", x: 106, y: 70, w: 6, h: 18, side: "left" },
        { id: "G9", x: 112, y: 104, w: 16, h: 14, side: "right" },
        { id: "G8", x: 52, y: 62, w: 14, h: 30, side: "left" },
        { id: "G7", x: 52, y: 98, w: 14, h: 30, side: "left" }
    ]
    readonly property var sideButtons: [
        { id: "G5", x: 120, y: 92, w: 58, h: 18, side: "left" },
        { id: "G4", x: 184, y: 92, w: 58, h: 18, side: "right" },
        { id: "G6", x: 78, y: 104, w: 26, h: 26, side: "left" }
    ]
    readonly property var buttons: view === 1 ? topButtons : sideButtons
    readonly property real dw: view === 1 ? 240 : 380
    readonly property real dh: view === 1 ? 360 : 220
    readonly property real calloutWidth: callouts ? 190 : 0
    readonly property real s: Math.min((width - 2 * calloutWidth - 40) / dw, (height - 20) / dh)
    readonly property real ox: (width - dw * s) / 2
    readonly property real oy: (height - dh * s) / 2

    function isDpi(b) {
        var a = assignments[b]
        return a && a.system && a.system.indexOf("dpi") === 0
    }

    onViewChanged: { body.requestPaint(); lines.requestPaint() }
    onSelectedChanged: { body.requestPaint(); lines.requestPaint() }
    onPrimaryChanged: body.requestPaint()
    onLogoChanged: body.requestPaint()
    onWidthChanged: lines.requestPaint()
    onHeightChanged: lines.requestPaint()

    Canvas {
        id: body
        x: canvas.ox; y: canvas.oy
        width: canvas.dw * canvas.s; height: canvas.dh * canvas.s
        onWidthChanged: requestPaint()
        onPaint: {
            var c = getContext("2d")
            c.reset()
            c.scale(canvas.s, canvas.s)
            c.lineJoin = "round"
            var shell = c.createLinearGradient(0, 0, canvas.dw, canvas.dh)
            shell.addColorStop(0, "#2a2b30"); shell.addColorStop(1, "#151619")
            c.fillStyle = shell
            c.strokeStyle = "#4a4c54"
            c.lineWidth = 1.5
            if (canvas.view === 1) {
                // outline: two front prongs, a thumb flare on the left, round palm
                c.beginPath()
                c.moveTo(74, 40)
                c.bezierCurveTo(86, 22, 108, 16, 120, 16)
                c.bezierCurveTo(132, 16, 154, 22, 166, 40)
                c.bezierCurveTo(176, 90, 184, 150, 186, 200)
                c.bezierCurveTo(190, 280, 168, 344, 122, 346)
                c.bezierCurveTo(84, 348, 60, 320, 50, 286)
                c.bezierCurveTo(28, 276, 16, 238, 22, 206)
                c.bezierCurveTo(28, 180, 44, 168, 52, 156)
                c.bezierCurveTo(50, 110, 60, 64, 74, 40)
                c.closePath(); c.fill(); c.stroke()
                // main button split and the button edges
                c.strokeStyle = "#0a0a0b"; c.lineWidth = 3
                c.beginPath(); c.moveTo(120, 18); c.lineTo(120, 150)
                c.moveTo(56, 156); c.bezierCurveTo(90, 164, 150, 164, 182, 156); c.stroke()
                // G7 / G8 / G9 buttons
                c.fillStyle = "#1d1e22"; c.strokeStyle = "#55575f"; c.lineWidth = 1.2
                function key(x, y, w, h, r) {
                    c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r)
                    c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r)
                    c.arcTo(x, y, x + w, y, r); c.closePath(); c.fill(); c.stroke()
                }
                key(52, 62, 14, 30, 5); key(52, 98, 14, 30, 5); key(112, 104, 16, 14, 4)
                // scroll wheel
                var wheel = c.createLinearGradient(0, 52, 0, 96)
                wheel.addColorStop(0, "#6a6d75"); wheel.addColorStop(0.5, "#a3a6ae"); wheel.addColorStop(1, "#5b5e66")
                c.fillStyle = wheel; key(112, 52, 16, 44, 7)
                c.strokeStyle = "#2b2d32"; c.lineWidth = 1
                for (var g = 58; g < 92; g += 5) { c.beginPath(); c.moveTo(114, g); c.lineTo(126, g); c.stroke() }
                // primary zone: three DPI lights by the thumb; logo ring on the palm
                c.fillStyle = canvas.primary
                for (var i = 0; i < 3; i++) key(36 + i * 2, 196 + i * 14, 8, 10, 3)
                c.strokeStyle = canvas.logo; c.lineWidth = 4
                c.beginPath(); c.arc(122, 262, 17, 0, Math.PI * 2); c.stroke()
                c.beginPath(); c.moveTo(114, 262); c.lineTo(122, 252); c.lineTo(130, 262); c.stroke()
            } else {
                // left side: front at the left, hump, palm rest, flat base
                c.beginPath()
                c.moveTo(30, 150)
                c.bezierCurveTo(24, 110, 60, 70, 120, 56)
                c.bezierCurveTo(190, 40, 270, 46, 320, 86)
                c.bezierCurveTo(352, 112, 360, 150, 344, 172)
                c.lineTo(60, 178)
                c.bezierCurveTo(40, 176, 32, 166, 30, 150)
                c.closePath(); c.fill(); c.stroke()
                // thumb rest groove
                c.strokeStyle = "#0a0a0b"; c.lineWidth = 3
                c.beginPath(); c.moveTo(70, 140); c.bezierCurveTo(150, 128, 250, 128, 320, 140); c.stroke()
                c.fillStyle = "#1d1e22"; c.strokeStyle = "#55575f"; c.lineWidth = 1.2
                function side(x, y, w, h, r) {
                    c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r)
                    c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r)
                    c.arcTo(x, y, x + w, y, r); c.closePath(); c.fill(); c.stroke()
                }
                side(120, 92, 58, 18, 8); side(184, 92, 58, 18, 8); side(78, 104, 26, 26, 8)
                c.fillStyle = canvas.primary
                for (var j = 0; j < 3; j++) side(132 + j * 16, 74, 10, 6, 2)
            }
            // highlight the selected button
            for (var n = 0; n < canvas.buttons.length; n++) {
                var b = canvas.buttons[n]
                if (b.id !== canvas.selected) continue
                c.strokeStyle = "#1196ff"; c.lineWidth = 2.5
                c.beginPath(); c.rect(b.x - 3, b.y - 3, b.w + 6, b.h + 6); c.stroke()
            }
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
                c.strokeStyle = b.id === canvas.selected ? "#1196ff" : "rgba(255,255,255,0.28)"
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
            color: chosen ? Qt.rgba(17 / 255, 150 / 255, 1, 0.16) : (area.containsMouse ? Theme.panelRaised : Theme.panel)
            border.color: chosen ? Theme.accent : Theme.line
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
                    color: canvas.isDpi(callout.modelData.id) ? Theme.dpi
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
