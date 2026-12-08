import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Profiles, laid out like G HUB's Profiles tab: switching options at the top,
// a card per profile, and "Add games & apps" that lists the open windows.
Item {
    id: page
    property bool adding: false
    property string editing: ""          // profile whose apps are being edited
    property var picked: []              // window classes chosen in the add/edit sheet

    readonly property var list: backend.profiles.profiles || []

    function togglePick(cls) {
        var p = picked.slice()
        var i = p.indexOf(cls)
        if (i >= 0) p.splice(i, 1); else p.push(cls)
        picked = p
    }
    function openSheet(profile) {
        editing = profile ? profile.name : ""
        picked = profile ? profile.apps.slice() : []
        nameField.text = profile ? profile.name : ""
        adding = true
        backend.refreshWindows()
    }

    Flickable {
        anchors.fill: parent
        contentHeight: column.implicitHeight + 60
        clip: true

        ColumnLayout {
            id: column
            x: 40; y: 28
            width: parent.width - 80
            spacing: 14

            RowLayout {
                Layout.fillWidth: true
                Text { text: "Profiles"; color: Theme.text; font.family: Theme.font; font.pixelSize: 26; font.weight: Font.DemiBold }
                Item { Layout.fillWidth: true }
                GButton { label: "Add games & apps"; primary: true; onClicked: page.openSheet(null) }
            }
            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                color: Theme.muted; font.family: Theme.font; font.pixelSize: 13
                text: "A profile keeps its own lighting, button assignments and DPI. Desktop is used for every application without a profile of its own. Edits always go to the active profile."
            }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: options.implicitHeight + 8
                radius: 6
                color: Theme.panel
                ColumnLayout {
                    id: options
                    anchors.left: parent.left; anchors.right: parent.right
                    anchors.leftMargin: 20; anchors.rightMargin: 20
                    spacing: 0
                    SettingRow {
                        title: "Switch profiles automatically"
                        subtitle: "Follow the focused window. Now focused: " + ((backend.profiles.window || {})["class"] || "unknown")
                        Toggle { checked: backend.profiles.auto_switch === true; onToggled: (v) => backend.setAutoSwitch(v) }
                    }
                    SettingRow {
                        title: "Persistent profile"
                        subtitle: "Always use one profile, whatever is focused. Overrides automatic switching."
                        Flow {
                            width: Math.min(420, page.width / 2)
                            spacing: 6
                            layoutDirection: Qt.RightToLeft
                            Repeater {
                                model: page.list
                                delegate: Chip {
                                    required property var modelData
                                    label: modelData.name
                                    on: backend.profiles.persistent === modelData.name
                                    onClicked: backend.setPersistentProfile(on ? "" : modelData.name)
                                }
                            }
                            Chip { label: "None"; on: !backend.profiles.persistent; onClicked: backend.setPersistentProfile("") }
                        }
                    }
                }
            }

            SectionLabel { text: "Your profiles (" + page.list.length + ")"; Layout.topMargin: 10 }
            Flow {
                Layout.fillWidth: true
                spacing: 16
                Repeater {
                    model: page.list
                    delegate: Rectangle {
                        id: card
                        required property var modelData
                        readonly property bool active: backend.activeProfile === modelData.name
                        width: 300; height: 200; radius: 8
                        color: Theme.panel
                        border.color: active ? Theme.accent : (cardArea.containsMouse ? Theme.lineHigh : Theme.line)
                        border.width: active ? 2 : 1
                        MouseArea { id: cardArea; anchors.fill: parent; hoverEnabled: true }
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            spacing: 6
                            RowLayout {
                                Layout.fillWidth: true
                                Rectangle {     // initial tile, our stand-in for an app icon
                                    width: 40; height: 40; radius: 8
                                    color: card.modelData.default ? Theme.panelRaised : Qt.rgba(158 / 255, 93 / 255, 1, 0.25)
                                    Text {
                                        anchors.centerIn: parent
                                        text: card.modelData.name.charAt(0).toUpperCase()
                                        color: Theme.text; font.family: Theme.font; font.pixelSize: 18; font.weight: Font.DemiBold
                                    }
                                }
                                Column {
                                    Layout.fillWidth: true
                                    Text {
                                        width: parent.width; elide: Text.ElideRight
                                        text: card.modelData.name
                                        color: Theme.text; font.family: Theme.font; font.pixelSize: 16; font.weight: Font.DemiBold
                                    }
                                    Text {
                                        text: card.active ? "Active" : (card.modelData.default ? "Default" : "")
                                        color: card.active ? Theme.good : Theme.muted; font.family: Theme.font; font.pixelSize: 12
                                    }
                                }
                            }
                            Text {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                wrapMode: Text.Wrap
                                elide: Text.ElideRight
                                text: card.modelData.default ? "Every application without its own profile"
                                      : (card.modelData.apps.length ? card.modelData.apps.join(", ") : "No applications yet: only manual switching")
                                color: Theme.muted; font.family: Theme.font; font.pixelSize: 12
                            }
                            Row {
                                spacing: 6
                                GButton { label: "Activate"; visible: !card.active; onClicked: backend.switchProfile(card.modelData.name) }
                                GButton { label: "Apps"; visible: !card.modelData.default; onClicked: page.openSheet(card.modelData) }
                                GButton { label: "Delete"; danger: true; visible: !card.modelData.default; onClicked: backend.deleteProfile(card.modelData.name) }
                            }
                        }
                    }
                }
            }
        }
    }

    // ---- add / edit sheet -------------------------------------------------------
    Rectangle {
        anchors.fill: parent
        visible: page.adding
        color: Qt.rgba(0, 0, 0, 0.6)
        MouseArea { anchors.fill: parent; onClicked: page.adding = false }

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(620, parent.width - 80)
            height: Math.min(620, parent.height - 80)
            radius: 8
            color: Theme.panel
            border.color: Theme.line
            MouseArea { anchors.fill: parent }   // keep clicks inside

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 24
                spacing: 12
                Text {
                    text: page.editing ? "Applications for " + page.editing : "Add games & apps"
                    color: Theme.text; font.family: Theme.font; font.pixelSize: 20; font.weight: Font.DemiBold
                }
                SectionLabel { text: "Profile name"; visible: !page.editing }
                TextField {
                    id: nameField
                    visible: !page.editing
                    Layout.fillWidth: true
                    placeholderText: "For example: Shooter games"
                    placeholderTextColor: Theme.faint
                    color: Theme.text; font.family: Theme.font
                    background: Rectangle { color: Theme.background; radius: 4; border.color: Theme.lineHigh }
                }
                SectionLabel { text: "Open applications (pick the ones that use this profile)" }
                ListView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 2
                    model: backend.openWindows
                    delegate: Rectangle {
                        required property var modelData
                        readonly property bool chosen: page.picked.indexOf(modelData["class"]) >= 0
                        width: ListView.view.width; height: 44; radius: 4
                        color: chosen ? Qt.rgba(17 / 255, 150 / 255, 1, 0.16) : (rowArea.containsMouse ? Theme.panelRaised : "transparent")
                        border.color: chosen ? Theme.accent : "transparent"
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            x: 12; width: parent.width - 24
                            Text { text: modelData["class"]; color: Theme.text; font.family: Theme.mono; font.pixelSize: 12 }
                            Text { width: parent.width; elide: Text.ElideRight; text: modelData.title; color: Theme.muted; font.family: Theme.font; font.pixelSize: 11 }
                        }
                        MouseArea { id: rowArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.togglePick(modelData["class"]) }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    TextField {
                        id: manual
                        Layout.fillWidth: true
                        placeholderText: "Or type a window class (re:<regex> also works)"
                        placeholderTextColor: Theme.faint
                        color: Theme.text; font.family: Theme.mono; font.pixelSize: 12
                        background: Rectangle { color: Theme.background; radius: 4; border.color: Theme.lineHigh }
                        onAccepted: { if (text) { page.togglePick(text); text = "" } }
                    }
                    GButton { label: "Add"; onClicked: { if (manual.text) { page.togglePick(manual.text); manual.text = "" } } }
                }
                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: page.picked.length ? "Chosen: " + page.picked.join(", ") : "Nothing chosen yet"
                    color: Theme.textSoft; font.family: Theme.font; font.pixelSize: 12
                }
                RowLayout {
                    Layout.fillWidth: true
                    Item { Layout.fillWidth: true }
                    GButton { label: "Cancel"; onClicked: page.adding = false }
                    GButton {
                        label: page.editing ? "Save" : "Create profile"
                        primary: true
                        enabled: page.editing !== "" || nameField.text.trim() !== ""
                        onClicked: {
                            if (page.editing) backend.setProfileApps(page.editing, page.picked)
                            else backend.createProfile(nameField.text.trim(), page.picked)
                            page.adding = false
                        }
                    }
                }
            }
        }
    }
}
