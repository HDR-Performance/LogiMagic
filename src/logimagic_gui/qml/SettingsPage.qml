import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// App settings, laid out like G HUB's General Settings: a sidebar and rows.
// "MCP & agents" holds everything needed to connect an agent to LogiMagic.
Item {
    id: page
    property string tab: "mcp"

    component SideItem: Rectangle {
        id: side
        property string label
        property string key
        property string icon
        width: 220; height: 42; radius: 4
        color: page.tab === key ? Theme.panelRaised : (area.containsMouse ? Qt.rgba(1, 1, 1, 0.04) : "transparent")
        Row {
            anchors.verticalCenter: parent.verticalCenter
            x: 12; spacing: 12
            Icon { name: side.icon; size: 18; color: page.tab === side.key ? Theme.accent : Theme.textSoft }
            Text {
                text: side.label
                color: page.tab === side.key ? Theme.text : Theme.textSoft
                font.family: Theme.font; font.pixelSize: 14; font.weight: Font.DemiBold
            }
        }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.tab = side.key }
    }
    component Code: Rectangle {
        id: code
        property string text
        Layout.fillWidth: true
        implicitHeight: codeText.implicitHeight + 24
        radius: 4
        color: Theme.background
        border.color: Theme.line
        Text {
            id: codeText
            anchors.left: parent.left; anchors.right: copy.left
            anchors.margins: 12
            anchors.verticalCenter: parent.verticalCenter
            text: code.text
            wrapMode: Text.WrapAnywhere
            color: Theme.textSoft; font.family: Theme.mono; font.pixelSize: 12
        }
        GButton {
            id: copy
            anchors.right: parent.right; anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            label: copied.running ? "Copied" : "Copy"
            onClicked: { backend.copyText(code.text); copied.restart() }
            Timer { id: copied; interval: 1500 }
        }
    }
    component Heading: Text {
        color: Theme.text; font.family: Theme.font; font.pixelSize: 15; font.weight: Font.DemiBold
        Layout.topMargin: 22
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.preferredWidth: 252
            Layout.fillHeight: true
            color: Theme.panel
            Column {
                anchors.fill: parent
                anchors.margins: 16
                spacing: 4
                Text {
                    text: "Settings"
                    color: Theme.text; font.family: Theme.font; font.pixelSize: 22; font.weight: Font.DemiBold
                    bottomPadding: 14
                }
                SideItem { label: "General"; key: "general"; icon: "settings" }
                SideItem { label: "MCP & agents"; key: "mcp"; icon: "plug" }
                SideItem { label: "About"; key: "about"; icon: "info" }
            }
        }

        Flickable {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentHeight: content.implicitHeight + 60
            clip: true

            ColumnLayout {
                id: content
                x: 40; y: 28
                width: Math.min(parent.width - 80, 860)
                spacing: 0

                // ---- General ----
                ColumnLayout {
                    visible: page.tab === "general"
                    Layout.fillWidth: true
                    spacing: 0
                    Text { text: "General"; color: Theme.text; font.family: Theme.font; font.pixelSize: 24; font.weight: Font.DemiBold; Layout.bottomMargin: 10 }
                    SettingRow {
                        title: "Start LogiMagic when I log in"
                        subtitle: "Runs the LogiMagic service in the background (a systemd user service), so lighting, DPI and assignments apply without opening this window."
                        Toggle { checked: backend.loginService; onToggled: (value) => backend.setLoginService(value) }
                    }
                    SettingRow {
                        title: "Run G502 assignments when LogiMagic starts"
                        subtitle: "Macros and the DPI and scroll-tilt buttons work as soon as the service runs."
                        Toggle {
                            checked: backend.settings.g502 ? backend.settings.g502.assignments_on_start : false
                            onToggled: (value) => backend.setSetting("g502", "assignments_on_start", value)
                        }
                    }
                    SettingRow {
                        title: "Settings folder"
                        subtitle: backend.configDir + "  ·  macros.json, bindings.json, lighting.json, settings.json"
                    }
                }

                // ---- MCP & agents ----
                ColumnLayout {
                    visible: page.tab === "mcp"
                    Layout.fillWidth: true
                    spacing: 8
                    Text { text: "MCP & agents"; color: Theme.text; font.family: Theme.font; font.pixelSize: 24; font.weight: Font.DemiBold }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        color: Theme.muted; font.family: Theme.font; font.pixelSize: 13
                        text: "Any MCP client on this computer, such as Claude Code or Codex, can connect to LogiMagic and use the same functions as this window: lighting, per-key colours, DPI, report rate, button assignments, macros and the Macro Dev events. LogiMagic talks to clients over a private socket that only your user account can open. It never listens on the network."
                    }
                    SettingRow {
                        title: "Allow MCP connections"
                        subtitle: "Off, connected agents get an error for every request. Agents can't change this switch."
                        Toggle {
                            checked: backend.settings.mcp ? backend.settings.mcp.enabled : true
                            onToggled: (value) => backend.setSetting("mcp", "enabled", value)
                        }
                    }
                    SettingRow {
                        title: "Allow agents to send input"
                        subtitle: backend.testInput
                                  ? "On for " + Math.ceil(backend.testInputLeft / 60) + " more min. Agents can run macros, type and click in the focused window."
                                  : "Needed for run_macro, type_text and send_click. Switches itself off after 10 minutes."
                        Toggle { checked: backend.testInput; onToggled: (value) => backend.allowInput(value ? 600 : 0) }
                    }

                    Heading { text: "Connect an agent" }
                    SectionLabel { text: "Claude Code"; topPadding: 6 }
                    Code { text: backend.mcpCommand("claude") }
                    SectionLabel { text: "Codex"; topPadding: 6 }
                    Code { text: backend.mcpCommand("codex") }
                    SectionLabel { text: "Any MCP client (JSON config)"; topPadding: 6 }
                    Code { text: backend.mcpCommand("json") }
                    RowLayout {
                        Layout.topMargin: 8
                        spacing: 12
                        GButton { label: "Test connection"; primary: true; onClicked: backend.testMcp() }
                        Text {
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: backend.mcpTestResult
                            color: backend.mcpTestResult.indexOf("OK") === 0 ? Theme.good : Theme.muted
                            font.family: Theme.font; font.pixelSize: 13
                        }
                    }

                    Heading { text: "Connected now" }
                    Repeater {
                        model: backend.clients
                        delegate: SettingRow {
                            required property var modelData
                            title: modelData.kind === "mcp" ? (modelData.name || "MCP client") : (modelData.kind === "gui" ? "LogiMagic window" : "Command line")
                            subtitle: modelData.calls + " requests" + (modelData.last_call ? ", last: " + modelData.last_call : "")
                        }
                    }

                    Heading { text: "Tools agents can use (" + backend.mcpTools.length + ")" }
                    Repeater {
                        model: backend.mcpTools
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 16
                            Text {
                                Layout.preferredWidth: 170
                                Layout.alignment: Qt.AlignTop
                                text: modelData.name
                                color: Theme.accent; font.family: Theme.mono; font.pixelSize: 12
                            }
                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                text: modelData.description
                                color: Theme.textSoft; font.family: Theme.font; font.pixelSize: 12
                            }
                        }
                    }
                }

                // ---- About ----
                ColumnLayout {
                    visible: page.tab === "about"
                    Layout.fillWidth: true
                    spacing: 0
                    Text { text: "About"; color: Theme.text; font.family: Theme.font; font.pixelSize: 24; font.weight: Font.DemiBold; Layout.bottomMargin: 10 }
                    SettingRow { title: "LogiMagic"; subtitle: "Open-source Linux software for Logitech G devices. MIT license." }
                    SettingRow { title: "Not affiliated with Logitech"; subtitle: "Logitech, G HUB and LIGHTSYNC are trademarks of Logitech. LogiMagic uses its own code, artwork and names." }
                    SettingRow { title: "Supported devices"; subtitle: "G502 HERO, G512, G515 LS TKL" }
                }
            }
        }
    }
}
