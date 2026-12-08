import QtQuick
import QtQuick.Layouts

// Device settings page: firmware, battery, report rate, FN inversion,
// on-board memory, and whether assignments start with LogiMagic.
Flickable {
    id: view
    contentHeight: column.implicitHeight
    clip: true
    readonly property var info: backend.deviceInfo
    readonly property string device: backend.lightDevice

    ColumnLayout {
        id: column
        width: Math.min(view.width, 760)
        spacing: 0

        Text {
            text: "Settings"
            color: Theme.text; font.family: Theme.font; font.pixelSize: 24; font.weight: Font.DemiBold
            Layout.bottomMargin: 12
        }
        SettingRow {
            title: "Firmware"
            subtitle: view.info.firmware ? "Version " + view.info.firmware : "Reading…"
        }
        SettingRow {
            visible: view.info.battery !== undefined
            title: "Battery"
            subtitle: view.info.battery ? view.info.battery.percent + "%, " + view.info.battery.level
                                          + (view.info.battery.charging ? ", charging" : "") : ""
        }
        SettingRow {
            visible: view.info.report_rates !== undefined && view.device !== "g502"
            title: "Report rate"
            subtitle: "How often the device reports to the computer, per second."
            Row {
                spacing: 6
                Repeater {
                    model: view.info.report_rates || []
                    delegate: Chip {
                        required property var modelData
                        label: modelData
                        on: view.info.report_rate === modelData
                        onClicked: backend.setReportRate(view.device, modelData)
                    }
                }
            }
        }
        SettingRow {
            visible: view.info.fn_inversion !== undefined
            title: "FN key inversion"
            subtitle: "Use F1–F12 as their FN functions without holding FN."
            Toggle {
                checked: view.info.fn_inversion ? view.info.fn_inversion.enabled : false
                onToggled: (value) => backend.setFnInversion(value)
            }
        }
        SettingRow {
            visible: view.info.onboard_mode !== undefined
            title: "On-board memory mode"
            subtitle: "On, the mouse uses the profile stored in it, and LogiMagic's assignments, DPI levels and lighting stop applying. Off is LogiMagic control (host mode)."
            Toggle {
                checked: view.info.onboard_mode === 1
                onToggled: (value) => backend.setOnboardMode(value)
            }
        }
        SettingRow {
            visible: view.device === "g502"
            title: "Run assignments when LogiMagic starts"
            subtitle: "Like G HUB, button assignments and the DPI buttons work as soon as the service is running."
            Toggle {
                checked: backend.settings.g502 ? backend.settings.g502.assignments_on_start : false
                onToggled: (value) => backend.setSetting("g502", "assignments_on_start", value)
            }
        }
        SettingRow {
            visible: view.device === "g515"
            title: "Keep lighting after sleep"
            subtitle: "LogiMagic listens for the keyboard's idle and wake events and sends the lighting again, as G HUB does. Always on."
        }
    }
}
