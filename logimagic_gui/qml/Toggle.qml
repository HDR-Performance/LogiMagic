import QtQuick

// On/off switch in G HUB's style.
Item {
    id: toggle
    property bool checked: false
    signal toggled(bool value)
    implicitWidth: 40
    implicitHeight: 22
    opacity: enabled ? 1 : 0.4
    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: toggle.checked ? Theme.accent : Theme.panelRaised
        border.color: toggle.checked ? Theme.accent : Theme.lineHigh
        Rectangle {
            width: 16; height: 16; radius: 8
            anchors.verticalCenter: parent.verticalCenter
            x: toggle.checked ? parent.width - width - 3 : 3
            color: "#ffffff"
            Behavior on x { NumberAnimation { duration: 120 } }
        }
    }
    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: toggle.toggled(!toggle.checked)
    }
}
