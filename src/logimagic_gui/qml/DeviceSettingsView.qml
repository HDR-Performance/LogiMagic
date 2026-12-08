import QtQuick
import QtQuick.Layouts
import QtQuick.Controls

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
                                          + (view.info.battery.charging ? ", charging" : "")
                                          + (view.info.battery.estimated_hours !== undefined
                                             ? " · about " + view.info.battery.estimated_hours + " h remaining"
                                             : view.device === "g515" && !view.info.battery.charging
                                               ? " · estimating from battery readings" : "") : ""
        }
        SettingRow {
            visible: view.info.startup_effect_enabled !== undefined
            title: "Startup effect"
            subtitle: backend.startupEffectStatus || "Play the stored lighting effect when the keyboard powers on."
            Toggle {
                checked: view.info.startup_effect_enabled === true
                enabled: !backend.startupEffectSaving
                onToggled: value => backend.setStartupEffect(view.device, value)
            }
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
            visible: view.device === "g502" && view.info.dpi_lighting_always_on !== undefined
            title: "DPI indicator always on"
            subtitle: "Keep the mouse’s DPI indicator lit between sensitivity changes."
            Toggle {
                checked: view.info.dpi_lighting_always_on === true
                onToggled: (value) => backend.setDpiLighting(value)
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
            title: "Inactivity lighting"
            subtitle: view.info.inactivity
                      ? "Seconds since the last key press. G515 dims first, then turns its lights off."
                      : "Current timers unavailable."
            Row {
                visible: !!view.info.inactivity
                spacing: 8
                Column {
                    SectionLabel { text: "Dim after" }
                    SpinBox {
                        id: dimTime
                        from: 1; to: 65534; editable: true
                        value: view.info.inactivity ? view.info.inactivity.dim_after : from
                    }
                }
                Column {
                    SectionLabel { text: "Off after" }
                    SpinBox {
                        id: offTime
                        from: 2; to: 65535; editable: true
                        value: view.info.inactivity ? view.info.inactivity.off_after : from
                    }
                }
                GButton {
                    anchors.bottom: parent.bottom
                    label: "Apply"
                    enabled: dimTime.value < offTime.value
                    onClicked: backend.setInactivity(dimTime.value, offTime.value)
                }
            }
        }
    }
}
