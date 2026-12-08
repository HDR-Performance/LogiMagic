import QtQuick
import QtQuick.Layouts

// Title and subtitle on the left, a control on the right (G HUB settings rows).
Rectangle {
    id: row
    property string title
    property string subtitle
    default property alias control: slot.data
    Layout.fillWidth: true
    implicitHeight: Math.max(64, texts.implicitHeight + 28)
    color: "transparent"
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
    Column {
        id: texts
        anchors.left: parent.left
        anchors.right: slot.left
        anchors.rightMargin: 24
        anchors.verticalCenter: parent.verticalCenter
        spacing: 4
        Text {
            text: row.title
            color: Theme.text
            font.family: Theme.font
            font.pixelSize: 14
            font.weight: Font.DemiBold
            width: parent.width
            wrapMode: Text.Wrap
        }
        Text {
            text: row.subtitle
            visible: text !== ""
            color: Theme.muted
            font.family: Theme.font
            font.pixelSize: 12
            width: parent.width
            wrapMode: Text.Wrap
        }
    }
    Item {
        id: slot
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        implicitWidth: childrenRect.width
        implicitHeight: childrenRect.height
        width: childrenRect.width
        height: childrenRect.height
    }
}
