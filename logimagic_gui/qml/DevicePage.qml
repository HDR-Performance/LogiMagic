import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One device: a left rail like G HUB's (Lighting, Assignments), the
// LIGHTSYNC-style panel, and the device canvas.
Item {
    id: page
    required property QtObject theme
    signal back

    property int panelTab: 0          // 0 presets, 1 freestyle
    property bool brush: true
    property color paintColor: "#ff3030"
    property var selected: ({})
    property string zone: "all"
    property string effect: "fixed"

    readonly property bool perKey: backend.perKey
    readonly property var effectsForZone: {
        var ids = []
        for (var i = 0; i < backend.lightZones.length; i++) {
            var z = backend.lightZones[i]
            if (page.zone === "all" || z.name === page.zone) ids = ids.concat(z.effects)
        }
        return ids
    }

    function hex(c) { return c.toString().slice(1, 7) }
    function selectedList() { return Object.keys(selected).map(Number) }
    function setSelected(list, add) {
        var s = add ? Object.assign({}, selected) : {}
        for (var i = 0; i < list.length; i++) s[String(list[i])] = true
        selected = s
    }
    function applyPreset() {
        if (effect === "off") backend.applyEffect(zone, "off", "", 0, 0)
        else if (effect === "cycle") backend.applyEffect(zone, "cycle", "", periodSlider.value, brightSlider.value)
        else backend.applyEffect(zone, "fixed", hex(paintColor), 0, 0)
    }

    component Rail: Rectangle {
        property string glyph
        property string tip
        property bool active: false
        signal clicked
        width: 48; height: 48; radius: 10
        color: active ? page.theme.accent : "transparent"
        opacity: enabled ? 1 : 0.35
        Text {
            anchors.centerIn: parent
            text: parent.glyph
            color: parent.active ? "#06121a" : page.theme.text
            font.pixelSize: 20
        }
        ToolTip.visible: hover.containsMouse
        ToolTip.text: tip
        MouseArea { id: hover; anchors.fill: parent; hoverEnabled: true; onClicked: parent.clicked() }
    }
    component TabText: Text {
        property bool active
        signal clicked
        color: active ? page.theme.text : page.theme.muted
        font.family: page.theme.font
        font.pixelSize: 14
        font.weight: Font.DemiBold
        font.capitalization: Font.AllUppercase
        Rectangle {
            anchors.top: parent.bottom; anchors.topMargin: 4
            width: parent.width; height: 2; color: page.theme.accent
            visible: parent.active
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: parent.clicked() }
    }
    component Small: Text {
        color: page.theme.muted
        font.family: page.theme.font
        font.pixelSize: 12
        font.capitalization: Font.AllUppercase
        font.letterSpacing: 1
    }
    component Chip: Rectangle {
        id: chip
        property string label
        property bool on: false
        signal clicked
        implicitWidth: chipText.implicitWidth + 24
        implicitHeight: 30
        radius: 15
        color: on ? page.theme.accent : page.theme.panelRaised
        Text {
            id: chipText
            anchors.centerIn: parent
            text: chip.label
            color: chip.on ? "#06121a" : page.theme.text
            font.family: page.theme.font
            font.pixelSize: 12
            font.weight: Font.DemiBold
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: chip.clicked() }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 18

        // ---- left rail --------------------------------------------------
        Column {
            Layout.alignment: Qt.AlignTop
            spacing: 14
            Rail { glyph: "←"; tip: "All devices"; onClicked: page.back() }
            Item { width: 1; height: 10 }
            Rail { glyph: "✺"; tip: "Lighting"; active: true }
            Rail { glyph: "⊞"; tip: "Assignments (coming next)"; enabled: false }
            Rail { glyph: "⚙"; tip: "Device settings (coming next)"; enabled: false }
        }

        // ---- LIGHTSYNC panel --------------------------------------------
        Rectangle {
            Layout.preferredWidth: 360
            Layout.fillHeight: true
            radius: page.theme.radius
            color: page.theme.panel
            border.color: page.theme.line

            Flickable {
                anchors.fill: parent
                anchors.margins: 22
                contentHeight: panelColumn.implicitHeight
                clip: true

                Column {
                    id: panelColumn
                    width: parent.width
                    spacing: 18

                    Text {
                        text: "Lighting"
                        color: page.theme.text
                        font.family: page.theme.font
                        font.pixelSize: 24
                        font.weight: Font.DemiBold
                    }
                    Row {
                        spacing: 22
                        TabText { text: "Presets"; active: page.panelTab === 0; onClicked: page.panelTab = 0 }
                        TabText {
                            text: "Freestyle"; visible: page.perKey
                            active: page.panelTab === 1; onClicked: page.panelTab = 1
                        }
                    }

                    // -- presets --
                    Column {
                        visible: page.panelTab === 0
                        width: parent.width
                        spacing: 14
                        Small { text: "Zone"; visible: backend.lightZones.length > 1 }
                        Flow {
                            width: parent.width; spacing: 8
                            visible: backend.lightZones.length > 1
                            Chip { label: "All"; on: page.zone === "all"; onClicked: page.zone = "all" }
                            Repeater {
                                model: backend.lightZones
                                delegate: Chip {
                                    required property var modelData
                                    label: modelData.name.charAt(0).toUpperCase() + modelData.name.slice(1)
                                    on: page.zone === modelData.name
                                    onClicked: page.zone = modelData.name
                                }
                            }
                        }
                        Small { text: "Effect" }
                        Flow {
                            width: parent.width; spacing: 8
                            Chip {
                                label: "Fixed"; on: page.effect === "fixed"
                                onClicked: { page.effect = "fixed"; page.applyPreset() }
                            }
                            Chip {
                                label: "Color cycle"; on: page.effect === "cycle"
                                visible: page.effectsForZone.indexOf(3) >= 0
                                onClicked: { page.effect = "cycle"; page.applyPreset() }
                            }
                            Chip {
                                label: "Off"; on: page.effect === "off"
                                onClicked: { page.effect = "off"; page.applyPreset() }
                            }
                        }
                        ColorPicker {
                            theme: page.theme
                            visible: page.effect === "fixed"
                            color: page.paintColor
                            onPicked: (value) => { page.paintColor = value; page.applyPreset() }
                        }
                        Column {
                            visible: page.effect === "cycle"
                            width: parent.width
                            spacing: 6
                            Small { text: "Rate  " + (periodSlider.value / 1000).toFixed(1) + " s" }
                            Slider {
                                id: periodSlider
                                width: parent.width
                                from: 1000; to: 20000; stepSize: 500; value: 8000
                                onMoved: page.applyPreset()
                            }
                            Small { text: "Brightness  " + brightSlider.value + "%" }
                            Slider {
                                id: brightSlider
                                width: parent.width
                                from: 1; to: 100; stepSize: 1; value: 100
                                onMoved: page.applyPreset()
                            }
                        }
                    }

                    // -- freestyle --
                    Column {
                        visible: page.panelTab === 1
                        width: parent.width
                        spacing: 14
                        Small { text: "Selection mode" }
                        Row {
                            spacing: 8
                            Chip { label: "Brush"; on: page.brush; onClicked: page.brush = true }
                            Chip { label: "Select"; on: !page.brush; onClicked: page.brush = false }
                        }
                        Small { text: "Color" }
                        ColorPicker {
                            theme: page.theme
                            color: page.paintColor
                            onPicked: (value) => {
                                page.paintColor = value
                                if (!page.brush && page.selectedList().length)
                                    backend.paintKeys(page.selectedList(), page.hex(value))
                            }
                        }
                        Row {
                            spacing: 8
                            visible: !page.brush
                            Chip {
                                label: "Color selection"
                                on: true
                                onClicked: backend.paintKeys(page.selectedList(), page.hex(page.paintColor))
                            }
                            Chip { label: "Select all"; onClicked: page.setSelected(backend.layoutKeys.map(k => k.usage), false) }
                            Chip { label: "Clear"; onClicked: page.selected = ({}) }
                        }
                        Small { text: "Colors on device" }
                        Repeater {
                            model: backend.colorsOnDevice
                            delegate: Row {
                                required property var modelData
                                spacing: 10
                                Rectangle {
                                    width: 22; height: 22; radius: 11
                                    color: "#" + modelData.hex
                                    border.color: page.theme.line
                                }
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "#" + modelData.hex.toUpperCase() + "   " + modelData.count + " keys"
                                    color: page.theme.text
                                    font.family: page.theme.font
                                    font.pixelSize: 13
                                }
                                MouseArea {
                                    width: 220; height: 22
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: { page.brush = false; page.setSelected(modelData.usages, false) }
                                }
                            }
                        }
                    }
                }
            }
        }

        // ---- device canvas ----------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 16

            RowLayout {
                Text {
                    text: backend.lightName
                    color: page.theme.text
                    font.family: page.theme.font
                    font.pixelSize: 30
                    font.weight: Font.DemiBold
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: backend.lightStatus
                    color: page.theme.muted
                    font.family: page.theme.font
                    font.pixelSize: 13
                }
            }

            KeyboardView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: page.perKey
                theme: page.theme
                keys: backend.layoutKeys
                colors: backend.keyColors
                selected: page.selected
                onKeyTouched: (usage, first) => {
                    if (page.panelTab !== 1) page.panelTab = 1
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

            // G502: a drawing of the two lit zones
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !page.perKey
                Rectangle {
                    id: mouseBody
                    anchors.centerIn: parent
                    width: 190; height: 300; radius: 95
                    color: "#1a1c22"
                    border.color: page.theme.line
                    Rectangle {   // Primary: the light strip along the side
                        x: parent.width - 26; y: 110
                        width: 8; height: 110; radius: 4
                        color: backend.zoneColor("primary")
                    }
                    Rectangle {   // Logo
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 200
                        width: 42; height: 42; radius: 21
                        color: "transparent"
                        border.width: 4
                        border.color: backend.zoneColor("logo")
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 60
                        text: "G502"
                        color: page.theme.muted
                        font.pixelSize: 14
                    }
                }
            }

            Flow {
                Layout.fillWidth: true
                spacing: 10
                visible: page.perKey && page.panelTab === 1
                Small { text: "Quick group"; anchors.verticalCenter: undefined }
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
        }
    }
}
