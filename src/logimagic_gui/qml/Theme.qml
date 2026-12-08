pragma Singleton
import QtQuick

// Colours and sizes. Values follow G HUB's design tokens (see
// ghub-reverse-engineering.md); the artwork and icons are our own.
QtObject {
    readonly property color background: "#000000"
    readonly property color panel: "#212225"
    readonly property color panelRaised: "#2c2d31"
    readonly property color canvas: "#0b0b0c"
    readonly property color line: Qt.rgba(1, 1, 1, 0.10)
    readonly property color lineHigh: Qt.rgba(1, 1, 1, 0.30)
    readonly property color text: "#ffffff"
    readonly property color textSoft: Qt.rgba(1, 1, 1, 0.90)
    readonly property color muted: Qt.rgba(1, 1, 1, 0.60)
    readonly property color faint: Qt.rgba(1, 1, 1, 0.30)
    readonly property color accent: "#1196ff"
    readonly property color accentText: "#ffffff"
    readonly property color secondary: "#9e5dff"
    readonly property color good: "#3ecf8e"
    readonly property color warn: "#f5a524"
    readonly property color dpi: "#ffb020"
    readonly property color bad: "#f54155"
    readonly property int radius: 6
    readonly property string font: "Inter, Noto Sans, sans-serif"
    readonly property string mono: "JetBrains Mono, monospace"
}
