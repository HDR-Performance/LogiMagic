import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    required property QtObject theme

    component Card: Rectangle {
        radius: page.theme.radius
        color: page.theme.panel
        border.color: page.theme.line
    }
    component Label: Text {
        color: page.theme.muted
        font.family: page.theme.font
        font.pixelSize: 12
        font.capitalization: Font.AllUppercase
        font.letterSpacing: 1
    }
    component Body: Text {
        color: page.theme.text
        font.family: page.theme.font
        font.pixelSize: 14
        wrapMode: Text.Wrap
    }
    component Pill: Rectangle {
        id: pill
        property string label
        property bool primary: false
        signal clicked
        implicitWidth: pillText.implicitWidth + 32
        implicitHeight: 34
        radius: 17
        color: !enabled ? page.theme.panelRaised : primary ? page.theme.accent : page.theme.panelRaised
        opacity: enabled ? 1 : 0.4
        Text {
            id: pillText
            anchors.centerIn: parent
            text: pill.label
            color: pill.primary ? "#06121a" : page.theme.text
            font.family: page.theme.font
            font.pixelSize: 13
            font.weight: Font.DemiBold
        }
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: pill.clicked()
        }
    }

    GridLayout {
        anchors.fill: parent
        columns: 3
        rowSpacing: 18
        columnSpacing: 18

        // ---- Test input switch ------------------------------------------
        Card {
            Layout.fillWidth: true
            Layout.preferredHeight: 150
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 8
                Label { text: "Test input" }
                RowLayout {
                    spacing: 12
                    Switch {
                        id: allowSwitch
                        checked: backend.testInput
                        onToggled: backend.allowInput(checked ? 600 : 0)
                    }
                    Body {
                        Layout.fillWidth: true
                        text: backend.testInput
                              ? "Allowed · turns off in " + Math.floor(backend.testInputLeft / 60) + ":"
                                + ("0" + backend.testInputLeft % 60).slice(-2)
                              : "Off"
                        color: backend.testInput ? page.theme.warn : page.theme.text
                    }
                }
                Body {
                    Layout.fillWidth: true
                    text: "Lets LogiMagic and connected agents type and click into the focused window."
                    color: page.theme.muted
                    font.pixelSize: 12
                }
            }
        }

        // ---- Button bindings --------------------------------------------
        Card {
            Layout.fillWidth: true
            Layout.preferredHeight: 150
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 8
                Label { text: "Mouse buttons" }
                Body { text: backend.bindingsText }
                Item { Layout.fillHeight: true }
                Pill {
                    label: backend.bindingsRunning ? "Stop bindings" : "Start bindings"
                    primary: !backend.bindingsRunning
                    onClicked: backend.bindingsRunning ? backend.stopBindings() : backend.startBindings()
                }
            }
        }

        // ---- Macro runner -----------------------------------------------
        Card {
            Layout.fillWidth: true
            Layout.preferredHeight: 150
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 8
                Label { text: "Run a macro" }
                RowLayout {
                    spacing: 10
                    ComboBox {
                        id: macroBox
                        Layout.fillWidth: true
                        model: backend.macros
                        textRole: "name"
                    }
                    SpinBox {
                        id: holdBox
                        from: 50; to: 10000; stepSize: 100; value: 1000
                        editable: true
                        Layout.preferredWidth: 120
                    }
                    Body { text: "ms"; color: page.theme.muted }
                }
                RowLayout {
                    spacing: 10
                    Pill {
                        label: "Type into key pad"
                        primary: true
                        enabled: backend.testInput && macroBox.currentIndex >= 0
                        onClicked: {
                            keyPad.forceActiveFocus()
                            backend.runMacro(macroBox.currentText, holdBox.value, 300)
                        }
                    }
                    Pill {
                        label: "Click in 3 s"
                        enabled: backend.testInput && macroBox.currentIndex >= 0
                        onClicked: backend.runMacro(macroBox.currentText, holdBox.value, 3000)
                    }
                    Body {
                        Layout.fillWidth: true
                        text: backend.runState
                        color: page.theme.muted
                        font.pixelSize: 12
                        elide: Text.ElideRight
                        wrapMode: Text.NoWrap
                    }
                }
            }
        }

        // ---- Keyboard pad -----------------------------------------------
        Card {
            id: keyCard
            Layout.fillWidth: true
            Layout.fillHeight: true
            border.color: keyPad.activeFocus ? page.theme.accent : page.theme.line
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 10
                RowLayout {
                    Label { text: "Keyboard pad" }
                    Item { Layout.fillWidth: true }
                    Body { text: backend.keyCount + " keys"; color: page.theme.muted; font.pixelSize: 12 }
                }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 8
                    color: page.theme.background
                    Item {
                        id: keyPad
                        anchors.fill: parent
                        focus: true
                        Keys.onPressed: (event) => {
                            backend.keyEvent(event.key, event.text, true, event.isAutoRepeat)
                            event.accepted = true
                        }
                        Keys.onReleased: (event) => {
                            backend.keyEvent(event.key, event.text, false, event.isAutoRepeat)
                            event.accepted = true
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: keyPad.forceActiveFocus()
                        }
                    }
                    Text {
                        anchors.fill: parent
                        anchors.margins: 14
                        text: backend.keyText.length ? backend.keyText
                              : (keyPad.activeFocus ? "Listening… type or run a macro"
                                                    : "Click here, then type or run a macro")
                        color: backend.keyText.length ? page.theme.text : page.theme.muted
                        font.family: "JetBrains Mono, monospace"
                        font.pixelSize: 16
                        wrapMode: Text.WrapAnywhere
                    }
                }
            }
        }

        // ---- Mouse pad --------------------------------------------------
        Card {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 10
                RowLayout {
                    Label { text: "Mouse pad" }
                    Item { Layout.fillWidth: true }
                    Pill { label: "Clear pads"; onClicked: backend.clearPads() }
                }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 8
                    color: mouseArea.containsMouse ? "#12202a" : page.theme.background
                    border.color: mouseArea.pressed ? page.theme.accent : "transparent"

                    MouseArea {
                        id: mouseArea
                        anchors.fill: parent
                        hoverEnabled: true
                        acceptedButtons: Qt.AllButtons
                        onPressed: (mouse) => backend.mouseEvent(mouse.button, true, mouse.x, mouse.y)
                        onReleased: (mouse) => backend.mouseEvent(mouse.button, false, mouse.x, mouse.y)
                    }
                    Column {
                        anchors.centerIn: parent
                        spacing: 6
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: backend.burstRate > 0 ? backend.burstRate.toFixed(1) + " clicks/s" : "Hover here and click"
                            color: page.theme.text
                            font.family: page.theme.font
                            font.pixelSize: backend.burstRate > 0 ? 30 : 16
                            font.weight: Font.DemiBold
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: backend.burstClicks > 0 ? "last burst: " + backend.burstClicks + " clicks" : "or hold a bound button"
                            color: page.theme.muted
                            font.family: page.theme.font
                            font.pixelSize: 13
                        }
                    }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 14
                    Repeater {
                        model: ["Left", "Right", "Middle", "Back", "Forward"]
                        delegate: Body {
                            required property string modelData
                            text: modelData + " " + (backend.mouseCounts[modelData] || 0)
                            font.pixelSize: 13
                        }
                    }
                }
            }
        }

        // ---- Event feed -------------------------------------------------
        Card {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 10
                Label { text: "Live events" }
                ListView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 2
                    model: backend.events
                    delegate: Row {
                        required property var modelData
                        spacing: 10
                        Text {
                            text: modelData.time
                            color: page.theme.muted
                            font.family: "JetBrains Mono, monospace"
                            font.pixelSize: 12
                        }
                        Text {
                            text: modelData.text
                            color: modelData.type === "button" ? page.theme.accent
                                 : modelData.type === "output" ? page.theme.warn
                                 : modelData.type === "testpad" ? page.theme.good
                                 : modelData.type === "error" ? page.theme.bad : page.theme.text
                            font.family: "JetBrains Mono, monospace"
                            font.pixelSize: 12
                        }
                    }
                }
            }
        }
    }
}
