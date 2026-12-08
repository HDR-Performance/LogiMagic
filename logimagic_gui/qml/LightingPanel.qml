import QtQuick
import QtQuick.Controls

// LIGHTSYNC panel: Presets (zone effects) and Freestyle (per key).
// Shares brush, colour and selection with the device page (ctx).
Column {
    id: panel
    required property var ctx
    spacing: 18

    readonly property var effectsForZone: {
        var ids = []
        for (var i = 0; i < backend.lightZones.length; i++) {
            var z = backend.lightZones[i]
            if (ctx.zone === "all" || z.name === ctx.zone) ids = ids.concat(z.effects)
        }
        return ids
    }
    function applyPreset() {
        if (ctx.effect === "off") backend.applyEffect(ctx.zone, "off", "", 0, 0)
        else if (ctx.effect === "cycle") backend.applyEffect(ctx.zone, "cycle", "", periodSlider.value, brightSlider.value)
        else backend.applyEffect(ctx.zone, "fixed", ctx.hex(ctx.paintColor), 0, 0)
    }

    Row {
        spacing: 24
        TabText { text: "Presets"; active: ctx.lightTab === 0; onClicked: ctx.lightTab = 0 }
        TabText { text: "Freestyle"; visible: backend.perKey; active: ctx.lightTab === 1; onClicked: ctx.lightTab = 1 }
    }

    // -- presets --
    Column {
        visible: ctx.lightTab === 0
        enabled: !backend.syncingLighting
        width: parent.width
        spacing: 14
        SectionLabel { text: "Lighting zone"; visible: backend.lightZones.length > 1 }
        Flow {
            width: parent.width; spacing: 8
            visible: backend.lightZones.length > 1
            Chip { label: "All"; on: ctx.zone === "all"; onClicked: ctx.zone = "all" }
            Repeater {
                model: backend.lightZones
                delegate: Chip {
                    required property var modelData
                    label: modelData.name.charAt(0).toUpperCase() + modelData.name.slice(1)
                    on: ctx.zone === modelData.name
                    onClicked: ctx.zone = modelData.name
                }
            }
        }
        SectionLabel { text: "Effect" }
        Flow {
            width: parent.width; spacing: 8
            Chip { label: "Fixed"; on: ctx.effect === "fixed"; onClicked: { ctx.effect = "fixed"; panel.applyPreset() } }
            Chip {
                label: "Cycle"; on: ctx.effect === "cycle"
                visible: panel.effectsForZone.indexOf(3) >= 0
                onClicked: { ctx.effect = "cycle"; panel.applyPreset() }
            }
            Chip { label: "Off"; on: ctx.effect === "off"; onClicked: { ctx.effect = "off"; panel.applyPreset() } }
        }
        ColorPicker {
            theme: Theme
            visible: ctx.effect === "fixed"
            color: ctx.paintColor
            onPicked: (value) => { ctx.paintColor = value; panel.applyPreset() }
        }
        Column {
            visible: ctx.effect === "cycle"
            width: parent.width
            spacing: 6
            SectionLabel { text: "Effect rate  " + periodSlider.value + " ms" }
            Slider {
                id: periodSlider
                width: parent.width
                from: 1000; to: 20000; stepSize: 500; value: 8000
                onMoved: panel.applyPreset()
            }
            SectionLabel { text: "Effect brightness  " + brightSlider.value + "%" }
            Slider {
                id: brightSlider
                width: parent.width
                from: 1; to: 100; stepSize: 1; value: 100
                onMoved: panel.applyPreset()
            }
        }
        GButton {
            label: backend.syncingLighting ? "Applying lighting…" : "Apply to all devices"
            visible: ctx.effect === "fixed" || ctx.effect === "off"
            enabled: backend.devices.filter(device => device.connected).length > 1
            onClicked: backend.syncLighting(ctx.effect === "off" ? "off" : ctx.hex(ctx.paintColor))
        }
    }

    // -- freestyle --
    Column {
        visible: ctx.lightTab === 1
        width: parent.width
        spacing: 14
        SectionLabel { text: "Selection mode" }
        Row {
            spacing: 8
            Chip { label: "Paint brush"; on: ctx.brush; onClicked: ctx.brush = true }
            Chip { label: "Select"; on: !ctx.brush; onClicked: ctx.brush = false }
        }
        SectionLabel { text: "Color" }
        ColorPicker {
            theme: Theme
            color: ctx.paintColor
            onPicked: (value) => {
                ctx.paintColor = value
                if (!ctx.brush && ctx.selectedList().length)
                    backend.paintKeys(ctx.selectedList(), ctx.hex(value))
            }
        }
        Flow {
            width: parent.width
            spacing: 8
            visible: !ctx.brush
            Chip { label: "Color selection"; on: true; onClicked: backend.paintKeys(ctx.selectedList(), ctx.hex(ctx.paintColor)) }
            Chip { label: "Select all"; onClicked: ctx.setSelected(backend.layoutKeys.map(k => k.usage), false) }
            Chip { label: "Clear"; onClicked: ctx.selected = ({}) }
        }
        SectionLabel { text: "Colors on device" }
        Repeater {
            model: backend.colorsOnDevice
            delegate: Rectangle {
                required property var modelData
                width: panel.width; height: 34; radius: 4
                color: rowArea.containsMouse ? Theme.panelRaised : "transparent"
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 6
                    spacing: 12
                    Rectangle { width: 22; height: 22; radius: 11; color: "#" + modelData.hex; border.color: Theme.lineHigh }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "#" + modelData.hex.toUpperCase()
                        color: Theme.text; font.family: Theme.font; font.pixelSize: 13
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData.count + (modelData.count === 1 ? " key" : " keys")
                        color: Theme.muted; font.family: Theme.font; font.pixelSize: 13
                    }
                }
                MouseArea {
                    id: rowArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: { ctx.brush = false; ctx.setSelected(modelData.usages, false) }
                }
            }
        }
    }
}
