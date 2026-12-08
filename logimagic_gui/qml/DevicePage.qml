import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One device, laid out like G HUB: a left icon rail, a 330 px panel for the
// chosen section, and the device canvas with callouts.
Item {
    id: page
    signal back

    // section: "sensitivity" | "assignments" | "lighting" | "gamemode" | "settings"
    property string section: "lighting"
    readonly property string device: backend.lightDevice
    readonly property bool isMouse: device === "g502"
    readonly property var sections: isMouse ? ["sensitivity", "assignments", "lighting"]
                                            : ["lighting", "assignments", "gamemode"]
    readonly property var sectionNames: ({ sensitivity: "Sensitivity", assignments: "Assignments",
                                           lighting: "LIGHTSYNC", gamemode: "Game mode", settings: "Settings" })

    // shared by the lighting panel and the keyboard canvas
    property int lightTab: 0
    property bool brush: true
    property color paintColor: "#ff3030"
    property var selected: ({})
    property string zone: "all"
    property string effect: "fixed"
    property string button: ""          // selected G502 button or G512 function key
    readonly property bool g512Assignments: device === "g512" && section === "assignments"
    property int mouseView: 1
    property bool gameDisable: true     // what a drag across keys does in Game Mode
    property string assignLayer: "base"       // assignments layer: "base" (Default) or "gshift"
    property int assignTab: 0           // Commands, Keys, Macros, System

    function hex(c) { return c.toString().slice(1, 7) }
    function selectedList() { return Object.keys(selected).map(Number) }
    function setSelected(list, add) {
        var s = add ? Object.assign({}, selected) : {}
        for (var i = 0; i < list.length; i++) s[String(list[i])] = true
        selected = s
    }
    function open(name) {
        section = name || (isMouse ? "sensitivity" : "lighting")
        button = ""
        assignLayer = "base"
        selected = ({})
        lightTab = 0
        zone = "all"
        effect = "fixed"
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // ---- left rail --------------------------------------------------
        Rectangle {
            Layout.preferredWidth: 64
            Layout.fillHeight: true
            color: Theme.background
            ColumnLayout {
                anchors.fill: parent
                anchors.topMargin: 6
                anchors.bottomMargin: 10
                spacing: 6
                RailButton { icon: "back"; tip: "Back to devices (Esc)"; onClicked: page.back() }
                Item { Layout.preferredHeight: 12 }
                Repeater {
                    model: page.sections
                    delegate: RailButton {
                        required property string modelData
                        // Game Mode is decoded for the G512 only (feature 4522).
                        readonly property bool available: modelData !== "gamemode" || page.device === "g512"
                        icon: modelData
                        tip: page.sectionNames[modelData]
                             + (available ? "" : " (the G515's Game Mode format isn't decoded yet)")
                        active: page.section === modelData
                        opacity: available ? 1 : 0.3    // stays hoverable so the tooltip shows
                        onClicked: if (available) page.section = modelData
                    }
                }
                Item { Layout.fillHeight: true }
                RailButton { icon: "settings"; tip: "Device settings"; active: page.section === "settings"; onClicked: page.section = "settings" }
            }
        }

        // ---- panel --------------------------------------------------------
        Rectangle {
            visible: page.section !== "settings"
            Layout.preferredWidth: 340
            Layout.fillHeight: true
            color: Theme.panel

            Flickable {
                anchors.fill: parent
                anchors.margins: 22
                contentHeight: panelColumn.implicitHeight + 20
                clip: true
                Column {
                    id: panelColumn
                    width: parent.width
                    spacing: 20
                    Text {
                        text: page.sectionNames[page.section] || ""
                        color: Theme.text; font.family: Theme.font; font.pixelSize: 22; font.weight: Font.DemiBold
                    }
                    Loader {
                        width: parent.width
                        active: page.section === "lighting"
                        visible: active
                        sourceComponent: LightingPanel { ctx: page }
                    }
                    Loader {
                        width: parent.width
                        active: page.section === "sensitivity"
                        visible: active
                        sourceComponent: SensitivityPanel {}
                    }
                    Loader {
                        width: parent.width
                        active: page.section === "assignments"
                        visible: active
                        sourceComponent: AssignmentsPanel { ctx: page }
                    }
                    Loader {
                        width: parent.width
                        active: page.section === "gamemode"
                        visible: active
                        sourceComponent: GameModePanel {}
                    }
                }
            }
        }

        // ---- canvas -------------------------------------------------------
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: Theme.canvas

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 24
                spacing: 14

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: backend.lightName
                        color: Theme.text; font.family: Theme.font; font.pixelSize: 28; font.weight: Font.DemiBold
                    }
                    Item { Layout.fillWidth: true }
                    Text {
                        text: backend.lightStatus
                        color: Theme.muted; font.family: Theme.font; font.pixelSize: 13
                    }
                    Row {                                  // battery, top right like G HUB
                        visible: backend.deviceInfo.battery !== undefined
                        spacing: 6
                        Icon { name: "battery"; size: 20; color: Theme.textSoft; anchors.verticalCenter: parent.verticalCenter }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            readonly property var battery: backend.deviceInfo.battery
                            text: battery ? battery.percent + "%"
                                            + (battery.estimated_hours !== undefined
                                               ? " · ~" + battery.estimated_hours + " h" : "") : ""
                            color: Theme.textSoft; font.family: Theme.font; font.pixelSize: 14
                        }
                    }
                }

                DeviceSettingsView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: page.section === "settings"
                }

                Timer {
                    interval: 50
                    running: page.section === "lighting" && page.lightTab !== 1 && !!backend.lightAnimation
                    repeat: true
                    onTriggered: keyboard.animationColors = backend.animationPreview()
                    onRunningChanged: if (!running) keyboard.animationColors = ({})
                }

                KeyboardView {
                    id: keyboard
                    property var animationColors: ({})
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: !page.isMouse && page.section !== "settings"
                    theme: Theme
                    keys: page.g512Assignments ? backend.layoutFor("g512") : backend.layoutKeys
                    colors: page.section === "gamemode" ? ({})
                            : Object.keys(animationColors).length ? animationColors : backend.keyColors
                    selected: {
                        if (page.section === "gamemode") return ({})
                        if (!page.g512Assignments) return page.selected
                        if (!page.button) return ({})
                        return { [String(0x39 + Number(page.button.slice(1)))]: true }
                    }
                    marked: page.section === "gamemode" ? backend.gameModeMarks : ({})
                    interactive: page.g512Assignments || page.section === "gamemode"
                                 || (page.section === "lighting" && page.lightTab !== 2)
                    onKeyTouched: (usage, first) => {
                        if (page.g512Assignments) {
                            if (first && usage >= 0x3a && usage <= 0x45)
                                page.button = "F" + (usage - 0x39)
                            return
                        }
                        if (page.section === "gamemode") {
                            // The first key decides: a drag disables or enables like it.
                            if (first) page.gameDisable = backend.gameModeMarks[String(usage)] === undefined
                            backend.setGameKey(usage, page.gameDisable)
                            return
                        }
                        if (page.lightTab !== 1) page.lightTab = 1
                        if (page.brush) {
                            backend.paintKeys([usage], page.hex(page.paintColor))
                        } else {
                            var s = Object.assign({}, page.selected)
                            if (first && s[String(usage)]) delete s[String(usage)]
                            else s[String(usage)] = true
                            page.selected = s
                        }
                    }
                }

                MouseCanvas {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: page.isMouse && page.section !== "settings"
                    view: page.mouseView
                    callouts: page.section === "assignments"
                    assignments: page.assignLayer === "gshift" ? backend.gshiftAssignments : backend.assignments
                    shiftLayer: page.assignLayer === "gshift"
                    selected: page.button
                    primary: backend.zoneColor("primary")
                    logo: backend.zoneColor("logo")
                    onButtonClicked: (b) => page.button = b
                }

                // under the canvas: quick groups (keyboards) or view switch (mouse)
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    visible: !page.isMouse && page.section === "lighting" && page.lightTab === 1
                    SectionLabel { text: "Quick select"; height: 32; verticalAlignment: Text.AlignVCenter }
                    Repeater {
                        model: backend.quickGroups
                        delegate: Chip {
                            required property var modelData
                            label: modelData.name
                            onClicked: {
                                if (page.brush) backend.paintKeys(modelData.usages, page.hex(page.paintColor))
                                else page.setSelected(modelData.usages, false)
                            }
                        }
                    }
                }
                Row {
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 8
                    visible: page.isMouse && page.section === "assignments"
                    Chip { label: "View 1"; on: page.mouseView === 1; onClicked: page.mouseView = 1 }
                    Chip { label: "View 2"; on: page.mouseView === 2; onClicked: page.mouseView = 2 }
                    Rectangle { width: 1; height: 24; color: Theme.lineHigh; anchors.verticalCenter: parent.verticalCenter }
                    Item { width: 8; height: 1 }
                    // Default / G-Shift layer switch; red while editing G-Shift, as in G HUB
                    Chip { label: "Default"; on: page.assignLayer === "base"; onClicked: page.assignLayer = "base" }
                    Chip {
                        label: "G-Shift"
                        on: page.assignLayer === "gshift"
                        onColor: Theme.bad
                        onClicked: page.assignLayer = "gshift"
                    }
                }
                Row {
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 18
                    visible: page.isMouse && page.section === "sensitivity"
                    Repeater {
                        model: backend.deviceInfo.dpi_levels ? backend.deviceInfo.dpi_levels.dpi_levels : []
                        delegate: Text {
                            required property int index
                            required property var modelData
                            text: modelData
                            color: index === backend.deviceInfo.dpi_index ? Theme.text : Theme.muted
                            font.family: Theme.font; font.pixelSize: 22; font.weight: Font.DemiBold
                            font.underline: index === backend.deviceInfo.dpi_levels.dpi_default
                        }
                    }
                    Text {
                        text: "◆ " + (backend.deviceInfo.dpi_levels ? backend.deviceInfo.dpi_levels.dpi_shift : "")
                        color: Theme.dpi; font.family: Theme.font; font.pixelSize: 22; font.weight: Font.DemiBold
                    }
                }
            }
        }
    }
}
