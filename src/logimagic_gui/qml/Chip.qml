import QtQuick

// Pill button used for choices (effects, zones, report rates).
Rectangle {
    id: chip
    property string label
    property bool on: false
    property color onColor: Theme.accent
    signal clicked
    implicitWidth: chipText.implicitWidth + 26
    implicitHeight: 32
    radius: 16
    color: on ? onColor : (area.containsMouse ? Theme.panelRaised : "transparent")
    border.color: on ? onColor : Theme.lineHigh
    opacity: enabled ? 1 : 0.4
    Text {
        id: chipText
        anchors.centerIn: parent
        text: chip.label
        color: chip.on ? Theme.accentText : Theme.textSoft
        font.family: Theme.font
        font.pixelSize: 12
        font.weight: Font.DemiBold
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: chip.clicked()
    }
}
