import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: editor
    signal back

    property string stage: "library"
    property string entryName: ""
    readonly property var draft: backend.macroEditor
    readonly property var modes: [
        { key: "once", title: "No repeat", description: "Play once per press" },
        { key: "held", title: "Repeat while holding", description: "Repeat until release" },
        { key: "toggle", title: "Toggle", description: "Press again to stop" },
        { key: "sequence", title: "Sequence", description: "Choose steps for press, hold and release" }
    ]

    function modeTitle(key) {
        const mode = modes.find(option => option.key === key)
        return mode ? mode.title : key
    }
    function open(name) {
        backend.editClose()
        stage = "library"
        if (name === "+new" || name === "+type") {
            entryName = ""
            nameInput.text = ""
            if (name === "+type") {
                entryName = "New macro"
                stage = "type"
            } else {
                stage = "name"
                nameInput.forceActiveFocus()
            }
        } else if (name !== "") {
            backend.editOpen(name)
            if (backend.macroEditor.open)
                stage = "edit"
        }
    }
    function goBack() {
        if (stage === "library") {
            back()
        } else if (stage === "type") {
            stage = "name"
            nameInput.forceActiveFocus()
        } else if (stage === "edit" && draft.dirty) {
            discard.open()
        } else {
            open("")
        }
    }
    function nameNext() {
        if (backend.macroNameProblem(nameInput.text) === "") {
            entryName = nameInput.text.trim()
            stage = "type"
        }
    }
    function startRecording(section) {
        backend.editRecordStart(section)
        recordingPad.forceActiveFocus()
    }
    function showStep(kind, section) {
        stepDialog.kind = kind
        stepDialog.section = section
        stepText.text = ""
        delayInput.value = 50
        mouseButton.currentIndex = 0
        commandGroup.currentIndex = 0
        commandChoice.currentIndex = 0
        stepDialog.open()
    }

    component Heading: Text {
        color: Theme.text
        font.family: Theme.font
        font.pixelSize: 24
        font.weight: Font.DemiBold
    }
    component Note: Text {
        color: Theme.muted
        font.family: Theme.font
        font.pixelSize: 13
        wrapMode: Text.Wrap
    }
    component Field: TextField {
        color: Theme.text
        placeholderTextColor: Theme.muted
        selectByMouse: true
        font.family: Theme.font
        background: Rectangle {
            radius: 4
            color: Theme.background
            border.color: Theme.lineHigh
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: 16

        RowLayout {
            Layout.fillWidth: true
            GButton { label: "Back"; enabled: !editor.draft.recording; onClicked: editor.goBack() }
            Heading {
                text: ({ library: "Macros", name: "Name your macro", type: "Choose how it plays", edit: "Edit macro" })[editor.stage]
            }
            Item { Layout.fillWidth: true }
            GButton {
                label: "Create macro"
                primary: true
                visible: editor.stage === "library"
                onClicked: editor.open("+new")
            }
        }

        Note {
            Layout.fillWidth: true
            visible: text !== ""
            text: editor.draft.error || ""
            color: Theme.bad
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: ({ library: 0, name: 1, type: 2, edit: 3 })[editor.stage]

            ScrollView {
                contentWidth: availableWidth
                ColumnLayout {
                    width: parent.width
                    spacing: 8
                    Note { visible: backend.macros.length === 0; text: "Create a macro to add it to the library." }
                    Repeater {
                        model: editor.stage === "library" ? backend.macros : []
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: entry.implicitHeight + 24
                            color: Theme.panel
                            radius: 5
                            RowLayout {
                                id: entry
                                anchors.fill: parent
                                anchors.margins: 12
                                spacing: 12
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.name
                                    elide: Text.ElideRight
                                    color: Theme.text
                                    font.family: Theme.font
                                    font.pixelSize: 16
                                }
                                Note { text: editor.modeTitle(modelData.mode) }
                                GButton { label: "Edit"; onClicked: editor.open(modelData.name) }
                                GButton {
                                    label: "Duplicate"
                                    onClicked: {
                                        const name = backend.macroDuplicate(modelData.name)
                                        if (name)
                                            editor.open(name)
                                    }
                                }
                                GButton {
                                    label: "Delete"
                                    danger: true
                                    onClicked: {
                                        deleteDialog.macroName = modelData.name
                                        deleteDialog.open()
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Item {
                ColumnLayout {
                    anchors.centerIn: parent
                    width: Math.min(420, parent.width)
                    Field {
                        id: nameInput
                        Layout.fillWidth: true
                        placeholderText: "Macro name"
                        onAccepted: editor.nameNext()
                    }
                    Note {
                        text: nameInput.text ? backend.macroNameProblem(nameInput.text) : ""
                        color: Theme.bad
                    }
                    GButton {
                        label: "Continue"
                        primary: true
                        enabled: nameInput.text.trim() !== "" && !backend.macroNameProblem(nameInput.text)
                        onClicked: editor.nameNext()
                    }
                }
            }

            Item {
                ColumnLayout {
                    anchors.centerIn: parent
                    width: Math.min(440, parent.width)
                    Heading { Layout.fillWidth: true; text: editor.entryName; elide: Text.ElideRight }
                    Repeater {
                        model: editor.modes
                        delegate: RowLayout {
                            required property var modelData
                            GButton {
                                Layout.preferredWidth: 206
                                label: modelData.title
                                onClicked: {
                                    backend.editNew(editor.entryName, modelData.key)
                                    editor.stage = "edit"
                                }
                            }
                            Note { Layout.fillWidth: true; text: modelData.description }
                        }
                    }
                }
            }

            ColumnLayout {
                spacing: 12
                RowLayout {
                    enabled: !editor.draft.recording
                    Field {
                        Layout.fillWidth: true
                        placeholderText: "Macro name"
                        text: editor.draft.name || ""
                        onTextEdited: backend.editSetName(text)
                    }
                    ComboBox {
                        model: editor.modes
                        textRole: "title"
                        currentIndex: editor.modes.findIndex(mode => mode.key === editor.draft.mode)
                        onActivated: index => backend.editSetMode(editor.modes[index].key)
                    }
                }
                RowLayout {
                    enabled: !editor.draft.recording
                    CheckBox {
                        text: "Use standard delays"
                        checked: editor.draft.standard || false
                        onClicked: backend.editSetStandard(checked, standardDelay.value)
                    }
                    SpinBox {
                        id: standardDelay
                        from: 1
                        to: 600000
                        editable: true
                        value: editor.draft.standardMs || 50
                        enabled: editor.draft.standard || false
                        onValueModified: backend.editSetStandard(true, value)
                    }
                    Note { text: "ms"; visible: editor.draft.standard || false }
                    CheckBox {
                        text: "Show key down/up"
                        checked: editor.draft.showUpDown || false
                        onClicked: backend.editShowUpDown(checked)
                    }
                }

                ScrollView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    contentWidth: availableWidth
                    ColumnLayout {
                        width: parent.width
                        spacing: 14
                        Repeater {
                            model: editor.stage === "edit" ? editor.draft.sections || [] : []
                            delegate: ColumnLayout {
                                id: section
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: 6
                                RowLayout {
                                    Heading { Layout.fillWidth: true; text: section.modelData.title; font.pixelSize: 16 }
                                    Button {
                                        text: section.modelData.rows.length ? "Add step" : "Start now"
                                        enabled: !editor.draft.recording
                                        onClicked: addSteps.open()
                                        Menu {
                                            id: addSteps
                                            MenuItem {
                                                text: "Record keystrokes and clicks"
                                                onTriggered: editor.startRecording(section.modelData.key)
                                            }
                                            MenuItem {
                                                text: "Text"
                                                onTriggered: editor.showStep("text", section.modelData.key)
                                            }
                                            MenuItem {
                                                text: "Delay"
                                                onTriggered: editor.showStep("delay", section.modelData.key)
                                            }
                                            MenuItem {
                                                text: "Mouse click"
                                                onTriggered: editor.showStep("mouse", section.modelData.key)
                                            }
                                            MenuItem {
                                                text: "System and commands"
                                                onTriggered: editor.showStep("command", section.modelData.key)
                                            }
                                            MenuItem {
                                                text: "Launch application"
                                                onTriggered: editor.showStep("launch", section.modelData.key)
                                            }
                                        }
                                    }
                                }
                                Repeater {
                                    model: section.modelData.rows
                                    delegate: Rectangle {
                                        required property int index
                                        required property var modelData
                                        Layout.fillWidth: true
                                        implicitHeight: 42
                                        color: Theme.panel
                                        radius: 4
                                        RowLayout {
                                            anchors.fill: parent
                                            anchors.leftMargin: 12
                                            anchors.rightMargin: 6
                                            Note { text: modelData.kind; Layout.preferredWidth: 65 }
                                            Text {
                                                Layout.fillWidth: true
                                                text: modelData.label + (modelData.detail ? " · " + modelData.detail : "")
                                                color: Theme.text
                                                font.family: Theme.font
                                                elide: Text.ElideRight
                                            }
                                            SpinBox {
                                                visible: modelData.kind === "delay"
                                                from: 0
                                                to: 600000
                                                editable: true
                                                value: modelData.delay || 0
                                                enabled: !editor.draft.recording
                                                onValueModified: backend.editSetDelay(section.modelData.key, modelData.indices[0], value)
                                            }
                                            Button {
                                                text: "↑"
                                                enabled: index > 0 && !editor.draft.recording
                                                Accessible.name: "Move step up"
                                                onClicked: backend.editMove(section.modelData.key, index, index - 1)
                                            }
                                            Button {
                                                text: "↓"
                                                enabled: index < section.modelData.rows.length - 1 && !editor.draft.recording
                                                Accessible.name: "Move step down"
                                                onClicked: backend.editMove(section.modelData.key, index, index + 1)
                                            }
                                            Button {
                                                text: "Remove"
                                                enabled: !editor.draft.recording
                                                onClicked: backend.editDelete(section.modelData.key, index)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                RowLayout {
                    Layout.alignment: Qt.AlignRight
                    enabled: !editor.draft.recording
                    GButton { label: "Reset"; onClicked: backend.editReset() }
                    GButton { label: "Save"; primary: true; onClicked: if (backend.editSave()) editor.open("") }
                }
            }
        }
    }

    Rectangle {
        id: recordingPad
        anchors.fill: parent
        z: 1
        visible: editor.stage === "edit" && !!editor.draft.recording
        color: Qt.rgba(0.03, 0.04, 0.06, 0.96)
        onVisibleChanged: if (visible) forceActiveFocus()
        Keys.onPressed: event => {
            backend.recordKey(event.key, event.nativeScanCode || 0, event.text, true, event.isAutoRepeat)
            event.accepted = true
        }
        Keys.onReleased: event => {
            backend.recordKey(event.key, event.nativeScanCode || 0, event.text, false, event.isAutoRepeat)
            event.accepted = true
        }
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onPressed: mouse => {
                recordingPad.forceActiveFocus()
                backend.recordMouse(mouse.button, true)
            }
            onReleased: mouse => backend.recordMouse(mouse.button, false)
        }
        ColumnLayout {
            anchors.centerIn: parent
            spacing: 12
            Heading { text: "Recording"; Layout.alignment: Qt.AlignHCenter }
            Note {
                Layout.alignment: Qt.AlignHCenter
                text: "Press keys or click inside this area."
            }
            GButton {
                Layout.alignment: Qt.AlignHCenter
                label: "Stop recording"
                primary: true
                onClicked: backend.editRecordStop()
            }
        }
    }

    Dialog {
        id: stepDialog
        anchors.centerIn: parent
        width: 450
        modal: true
        property string kind
        property string section
        title: ({ text: "Add text", launch: "Launch application", delay: "Add delay", mouse: "Add mouse click", command: "System and commands" })[kind] || ""
        contentItem: ColumnLayout {
            Field {
                id: stepText
                Layout.fillWidth: true
                visible: stepDialog.kind === "text" || stepDialog.kind === "launch"
                placeholderText: stepDialog.kind === "launch" ? "Program and arguments" : "Text to type"
            }
            SpinBox {
                id: delayInput
                visible: stepDialog.kind === "delay"
                from: 0
                to: 600000
                editable: true
                value: 50
            }
            ComboBox {
                id: mouseButton
                visible: stepDialog.kind === "mouse"
                model: ["Left", "Right", "Middle", "Back", "Forward"]
            }
            ComboBox {
                id: commandGroup
                visible: stepDialog.kind === "command"
                Layout.fillWidth: true
                model: backend.macroCommandGroups
                textRole: "name"
                valueRole: "items"
                Accessible.name: "Command category"
            }
            ComboBox {
                id: commandChoice
                visible: stepDialog.kind === "command"
                Layout.fillWidth: true
                model: commandGroup.currentValue || []
                textRole: "name"
                valueRole: "id"
                Accessible.name: "Command"
            }
            Note {
                Layout.fillWidth: true
                visible: stepDialog.kind === "command" && text !== ""
                text: commandChoice.model[commandChoice.currentIndex]?.shortcut || ""
            }
            Note {
                Layout.fillWidth: true
                visible: text !== ""
                text: (stepDialog.kind === "text" && backend.textProblem(stepText.text)) || editor.draft.error || ""
                color: Theme.bad
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                GButton { label: "Cancel"; onClicked: stepDialog.close() }
                GButton {
                    label: "Add"
                    primary: true
                    enabled: stepDialog.kind === "delay" || stepDialog.kind === "mouse"
                             || (stepDialog.kind === "command" ? commandChoice.currentIndex >= 0 : stepText.text !== "")
                    onClicked: {
                        let ok = false
                        if (stepDialog.kind === "text")
                            ok = backend.editAddText(stepDialog.section, stepText.text)
                        else if (stepDialog.kind === "launch")
                            ok = backend.editAddLaunch(stepDialog.section, stepText.text)
                        else if (stepDialog.kind === "delay")
                            ok = backend.editAddDelay(stepDialog.section, delayInput.value)
                        else if (stepDialog.kind === "command")
                            ok = backend.editAddCommand(stepDialog.section, commandChoice.currentValue)
                        else
                            ok = backend.editAddMouse(stepDialog.section, mouseButton.currentIndex + 1, "click")
                        if (ok)
                            stepDialog.close()
                    }
                }
            }
        }
    }

    Dialog {
        id: discard
        anchors.centerIn: parent
        title: "Discard unsaved macro changes?"
        modal: true
        standardButtons: Dialog.Discard | Dialog.Cancel
        onDiscarded: { close(); editor.open("") }
    }

    Dialog {
        id: deleteDialog
        property string macroName
        anchors.centerIn: parent
        width: Math.min(420, parent.width - 32)
        title: "Delete macro?"
        modal: true
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: Note { text: deleteDialog.macroName + " will be removed from the library." }
        onAccepted: backend.macroDelete(macroName)
    }
}
