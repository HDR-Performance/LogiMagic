import QtQuick

// Simple line icons drawn on a 24-unit grid (our own artwork).
Canvas {
    id: icon
    property string name
    property real size: 24
    property color color: Theme.text
    width: size; height: size
    onNameChanged: requestPaint()
    onColorChanged: requestPaint()

    onPaint: {
        var c = getContext("2d")
        c.reset()
        c.scale(size / 24, size / 24)
        c.strokeStyle = color
        c.fillStyle = color
        c.lineWidth = 1.7
        c.lineCap = "round"
        c.lineJoin = "round"
        c.beginPath()
        switch (name) {
        case "back":
            c.moveTo(19, 12); c.lineTo(5, 12); c.moveTo(11, 6); c.lineTo(5, 12); c.lineTo(11, 18)
            break
        case "sensitivity":   // gauge
            c.arc(12, 14, 8, Math.PI * 0.85, Math.PI * 2.15)
            c.moveTo(12, 14); c.lineTo(16.5, 9.5)
            c.stroke(); c.beginPath(); c.arc(12, 14, 1.6, 0, Math.PI * 2); c.fill()
            return
        case "assignments":   // grid of keys with a plus
            c.rect(3.5, 3.5, 7, 7); c.rect(13.5, 3.5, 7, 7); c.rect(3.5, 13.5, 7, 7)
            c.moveTo(17, 13.5); c.lineTo(17, 20.5); c.moveTo(13.5, 17); c.lineTo(20.5, 17)
            break
        case "lighting":      // sun-like burst
            c.arc(12, 12, 4, 0, Math.PI * 2)
            for (var i = 0; i < 8; i++) {
                var a = i * Math.PI / 4
                c.moveTo(12 + Math.cos(a) * 6.5, 12 + Math.sin(a) * 6.5)
                c.lineTo(12 + Math.cos(a) * 9.5, 12 + Math.sin(a) * 9.5)
            }
            break
        case "gamemode":      // joystick
            c.rect(4, 15, 16, 5); c.moveTo(12, 15); c.lineTo(12, 8)
            c.stroke(); c.beginPath(); c.arc(12, 6, 2.6, 0, Math.PI * 2); c.fill()
            return
        case "settings":      // gear
            for (var k = 0; k < 8; k++) {
                var b = k * Math.PI / 4
                c.moveTo(12 + Math.cos(b) * 6.5, 12 + Math.sin(b) * 6.5)
                c.lineTo(12 + Math.cos(b) * 9, 12 + Math.sin(b) * 9)
            }
            c.moveTo(18.5, 12); c.arc(12, 12, 6.5, 0, Math.PI * 2)
            c.moveTo(14.5, 12); c.arc(12, 12, 2.5, 0, Math.PI * 2)
            break
        case "macro":         // play in a box
            c.rect(3.5, 5, 17, 14); c.stroke(); c.beginPath()
            c.moveTo(10, 9); c.lineTo(15.5, 12); c.lineTo(10, 15); c.closePath(); c.fill()
            return
        case "plug":          // MCP connection
            c.moveTo(9, 3); c.lineTo(9, 7); c.moveTo(15, 3); c.lineTo(15, 7)
            c.moveTo(6, 7); c.lineTo(18, 7); c.lineTo(18, 11)
            c.quadraticCurveTo(18, 16, 12, 16); c.quadraticCurveTo(6, 16, 6, 11); c.closePath()
            c.moveTo(12, 16); c.lineTo(12, 21)
            break
        case "info":
            c.arc(12, 12, 9, 0, Math.PI * 2); c.moveTo(12, 11); c.lineTo(12, 17)
            c.stroke(); c.beginPath(); c.arc(12, 7.5, 1.2, 0, Math.PI * 2); c.fill()
            return
        case "copy":
            c.rect(8, 8, 12, 12); c.moveTo(16, 8); c.lineTo(16, 4); c.lineTo(4, 4); c.lineTo(4, 16); c.lineTo(8, 16)
            break
        case "battery":
            c.rect(3, 7, 16, 10); c.moveTo(21, 10); c.lineTo(21, 14)
            break
        }
        c.stroke()
    }
}
