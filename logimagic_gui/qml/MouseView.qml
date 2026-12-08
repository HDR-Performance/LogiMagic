import QtQuick

// A simple drawing of a mouse with its two lit zones (our own artwork).
Item {
    id: view
    property QtObject theme
    property color primary: "#30333b"
    property color logo: "#30333b"
    readonly property real s: Math.min(width / 200, height / 320)
    implicitWidth: 200
    implicitHeight: 320

    Rectangle {
        anchors.centerIn: parent
        width: 190 * view.s; height: 300 * view.s; radius: 95 * view.s
        color: "#1a1c22"
        border.color: view.theme ? view.theme.line : "#2b2f37"

        // split between the two main buttons
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 6 * view.s
            width: 2 * view.s; height: 110 * view.s
            color: "#2b2f37"
        }
        // scroll wheel
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 40 * view.s
            width: 16 * view.s; height: 40 * view.s; radius: 8 * view.s
            color: "#2b2f37"
        }
        // primary light strip
        Rectangle {
            x: parent.width - 26 * view.s; y: 110 * view.s
            width: 8 * view.s; height: 110 * view.s; radius: 4 * view.s
            color: view.primary
        }
        Rectangle {
            x: parent.width - 34 * view.s; y: 100 * view.s
            width: 24 * view.s; height: 130 * view.s; radius: 12 * view.s
            color: view.primary
            opacity: 0.15
        }
        // logo ring
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 200 * view.s
            width: 42 * view.s; height: 42 * view.s; radius: 21 * view.s
            color: "transparent"
            border.width: 4 * view.s
            border.color: view.logo
        }
    }
}
