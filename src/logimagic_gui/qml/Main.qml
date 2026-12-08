import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Window layout follows G HUB: black, a top bar with the logo and sections on
// the left and settings on the right; device pages fill the window.
ApplicationWindow {
    id: window
    width: 1280
    height: 820
    minimumWidth: 1024
    minimumHeight: 768
    visible: true
    title: "LogiMagic"
    color: Theme.background

    // "home" | "device" | "profiles" | "macrodev" | "settings" | "macros"
    property string page: "home"
    property string macroReturn: "home"     // where Esc goes from the macro editor
    property int currentTab: 0          // kept for LOGIMAGIC_TAB screenshots
    onCurrentTabChanged: page = currentTab === 1 ? "macrodev" : "home"

    function openDevice(id, section) {
        backend.openDevice(id)
        devicePage.open(section)
        page = "device"
    }
    function goBack() {
        if (page === "macros") {
            backend.editClose()
            page = macroReturn
            return
        }
        if (page === "device") backend.closeDevice()
        page = "home"
    }

    // While the macro editor records, Esc is a key to record, not "back".
    Shortcut { sequence: "Esc"; enabled: window.page !== "home" && !backend.macroEditor.recording; onActivated: if (window.page === "macros") macroEditor.goBack(); else window.goBack() }
    Connections {
        target: backend
        function onLightingChanged() { if (backend.lightDevice !== "" && window.page !== "device" && window.page !== "macros") window.page = "device" }
        function onMacroEditorRequested(name) {
            if (window.page !== "macros") window.macroReturn = window.page
            window.page = "macros"
            macroEditor.open(name)
        }
    }

    component NavItem: Item {
        id: nav
        property string label
        property bool active
        signal clicked
        implicitWidth: navText.implicitWidth
        implicitHeight: 56
        Text {
            id: navText
            anchors.centerIn: parent
            text: nav.label
            color: nav.active ? Theme.text : (navArea.containsMouse ? Theme.textSoft : Theme.muted)
            font.family: Theme.font; font.pixelSize: 14; font.weight: Font.DemiBold
        }
        Rectangle {
            anchors.bottom: parent.bottom; anchors.bottomMargin: 10
            width: parent.width; height: 2; color: Theme.accent
            visible: nav.active
        }
        MouseArea { id: navArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: nav.clicked() }
    }

    header: Rectangle {
        height: 56
        color: Theme.background
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 24
            anchors.rightMargin: 16
            spacing: 28

            Row {
                spacing: 10
                Rectangle {           // our mark: a rounded square with an "L"
                    width: 26; height: 26; radius: 7
                    anchors.verticalCenter: parent.verticalCenter
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: Theme.accent }
                        GradientStop { position: 1; color: Theme.secondary }
                    }
                    Text { anchors.centerIn: parent; text: "L"; color: "white"; font.family: Theme.font; font.pixelSize: 15; font.weight: Font.Black }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "LogiMagic"
                    color: Theme.text; font.family: Theme.font; font.pixelSize: 18; font.weight: Font.DemiBold
                }
            }
            NavItem { label: "Devices"; active: window.page === "home" || window.page === "device"; onClicked: { backend.editClose(); backend.closeDevice(); window.page = "home" } }
            NavItem { label: "Profiles"; active: window.page === "profiles"; onClicked: { backend.editClose(); backend.closeDevice(); window.page = "profiles" } }
            NavItem { label: "Macros"; active: window.page === "macros"; onClicked: if (window.page !== "macros") backend.showMacroEditor("") }
            NavItem { label: "Macro Dev"; active: window.page === "macrodev"; onClicked: { backend.editClose(); backend.closeDevice(); window.page = "macrodev" } }

            Item { Layout.fillWidth: true }

            // active profile selector, like G HUB's "Desktop: Default"
            Rectangle {
                id: selector
                implicitWidth: selectorRow.implicitWidth + 28
                implicitHeight: 34
                radius: 4
                color: selectorArea.containsMouse || profileMenu.visible ? Theme.panelRaised : "transparent"
                border.color: Theme.lineHigh
                Row {
                    id: selectorRow
                    anchors.centerIn: parent
                    spacing: 8
                    Text { text: "Profile"; color: Theme.muted; font.family: Theme.font; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: backend.activeProfile; color: Theme.text; font.family: Theme.font; font.pixelSize: 13; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: "▾"; color: Theme.muted; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter }
                }
                MouseArea { id: selectorArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: profileMenu.open() }
                Popup {
                    id: profileMenu
                    y: selector.height + 6
                    width: Math.max(240, selector.width)
                    padding: 6
                    background: Rectangle { color: Theme.panel; radius: 6; border.color: Theme.line }
                    contentItem: Column {
                        spacing: 2
                        Repeater {
                            model: backend.profiles.profiles || []
                            delegate: Rectangle {
                                required property var modelData
                                width: profileMenu.width - 12; height: 36; radius: 4
                                color: itemArea.containsMouse ? Theme.panelRaised : "transparent"
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter; x: 12
                                    text: modelData.name
                                    color: modelData.name === backend.activeProfile ? Theme.accent : Theme.text
                                    font.family: Theme.font; font.pixelSize: 13
                                }
                                MouseArea { id: itemArea; anchors.fill: parent; hoverEnabled: true; onClicked: { backend.switchProfile(modelData.name); profileMenu.close() } }
                            }
                        }
                        Rectangle { width: profileMenu.width - 12; height: 1; color: Theme.line }
                        Rectangle {
                            width: profileMenu.width - 12; height: 36; radius: 4
                            color: manageArea.containsMouse ? Theme.panelRaised : "transparent"
                            Text { anchors.verticalCenter: parent.verticalCenter; x: 12; text: "Manage profiles"; color: Theme.textSoft; font.family: Theme.font; font.pixelSize: 13 }
                            MouseArea { id: manageArea; anchors.fill: parent; hoverEnabled: true; onClicked: { profileMenu.close(); backend.closeDevice(); window.page = "profiles" } }
                        }
                    }
                }
            }

            Row {
                spacing: 8
                Rectangle {
                    width: 8; height: 8; radius: 4
                    anchors.verticalCenter: parent.verticalCenter
                    color: backend.connected ? Theme.good : Theme.bad
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: (backend.connected ? "Service running" : "Service not running")
                          + (backend.mcpClientCount > 0 ? "  ·  " + backend.mcpClientCount + " agent" + (backend.mcpClientCount > 1 ? "s" : "") + " connected" : "")
                    color: Theme.muted; font.family: Theme.font; font.pixelSize: 12
                }
            }
            RailButton {
                icon: "settings"
                tip: "Settings"
                active: window.page === "settings"
                onClicked: { backend.editClose(); backend.closeDevice(); window.page = "settings" }
            }
        }
    }

    StackLayout {
        anchors.fill: parent
        currentIndex: ({ home: 0, device: 1, macrodev: 2, settings: 3, profiles: 4, macros: 5 })[window.page]

        DevicesPage { onOpen: (id, section) => window.openDevice(id, section) }
        DevicePage { id: devicePage; objectName: "devicePage"; onBack: window.goBack() }
        Item {
            MacroDev { anchors.fill: parent; anchors.margins: 24; theme: Theme }
        }
        SettingsPage {}
        ProfilesPage {}
        MacroEditor { id: macroEditor; onBack: window.goBack() }
    }
}
