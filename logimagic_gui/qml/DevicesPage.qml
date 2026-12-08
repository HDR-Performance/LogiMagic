import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    required property QtObject theme

    Flow {
        anchors.fill: parent
        spacing: 20

        Repeater {
            model: backend.devices
            delegate: Rectangle {
                id: card
                required property var modelData
                readonly property string deviceId: modelData.id
                width: 340
                height: 200
                radius: page.theme.radius
                color: openArea.containsMouse && modelData.connected ? page.theme.panelRaised : page.theme.panel
                border.color: page.theme.line

                MouseArea {
                    id: openArea
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: card.modelData.connected
                    cursorShape: Qt.PointingHandCursor
                    onClicked: backend.openDevice(card.deviceId)
                }

                Column {
                    anchors.fill: parent
                    anchors.margins: 22
                    spacing: 14

                    Text {
                        text: modelData.name
                        color: page.theme.text
                        font.family: page.theme.font
                        font.pixelSize: 20
                        font.weight: Font.DemiBold
                    }
                    Text {
                        text: modelData.connected ? "Connected" : "Not found"
                        color: modelData.connected ? page.theme.good : page.theme.muted
                        font.family: page.theme.font
                        font.pixelSize: 13
                    }
                    Text {
                        text: "Quick colour · click the card to customize"
                        color: page.theme.muted
                        font.family: page.theme.font
                        font.pixelSize: 12
                        font.capitalization: Font.AllUppercase
                        font.letterSpacing: 1
                    }
                    Row {
                        spacing: 10
                        enabled: card.modelData.connected
                        opacity: enabled ? 1 : 0.35
                        Repeater {
                            model: ["ff3030", "ff9f1a", "3ecf5a", "4cc2ff", "9a5cff", "ffffff"]
                            delegate: Rectangle {
                                required property string modelData
                                width: 28; height: 28; radius: 14
                                color: "#" + modelData
                                border.color: page.theme.line
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: backend.setColor(card.deviceId, modelData)
                                }
                            }
                        }
                        Rectangle {
                            width: 44; height: 28; radius: 14
                            color: page.theme.panelRaised
                            Text {
                                anchors.centerIn: parent
                                text: "Off"
                                color: page.theme.text
                                font.family: page.theme.font
                                font.pixelSize: 12
                            }
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: backend.setColor(card.deviceId, "off")
                            }
                        }
                    }
                }
            }
        }
    }
}
