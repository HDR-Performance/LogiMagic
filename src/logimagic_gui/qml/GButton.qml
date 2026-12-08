import QtQuick

// Rectangular button. primary: filled blue; otherwise outlined.
Rectangle {
    id: button
    property string label
    property bool primary: false
    property bool danger: false
    signal clicked
    implicitWidth: buttonText.implicitWidth + 32
    implicitHeight: 34
    radius: 4
    color: primary ? (area.containsMouse ? Qt.lighter(Theme.accent, 1.15) : Theme.accent)
                   : (area.containsMouse ? Theme.panelRaised : "transparent")
    border.color: primary ? "transparent" : (danger ? Theme.bad : Theme.lineHigh)
    opacity: enabled ? 1 : 0.4
    Text {
        id: buttonText
        anchors.centerIn: parent
        text: button.label
        color: button.danger ? Theme.bad : Theme.text
        font.family: Theme.font
        font.pixelSize: 12
        font.weight: Font.DemiBold
        font.capitalization: Font.AllUppercase
        font.letterSpacing: 0.6
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: button.clicked()
    }
}
