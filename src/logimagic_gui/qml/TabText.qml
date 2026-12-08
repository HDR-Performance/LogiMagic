import QtQuick

// Underlined text tab (PRESETS / FREESTYLE, MACROS / SYSTEM).
Text {
    id: tab
    property bool active
    signal clicked
    color: active ? Theme.text : Theme.muted
    font.family: Theme.font
    font.pixelSize: 13
    font.weight: Font.DemiBold
    font.capitalization: Font.AllUppercase
    font.letterSpacing: 0.8
    Rectangle {
        anchors.top: parent.bottom; anchors.topMargin: 6
        width: parent.width; height: 2; color: Theme.accent
        visible: tab.active
    }
    MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: tab.clicked() }
}
