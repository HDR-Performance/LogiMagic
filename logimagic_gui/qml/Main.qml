import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    width: 1200
    height: 820
    minimumWidth: 980
    minimumHeight: 700
    visible: true
    title: "LogiMagic"
    color: theme.background

    property int currentTab: 0

    QtObject {
        id: theme
        readonly property color background: "#0d0e11"
        readonly property color panel: "#17191e"
        readonly property color panelRaised: "#20232a"
        readonly property color line: "#2b2f37"
        readonly property color text: "#eceef2"
        readonly property color muted: "#8b919c"
        readonly property color accent: "#4cc2ff"
        readonly property color good: "#3ecf8e"
        readonly property color warn: "#f5a524"
        readonly property color bad: "#f2555a"
        readonly property int radius: 10
        readonly property string font: "Inter, Noto Sans, sans-serif"
    }

    header: Rectangle {
        height: 64
        color: theme.background

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 28
            anchors.rightMargin: 28
            spacing: 28

            Text {
                text: "LogiMagic"
                color: theme.text
                font.family: theme.font
                font.pixelSize: 22
                font.weight: Font.DemiBold
            }

            Repeater {
                model: ["Devices", "Macro Dev"]
                delegate: Item {
                    required property string modelData
                    required property int index
                    implicitWidth: label.implicitWidth
                    implicitHeight: 64

                    Text {
                        id: label
                        anchors.centerIn: parent
                        text: modelData
                        color: window.currentTab === index ? theme.text : theme.muted
                        font.family: theme.font
                        font.pixelSize: 15
                        font.weight: Font.Medium
                    }
                    Rectangle {
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: 12
                        width: parent.width
                        height: 2
                        radius: 1
                        color: theme.accent
                        visible: window.currentTab === index
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { window.currentTab = index; if (index === 0) backend.closeDevice() }
                    }
                }
            }

            Item { Layout.fillWidth: true }

            Row {
                spacing: 8
                Rectangle {
                    width: 8; height: 8; radius: 4
                    anchors.verticalCenter: parent.verticalCenter
                    color: backend.connected ? theme.good : theme.bad
                }
                Text {
                    text: backend.connected ? "Service connected" : "Service not running"
                    color: theme.muted
                    font.family: theme.font
                    font.pixelSize: 13
                }
            }
        }
    }

    StackLayout {
        anchors.fill: parent
        anchors.margins: 24
        anchors.topMargin: 8
        currentIndex: window.currentTab

        StackLayout {
            currentIndex: backend.lightDevice === "" ? 0 : 1
            DevicesPage { theme: theme }
            DevicePage { theme: theme; onBack: backend.closeDevice() }
        }
        MacroDev { theme: theme }
    }
}
