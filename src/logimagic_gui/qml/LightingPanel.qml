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
    property int rippleCount: 0
    property var rippleColors: ["ff3048", "37cffa", "9a5cff"]
    readonly property var audioStyles: [
        {key: "headroom", label: "Headroom", colors: ["22d653", "ffc447", "ff3030"]},
        {key: "spectrum", label: "Spectrum", colors: ["ff4730", "a5eb38", "4389ff"]},
        {key: "thermal", label: "Thermal", colors: ["33148c", "f14036", "fff589"]},
        {key: "mono", label: "Monochrome", colors: ["45f5c6"]}
    ]
    property int audioStyleIndex: 1
    readonly property var audioStyle: audioStyles[audioStyleIndex]
    property int audioColorCount: 3
    property var audioColors: audioStyles[1].colors.slice()
    readonly property bool audioSelected: animation === "audio"

    function selectAudioStyle(index) {
        audioStyleIndex = index
        audioColors = audioStyle.colors.slice()
        audioColorCount = audioColors.length
    }

    function applyRipple() {
        backend.applyRipple(ctx.zone, rippleCount === 1 ? [ctx.hex(ctx.paintColor)]
                            : rippleColors.slice(0, rippleCount), rippleBase.value)
    }

    function selectPreset(effect) {
        if (ctx.effect !== effect && (effect === "cycle" || effect === "breathing"))
            periodSlider.value = effect === "cycle" ? 8000 : 4000
        ctx.effect = effect
        applyPreset()
    }

    function applyPreset() {
        if (ctx.device === "g515" && ctx.effect === "ripple") {
            applyRipple()
            return
        }
        backend.applyEffect(ctx.zone, ctx.effect, ctx.hex(ctx.paintColor),
                            periodSlider.value, brightSlider.value)
    }

    function loadSaved() {
        const saved = backend.lightEffect
        audioBase.load(saved.effect === "audio" ? saved.base_color : "")
        audioAngle.value = saved.effect === "audio" ? saved.angle ?? 0 : 0
        audioSensitivity.value = saved.effect === "audio" ? saved.sensitivity ?? 100 : 100
        rippleBase.load(saved.effect === "ripple" ? saved.base_color : "")
        if (ctx.isMouse) animation = "audio"
        if (saved.effect !== "audio") {
            selectAudioStyle(1)
            if (audioSelected && !ctx.isMouse) animation = "breathing"
            if (!saved.software) animationBrightness.value = 100
        }
        if (saved.effect === "freestyle") {
            ctx.lightTab = 1
            return
        }
        if (saved.software && (saved.effect === "audio" || saved.tab === "animations" || (!saved.tab
                && (ctx.device === "g512" || saved.effect === "wave" || saved.effect === "starlight")))) {
            animation = saved.effect
            if (saved.period) animationPeriod.value = saved.period
            animationBrightness.value = saved.brightness
            if (saved.direction) direction = saved.direction
            if (saved.background) starBackground = "#" + saved.background
            if (saved.effect === "audio") {
                const styleIndex = audioStyles.findIndex(style => style.key === saved.style)
                selectAudioStyle(styleIndex < 0 ? 1 : styleIndex)
                if (saved.palette && saved.palette.length) {
                    const count = audioStyle.key === "mono" ? 1 : Math.min(3, saved.palette.length)
                    audioColors = saved.palette.slice(0, count).concat(audioColors.slice(count))
                    audioColorCount = count
                }
            }
            ctx.lightTab = 2
        } else {
            if (saved.tab === "presets") ctx.lightTab = 0
            ctx.effect = saved.effect || "fixed"
            periodSlider.value = saved.period || (ctx.effect === "cycle" ? 8000 : 4000)
            brightSlider.value = saved.brightness || 100
        }
        if (saved.color) ctx.paintColor = "#" + saved.color
        if (ctx.device === "g515" && saved.effect === "ripple") {
            rippleCount = saved.palette && saved.palette.length ? saved.palette.length : saved.color ? 1 : 0
            if (rippleCount > 1)
                rippleColors = saved.palette.concat(rippleColors).slice(0, 3)
        }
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
        TabText { text: "Animations"; visible: backend.perKey || ctx.isMouse; active: ctx.lightTab === 2; onClicked: ctx.lightTab = 2 }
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
                     || (ctx.device === "g515" && ctx.effect === "ripple" && panel.rippleCount === 1)
            color: ctx.paintColor
            onPicked: (value) => { ctx.paintColor = value; panel.applyPreset() }
        }
        Column {
            visible: ctx.device === "g515" && ctx.effect === "ripple"
            width: parent.width
            spacing: 8
            SectionLabel { text: "Ripple colors" }
            ComboBox {
                width: parent.width
                model: ["Stock", "1 color", "2 colors", "3 colors"]
                currentIndex: panel.rippleCount
                onActivated: index => panel.rippleCount = index
            }
            Repeater {
                model: parent.visible && panel.rippleCount > 1 ? panel.rippleCount : 0
                delegate: Row {
                    required property int index
                    spacing: 8
                    Rectangle {
                        width: 22; height: 22; radius: 11
                        anchors.verticalCenter: parent.verticalCenter
                        color: /^[0-9a-fA-F]{6}$/.test(paletteHex.text) ? "#" + paletteHex.text : Theme.panelRaised
                    }
                    TextField {
                        id: paletteHex
                        width: 100
                        placeholderText: "Color " + (index + 1)
                        text: panel.rippleColors[index]
                        validator: RegularExpressionValidator { regularExpression: /[0-9a-fA-F]{6}/ }
                        onTextEdited: {
                            const colors = panel.rippleColors.slice()
                            colors[index] = text
                            panel.rippleColors = colors
                        }
                    }
                }
            }
            BaseColorControl { id: rippleBase }
            GButton {
                label: "Apply Ripple"
                enabled: rippleBase.valid && (panel.rippleCount < 2
                         || panel.rippleColors.slice(0, panel.rippleCount).every(c => /^[0-9a-fA-F]{6}$/.test(c)))
                onClicked: panel.applyRipple()
            }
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
                model: ctx.isMouse ? [["audio", "Audio Visualizer"]] : [["breathing", "Breathing", 4000], ["cycle", "Color cycle", 8000],
                        ["wave", "Color wave", 4000], ["starlight", "Starlight", 1500],
                        ["audio", "Audio Visualizer"]]
                delegate: Chip {
                    required property var modelData
                    label: modelData[1]
                    on: panel.animation === modelData[0]
                    onClicked: {
                        panel.animation = modelData[0]
                        if (modelData[2]) animationPeriod.value = modelData[2]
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
        Column {
            visible: panel.audioSelected
            width: parent.width
            spacing: 8
            SectionLabel { text: "Style" }
            ComboBox {
                width: parent.width
                model: panel.audioStyles
                textRole: "label"
                currentIndex: panel.audioStyleIndex
                onActivated: index => panel.selectAudioStyle(index)
            }
            SectionLabel { text: "Palette" }
            ComboBox {
                visible: panel.audioStyle.key !== "mono"
                width: parent.width
                model: ["1 color", "2 colors", "3 colors"]
                currentIndex: panel.audioColorCount - 1
                onActivated: index => panel.audioColorCount = index + 1
            }
            Repeater {
                model: panel.audioSelected ? panel.audioColorCount : 0
                delegate: Row {
                    required property int index
                    spacing: 8
                    Rectangle {
                        width: 22; height: 22; radius: 11
                        anchors.verticalCenter: parent.verticalCenter
                        color: colorField.acceptableInput ? "#" + colorField.text : Theme.panelRaised
                    }
                    TextField {
                        id: colorField
                        width: 100
                        placeholderText: "Color " + (index + 1)
                        text: panel.audioColors[index]
                        validator: RegularExpressionValidator { regularExpression: /[0-9a-fA-F]{6}/ }
                        onTextEdited: {
                            const colors = panel.audioColors.slice()
                            colors[index] = text
                            panel.audioColors = colors
                        }
                    }
                }
            }
        }
        Column {
            visible: panel.audioSelected && !ctx.isMouse
            width: parent.width
            spacing: 5
            SectionLabel { text: "Angle  " + audioAngle.value + "°" }
            Slider { id: audioAngle; width: parent.width; from: 0; to: 359; stepSize: 1; snapMode: Slider.SnapAlways }
            Text {
                text: "From spacebar · 0° up · 90° right"
                color: Theme.textSoft; font.family: Theme.font; font.pixelSize: 12
            }
        }
        Column {
            visible: panel.audioSelected && panel.audioStyle.key === "spectrum"
            width: parent.width
            spacing: 5
            SectionLabel { text: "Input sensitivity  " + audioSensitivity.value + "%" }
            Slider {
                id: audioSensitivity
                width: parent.width
                from: 25; to: 300; stepSize: 5; value: 100
                snapMode: Slider.SnapAlways
            }
        }
        BaseColorControl { id: audioBase; visible: panel.audioSelected }
        SectionLabel { visible: !panel.audioSelected; text: "Period  " + animationPeriod.value + " ms" }
        Slider {
            id: animationPeriod
            visible: !panel.audioSelected
            width: parent.width
            from: 300; to: 60000; stepSize: 100; value: 4000
        }
        SectionLabel { text: "Brightness  " + animationBrightness.value + "%" }
        Slider { id: animationBrightness; width: parent.width; from: 1; to: 100; stepSize: 1; value: 100 }
        GButton {
            label: panel.audioSelected ? "Start visualizer" : "Start animation"
            enabled: panel.audioSelected
                     ? audioBase.valid && panel.audioColors.slice(0, panel.audioColorCount).every(c => /^[0-9a-fA-F]{6}$/.test(c))
                     : panel.animation !== "starlight" || backgroundHex.acceptableInput
            onClicked: {
                if (panel.audioSelected) {
                    backend.applyAudio(panel.audioStyle.key, panel.audioColors.slice(0, panel.audioColorCount),
                                       animationBrightness.value, audioBase.value, audioAngle.value,
                                       audioSensitivity.value)
                } else {
                    backend.applyAnimation(panel.animation, ctx.hex(ctx.paintColor), ctx.hex(panel.starBackground),
                                           animationPeriod.value, animationBrightness.value, panel.direction)
                }
            }
        }
        GButton {
            visible: panel.audioSelected
            label: backend.deskLinked ? "Stop linked visualizer" : "Link all devices"
            onClicked: backend.toggleDeskLink()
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
