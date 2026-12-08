import QtQuick
import QtQuick.Controls

// LIGHTSYNC panel: Presets (zone effects) and Freestyle (per key).
// Shares brush, colour and selection with the device page (ctx).
Column {
    id: panel
    required property var ctx
    spacing: 18

    readonly property var effectsForZone: {
        const zones = backend.lightZones.filter(z => ctx.zone === "all" || z.name === ctx.zone)
        return zones.length ? zones[0].effects.filter(id => zones.every(z => z.effects.includes(id))) : []
    }
    readonly property bool softwareCycle: backend.perKey && ctx.device === "g515"
    property string animation: "breathing"
    property color starBackground: "#101040"
    property string direction: "right"

    function selectPreset(effect) {
        if (ctx.effect !== effect && (effect === "cycle" || effect === "breathing"))
            periodSlider.value = effect === "cycle" ? 8000 : 4000
        ctx.effect = effect
        applyPreset()
    }

    function applyPreset() {
        backend.applyEffect(ctx.zone, ctx.effect, ctx.hex(ctx.paintColor),
                            periodSlider.value, brightSlider.value)
    }

    function loadSaved() {
        const saved = backend.lightEffect
        if (saved.effect === "freestyle") {
            ctx.lightTab = 1
            return
        }
        if (saved.software && (saved.tab === "animations" || (!saved.tab
                && (ctx.device === "g512" || saved.effect === "wave" || saved.effect === "starlight")))) {
            animation = saved.effect
            animationPeriod.value = saved.period
            animationBrightness.value = saved.brightness
            if (saved.direction) direction = saved.direction
            if (saved.background) starBackground = "#" + saved.background
            ctx.lightTab = 2
        } else {
            if (saved.tab === "presets") ctx.lightTab = 0
            ctx.effect = saved.effect || "fixed"
            periodSlider.value = saved.period || (ctx.effect === "cycle" ? 8000 : 4000)
            brightSlider.value = saved.brightness || 100
        }
        if (saved.color) ctx.paintColor = "#" + saved.color
    }

    Component.onCompleted: loadSaved()
    Connections {
        target: backend
        function onLightingLoaded() { panel.loadSaved() }
    }

    Row {
        spacing: 20
        TabText { text: "Presets"; active: ctx.lightTab === 0; onClicked: ctx.lightTab = 0 }
        TabText { text: "Freestyle"; visible: backend.perKey; active: ctx.lightTab === 1; onClicked: ctx.lightTab = 1 }
        TabText { text: "Animations"; visible: backend.perKey; active: ctx.lightTab === 2; onClicked: ctx.lightTab = 2 }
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
            Chip { label: "Fixed"; on: ctx.effect === "fixed"; onClicked: panel.selectPreset("fixed") }
            Chip {
                label: "Cycle"; on: ctx.effect === "cycle"
                visible: panel.softwareCycle || panel.effectsForZone.includes(3)
                onClicked: panel.selectPreset("cycle")
            }
            Chip {
                label: "Breathing"; on: ctx.effect === "breathing"
                visible: panel.effectsForZone.includes(10)
                onClicked: panel.selectPreset("breathing")
            }
            Chip { label: "Off"; on: ctx.effect === "off"; onClicked: panel.selectPreset("off") }
            Chip {
                label: "Color wave"; on: ctx.effect === "wave"
                visible: ctx.device === "g512" && panel.effectsForZone.includes(4)
                onClicked: panel.selectPreset("wave")
            }
            Chip {
                label: "Ripple"; on: ctx.effect === "ripple"
                visible: (ctx.device === "g512" && panel.effectsForZone.includes(11))
                         || (ctx.device === "g515" && panel.effectsForZone.includes(23))
                onClicked: panel.selectPreset("ripple")
            }
        }
        ColorPicker {
            theme: Theme
            visible: ctx.effect === "fixed" || ctx.effect === "breathing"
                     || (ctx.device === "g515" && ctx.effect === "ripple")
            color: ctx.paintColor
            onPicked: (value) => { ctx.paintColor = value; panel.applyPreset() }
        }
        Column {
            visible: ctx.effect === "cycle" || ctx.effect === "breathing"
            width: parent.width
            spacing: 6
            SectionLabel { text: "Effect rate  " + periodSlider.value + " ms" }
            Slider {
                id: periodSlider
                width: parent.width
                from: ctx.effect === "cycle" ? 1000 : 500; to: 60000; stepSize: 100; value: 4000
                onPressedChanged: if (!pressed && visible) panel.applyPreset()
            }
            SectionLabel { text: "Effect brightness  " + brightSlider.value + "%" }
            Slider {
                id: brightSlider
                width: parent.width
                from: 1; to: 100; stepSize: 1; value: 100
                onPressedChanged: if (!pressed && visible) panel.applyPreset()
            }
        }
        GButton {
            label: backend.syncingLighting ? "Applying lighting…" : "Apply to all devices"
            visible: ctx.effect !== "wave" && ctx.effect !== "ripple"
            enabled: backend.devices.filter(device => device.connected).length > 1
            onClicked: backend.syncLighting(ctx.effect, ctx.hex(ctx.paintColor),
                                             periodSlider.value, brightSlider.value)
        }
    }

    Column {
        visible: ctx.lightTab === 2
        width: parent.width
        spacing: 10

        SectionLabel { text: "Animation" }
        Flow {
            width: parent.width
            spacing: 8
            Repeater {
                model: [["breathing", "Breathing", 4000], ["cycle", "Color cycle", 8000],
                        ["wave", "Color wave", 4000], ["starlight", "Starlight", 1500]]
                delegate: Chip {
                    required property var modelData
                    label: modelData[1]
                    on: panel.animation === modelData[0]
                    onClicked: {
                        panel.animation = modelData[0]
                        animationPeriod.value = modelData[2]
                    }
                }
            }
        }
        SectionLabel { visible: animationColor.visible; text: panel.animation === "starlight" ? "Star color" : "Color" }
        ColorPicker {
            id: animationColor
            visible: panel.animation === "breathing" || panel.animation === "starlight"
            theme: Theme
            color: ctx.paintColor
            onPicked: (value) => ctx.paintColor = value
        }
        Row {
            visible: panel.animation === "starlight"
            spacing: 8
            SectionLabel { text: "Background color"; anchors.verticalCenter: parent.verticalCenter }
            TextField {
                id: backgroundHex
                width: 96
                text: ctx.hex(panel.starBackground)
                validator: RegularExpressionValidator { regularExpression: /[0-9a-fA-F]{6}/ }
                onEditingFinished: if (acceptableInput) panel.starBackground = "#" + text
            }
        }
        SectionLabel { visible: animationDirection.visible; text: "Direction" }
        ComboBox {
            id: animationDirection
            visible: panel.animation === "wave"
            width: parent.width
            model: ["right", "left", "down", "up", "out", "in"]
            currentIndex: model.indexOf(panel.direction)
            onActivated: panel.direction = currentText
        }
        SectionLabel { text: "Period  " + animationPeriod.value + " ms" }
        Slider { id: animationPeriod; width: parent.width; from: 300; to: 60000; stepSize: 100; value: 4000 }
        SectionLabel { text: "Brightness  " + animationBrightness.value + "%" }
        Slider { id: animationBrightness; width: parent.width; from: 1; to: 100; stepSize: 1; value: 100 }
        GButton {
            label: "Start animation"
            enabled: panel.animation !== "starlight" || backgroundHex.acceptableInput
            onClicked: backend.applyAnimation(panel.animation, ctx.hex(ctx.paintColor), ctx.hex(panel.starBackground),
                                              animationPeriod.value, animationBrightness.value, panel.direction)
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
