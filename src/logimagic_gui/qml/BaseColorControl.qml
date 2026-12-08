import QtQuick
import QtQuick.Controls

Row {
    id: control
    readonly property string value: toggle.checked ? hex.text : ""
    readonly property bool valid: !toggle.checked || hex.acceptableInput
    spacing: 8

    function load(color) {
        toggle.checked = !!color
        hex.text = color || "203060"
    }

    Switch {
        id: toggle
        text: "Base color"
    }
    TextField {
        id: hex
        visible: toggle.checked
        anchors.verticalCenter: parent.verticalCenter
        width: 92
        text: "203060"
        validator: RegularExpressionValidator { regularExpression: /[0-9a-fA-F]{6}/ }
    }
}
