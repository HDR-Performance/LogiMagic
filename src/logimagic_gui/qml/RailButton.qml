import QtQuick
import QtQuick.Controls

// Icon button for the device page's left rail.
Item {
    id: rail
    property string icon       // name drawn by Icon.qml
    property string tip
    property bool active: false
    signal clicked
    width: 56; height: 56
    opacity: enabled ? 1 : 0.3
    Rectangle {
        anchors.fill: parent
        anchors.margins: 4
        radius: 6
        color: rail.active ? Qt.rgba(17 / 255, 150 / 255, 1, 0.18) : (area.containsMouse ? Theme.panelRaised : "transparent")
    }
    Rectangle {
        width: 3; height: 28; radius: 2
        anchors.verticalCenter: parent.verticalCenter
        color: Theme.accent
        visible: rail.active
    }
    Icon {
        anchors.centerIn: parent
        name: rail.icon
        size: 24
        color: rail.active ? Theme.accent : Theme.textSoft
    }
    ToolTip.visible: area.containsMouse && tip !== ""
    ToolTip.text: tip
    ToolTip.delay: 300
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: rail.clicked()
    }
}
