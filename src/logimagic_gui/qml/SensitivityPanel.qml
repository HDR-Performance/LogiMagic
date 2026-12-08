import QtQuick
import QtQuick.Controls

// Sensitivity (DPI) panel, modelled on G HUB's: up to five DPI levels, a
// default level, the DPI-shift value, a non-linear slider, and report rate.
Column {
    id: panel
    spacing: 18

    readonly property var info: backend.deviceInfo
    property var levels: (info.dpi_levels && info.dpi_levels.dpi_levels) || [1200]
    property int defaultLevel: (info.dpi_levels && info.dpi_levels.dpi_default) || 0
    property int shift: (info.dpi_levels && info.dpi_levels.dpi_shift) || 400
    property int editing: 0            // level index, or -1 for DPI shift
    readonly property int currentLevel: info.dpi_index === undefined ? 0 : info.dpi_index
    readonly property int editValue: editing < 0 ? shift : (levels[editing] || 100)

    // G HUB's slider is linear to 4000 DPI and compressed above it.
    function toPos(dpi) { return dpi <= 4000 ? (dpi - 100) / 3900 * 0.75 : 0.75 + (dpi - 4000) / 21600 * 0.25 }
    function toDpi(pos) {
        var v = pos <= 0.75 ? 100 + pos / 0.75 * 3900 : 4000 + (pos - 0.75) / 0.25 * 21600
        return Math.round(v / 50) * 50
    }
    function setValue(v) {
        v = Math.max(100, Math.min(25600, Math.round(v / 50) * 50))
        if (editing < 0) shift = v
        else { var l = levels.slice(); l[editing] = v; levels = l }
        save.restart()
    }
    Timer { id: save; interval: 350; onTriggered: backend.setDpiLevels(panel.levels, panel.defaultLevel, panel.shift) }

    SectionLabel { text: "DPI speeds" }
    Row {
        spacing: 6
        Repeater {
            model: panel.levels
            delegate: Rectangle {
                required property int index
                required property var modelData
                width: 52; height: 46; radius: 4
                color: panel.editing === index ? Qt.rgba(17 / 255, 150 / 255, 1, 0.18) : Theme.panelRaised
                border.color: panel.editing === index ? Theme.accent : "transparent"
                Column {
                    anchors.centerIn: parent
                    spacing: 3
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: modelData
                        color: Theme.text; font.family: Theme.font; font.pixelSize: 13; font.weight: Font.DemiBold
                    }
                    Rectangle {   // the default level is underlined
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: 22; height: 2
                        color: index === panel.defaultLevel ? Theme.accent : "transparent"
                    }
                }
                Rectangle {       // the level in use now
                    width: 6; height: 6; radius: 3
                    anchors.top: parent.top; anchors.right: parent.right; anchors.margins: 4
                    color: Theme.good
                    visible: index === panel.currentLevel
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: panel.editing = index }
            }
        }
        Rectangle {               // DPI shift, in amber like G HUB
            width: 60; height: 46; radius: 4
            color: panel.editing < 0 ? Qt.rgba(1, 0.69, 0.13, 0.16) : Theme.panelRaised
            border.color: panel.editing < 0 ? Theme.dpi : "transparent"
            Column {
                anchors.centerIn: parent
                spacing: 2
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: "◆ " + panel.shift; color: Theme.dpi; font.family: Theme.font; font.pixelSize: 12; font.weight: Font.DemiBold }
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: "SHIFT"; color: Theme.muted; font.family: Theme.font; font.pixelSize: 9 }
            }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: panel.editing = -1 }
        }
    }

    SectionLabel { text: (panel.editing < 0 ? "DPI shift" : "Level " + (panel.editing + 1)) + "  ·  " + panel.editValue + " DPI" }
    Slider {
        id: slider
        width: parent.width
        from: 0; to: 1
        value: panel.toPos(panel.editValue)
        onMoved: panel.setValue(panel.toDpi(value))
    }
    Row {
        width: parent.width
        Repeater {
            model: [100, 1000, 2000, 3000, 4000, 25600]
            delegate: Text {
                required property var modelData
                x: panel.toPos(modelData) * (slider.width - 30) + 6 - parent.x
                width: 0
                text: modelData >= 25600 ? "25.6k" : modelData
                color: Theme.faint; font.family: Theme.font; font.pixelSize: 10
            }
        }
    }
    Row {
        spacing: 8
        TextField {
            id: exact
            width: 90
            text: panel.editValue
            validator: IntValidator { bottom: 100; top: 25600 }
            color: Theme.text
            font.family: Theme.font
            background: Rectangle { color: Theme.background; radius: 4; border.color: Theme.lineHigh }
            onEditingFinished: panel.setValue(parseInt(text))
        }
        GButton {
            label: "Set default"
            enabled: panel.editing >= 0 && panel.editing !== panel.defaultLevel
            onClicked: { panel.defaultLevel = panel.editing; save.restart() }
        }
    }
    Row {
        spacing: 8
        GButton {
            label: "Add level"
            enabled: panel.levels.length < 5
            onClicked: {
                var l = panel.levels.slice()
                l.push(Math.min(25600, l[l.length - 1] + 400))
                panel.levels = l; panel.editing = l.length - 1; save.restart()
            }
        }
        GButton {
            label: "Remove"
            danger: true
            enabled: panel.editing >= 0 && panel.levels.length > 1
            onClicked: {
                var l = panel.levels.slice()
                l.splice(panel.editing, 1)
                if (panel.defaultLevel >= l.length) panel.defaultLevel = l.length - 1
                panel.levels = l; panel.editing = Math.min(panel.editing, l.length - 1); save.restart()
            }
        }
    }
    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: "DPI up, down and shift work through the G502's buttons while assignments are running."
        color: Theme.muted; font.family: Theme.font; font.pixelSize: 12
    }

    SectionLabel { text: "Report rate (per second)" }
    Row {
        spacing: 8
        Repeater {
            model: panel.info.report_rates || [1000, 500, 250, 125]
            delegate: Chip {
                required property var modelData
                label: modelData
                on: panel.info.report_rate === modelData
                onClicked: backend.setReportRate(backend.lightDevice, modelData)
            }
        }
    }
    GButton {
        label: "Restore default settings"
        onClicked: { panel.levels = [1200, 1600, 2000]; panel.defaultLevel = 0; panel.shift = 2500; panel.editing = 0; save.restart() }
    }
}
