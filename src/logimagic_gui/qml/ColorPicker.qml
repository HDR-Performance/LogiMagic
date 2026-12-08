import QtQuick
import QtQuick.Controls

// Hue/saturation/value colour picker with a hex field and preset swatches.
Column {
    id: picker
    property QtObject theme
    property color color: "#ff3030"
    signal picked(color value)

    property real hue: color.hsvHue < 0 ? 0 : color.hsvHue
    property real sat: color.hsvSaturation
    property real val: color.hsvValue
    spacing: 12
    width: 300

    function choose(h, s, v) {
        hue = h; sat = s; val = v
        color = Qt.hsva(h, s, v, 1)
        picked(color)
    }

    Row {
        spacing: 12
        Rectangle {
            id: square
            width: 256; height: 150; radius: 6
            color: Qt.hsva(picker.hue, 1, 1, 1)
            Rectangle {
                anchors.fill: parent; radius: 6
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#ffffffff" }
                    GradientStop { position: 1; color: "#00ffffff" }
                }
            }
            Rectangle {
                anchors.fill: parent; radius: 6
                gradient: Gradient {
                    GradientStop { position: 0; color: "#00000000" }
                    GradientStop { position: 1; color: "#ff000000" }
                }
            }
            Rectangle {
                x: picker.sat * square.width - 7
                y: (1 - picker.val) * square.height - 7
                width: 14; height: 14; radius: 7
                color: "transparent"
                border.color: "white"; border.width: 2
            }
            MouseArea {
                anchors.fill: parent
                function update(mouse) {
                    picker.choose(picker.hue,
                                  Math.max(0, Math.min(1, mouse.x / width)),
                                  1 - Math.max(0, Math.min(1, mouse.y / height)))
                }
                onPressed: (mouse) => update(mouse)
                onPositionChanged: (mouse) => update(mouse)
            }
        }
        Rectangle {
            id: hueBar
            width: 18; height: 150; radius: 9
            gradient: Gradient {
                GradientStop { position: 0.000; color: "#ff0000" }
                GradientStop { position: 0.167; color: "#ffff00" }
                GradientStop { position: 0.333; color: "#00ff00" }
                GradientStop { position: 0.500; color: "#00ffff" }
                GradientStop { position: 0.667; color: "#0000ff" }
                GradientStop { position: 0.833; color: "#ff00ff" }
                GradientStop { position: 1.000; color: "#ff0000" }
            }
            Rectangle {
                y: picker.hue * hueBar.height - 4
                width: hueBar.width; height: 8; radius: 4
                color: "transparent"; border.color: "white"; border.width: 2
            }
            MouseArea {
                anchors.fill: parent
                function update(mouse) {
                    picker.choose(Math.max(0, Math.min(0.999, mouse.y / height)),
                                  Math.max(picker.sat, 0.01), Math.max(picker.val, 0.01))
                }
                onPressed: (mouse) => update(mouse)
                onPositionChanged: (mouse) => update(mouse)
            }
        }
    }

    Row {
        spacing: 10
        Rectangle {
            width: 34; height: 34; radius: 17
            color: picker.color
            border.color: picker.theme.line
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: "#"
            color: picker.theme.muted
            font.pixelSize: 15
        }
        TextField {
            id: hexField
            width: 100
            text: picker.color.toString().slice(1).toUpperCase()
            color: picker.theme.text
            font.pixelSize: 15
            maximumLength: 6
            validator: RegularExpressionValidator { regularExpression: /[0-9a-fA-F]{0,6}/ }
            background: Rectangle { color: picker.theme.background; radius: 6; border.color: picker.theme.line }
            onEditingFinished: if (text.length === 6) {
                var c = Qt.color("#" + text)
                picker.choose(c.hsvHue < 0 ? 0 : c.hsvHue, c.hsvSaturation, c.hsvValue)
            }
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: "R " + Math.round(picker.color.r * 255) + "  G " + Math.round(picker.color.g * 255)
                  + "  B " + Math.round(picker.color.b * 255)
            color: picker.theme.muted
            font.pixelSize: 12
        }
    }

    Row {
        spacing: 10
        Repeater {
            model: ["#ff3030", "#ff9f1a", "#ffe03a", "#3ecf5a", "#4cc2ff", "#2a5cff", "#9a5cff", "#ff4fd8", "#ffffff"]
            delegate: Rectangle {
                required property string modelData
                width: 24; height: 24; radius: 12
                color: modelData
                border.color: picker.theme.line
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        var c = Qt.color(modelData)
                        picker.choose(c.hsvHue < 0 ? 0 : c.hsvHue, c.hsvSaturation, c.hsvValue)
                    }
                }
            }
        }
    }
}
