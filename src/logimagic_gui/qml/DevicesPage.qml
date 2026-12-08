import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Home screen: one large card per device with a live preview and quick buttons.
Item {
    id: page
    property QtObject theme: Theme
    signal open(string id, string section)

    property bool listView: false

    readonly property int count: Math.max(1, backend.devices.length)
    readonly property real gridCardWidth: Math.min(780, (width - 80 - (count - 1) * 24) / count)
    readonly property real cardWidth: listView ? Math.min(1120, width - 80) : gridCardWidth
    readonly property real cardHeight: listView ? 172 : Math.min(640, deviceScroll.height - 24)

    component Quick: Rectangle {
        id: quick
        property string label
        signal clicked
        implicitWidth: quickText.implicitWidth + 30
        implicitHeight: 36
        radius: 18
        color: quickArea.containsMouse && enabled ? page.theme.accent : page.theme.panelRaised
        opacity: enabled ? 1 : 0.4
        Text {
            id: quickText
            anchors.centerIn: parent
            text: quick.label
            color: page.theme.text
            font.family: page.theme.font
            font.pixelSize: 13
            font.weight: Font.DemiBold
        }
        MouseArea {
            id: quickArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: quick.clicked()
        }
    }

    Item {
        anchors.centerIn: parent
        visible: backend.devices.length === 0
        Text { anchors.centerIn: parent; text: "Connect your Logitech G gear"; color: Theme.muted; font.family: Theme.font; font.pixelSize: 18 }
    }

    Row {
        id: viewControls
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.margins: 20
        spacing: 8
        visible: backend.devices.length > 0

        GButton { label: "Grid"; primary: !page.listView; onClicked: page.listView = false }
        GButton { label: "List"; primary: page.listView; onClicked: page.listView = true }
    }

    Flickable {
        id: deviceScroll
        anchors.top: viewControls.bottom
        anchors.topMargin: 12
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        clip: true
        contentHeight: Math.max(height, cards.height + 24)
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        Grid {
            id: cards
            x: (deviceScroll.width - width) / 2
            y: Math.max(12, (deviceScroll.height - height) / 2)
            columns: page.listView ? 1 : page.count
            spacing: page.listView ? 12 : 24

            Repeater {
                model: backend.devices
                delegate: Rectangle {
                    id: card
                    required property var modelData
                    readonly property string deviceId: modelData.id
                    readonly property bool isMouse: deviceId === "g502"
                    width: page.cardWidth
                    height: page.cardHeight
                    radius: 8
                    color: hover.containsMouse && modelData.connected ? page.theme.panelRaised : page.theme.panel
                    border.color: hover.containsMouse ? page.theme.accent : page.theme.line
                    opacity: modelData.connected ? 1 : 0.5

                    MouseArea {
                        id: hover
                        anchors.fill: parent
                        hoverEnabled: true
                        enabled: card.modelData.connected
                        cursorShape: Qt.PointingHandCursor
                        onClicked: page.open(card.deviceId, "")
                    }

                    GridLayout {
                        anchors.fill: parent
                        anchors.margins: 28
                        columns: page.listView ? 3 : 1
                        columnSpacing: 20
                        rowSpacing: 6

                        ColumnLayout {
                            Layout.preferredWidth: page.listView ? 198 : card.width - 56
                            Layout.fillWidth: !page.listView
                            spacing: 4

                            Text {
                                Layout.fillWidth: true
                                text: card.modelData.name
                                elide: Text.ElideRight
                                color: page.theme.text
                                font.family: page.theme.font
                                font.pixelSize: 26
                                font.weight: Font.DemiBold
                            }
                            Text {
                                text: card.modelData.connected ? "Connected" : "Not connected"
                                color: card.modelData.connected ? page.theme.good : page.theme.muted
                                font.family: page.theme.font
                                font.pixelSize: 13
                            }
                        }

                        // live preview in the device's saved colours
                        Item {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            KeyboardView {
                                anchors.fill: parent
                                anchors.topMargin: 10
                                anchors.bottomMargin: 10
                                visible: !card.isMouse
                                interactive: false
                                theme: page.theme
                                keys: backend.layoutFor(card.deviceId)
                                colors: { backend.testInputLeft; return backend.previewColors(card.deviceId) }
                            }
                            MouseCanvas {
                                anchors.fill: parent
                                anchors.margins: 10
                                visible: card.isMouse
                                callouts: false
                                primary: { backend.testInputLeft; return backend.previewZone("g502", "primary") }
                                logo: { backend.testInputLeft; return backend.previewZone("g502", "logo") }
                            }
                        }

                        Flow {
                            Layout.preferredWidth: page.listView ? 400 : card.width - 56
                            Layout.maximumWidth: page.listView ? card.width * 0.43 : card.width - 56
                            spacing: 8
                            enabled: card.modelData.connected
                            Quick { label: "Sensitivity"; visible: card.isMouse; onClicked: page.open(card.deviceId, "sensitivity") }
                            Quick { label: "Assignments"; onClicked: page.open(card.deviceId, "assignments") }
                            Quick { label: "LIGHTSYNC"; onClicked: page.open(card.deviceId, "lighting") }
                            Quick { label: "Settings"; onClicked: page.open(card.deviceId, "settings") }
                        }
                    }
                }
            }
        }
    }
}
