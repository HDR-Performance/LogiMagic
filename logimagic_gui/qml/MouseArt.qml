import QtQuick
import QtQuick.Shapes

// A G502-class gaming mouse, drawn as layered vector shapes (our own artwork,
// proportions about 75 × 132 mm). view 1: top, front up, in a 240 × 420 box.
// view 2: left side, front left, in a 420 × 220 box.
Item {
    id: art
    property int view: 1
    property color primary: "#3a3c42"     // DPI lights
    property color logo: "#3a3c42"
    property string selected: ""
    property color selectColor: "#1196ff"
    property var buttons: []              // hot spots, for the selection outline
    width: view === 1 ? 240 : 420
    height: view === 1 ? 420 : 220

    readonly property bool primaryLit: primary.r + primary.g + primary.b > 0.35
    readonly property bool logoLit: logo.r + logo.g + logo.b > 0.35

    // One filled, optionally stroked path in drawing units.
    component Part: Shape {
        id: part
        property string d
        property var fill: "#202126"
        property color stroke: "transparent"
        property real strokeWidth: 1
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            fillColor: typeof part.fill === "string" || part.fill instanceof Object && part.fill.r !== undefined ? part.fill : "transparent"
            strokeColor: part.stroke
            strokeWidth: part.strokeWidth
            joinStyle: ShapePath.RoundJoin
            capStyle: ShapePath.RoundCap
            PathSvg { path: part.d }
        }
    }
    component Shade: Shape {          // a path filled with a vertical or diagonal gradient
        id: shade
        property string d
        property color from: "#2e3036"
        property color to: "#16171a"
        property real x1: 0
        property real y1: 0
        property real x2: 0
        property real y2: 420
        property color stroke: "transparent"
        property real strokeWidth: 1
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: shade.stroke
            strokeWidth: shade.strokeWidth
            joinStyle: ShapePath.RoundJoin
            fillGradient: LinearGradient {
                x1: shade.x1; y1: shade.y1; x2: shade.x2; y2: shade.y2
                GradientStop { position: 0; color: shade.from }
                GradientStop { position: 1; color: shade.to }
            }
            PathSvg { path: shade.d }
        }
    }

    // ===================== top view =====================
    Item {
        anchors.fill: parent
        visible: art.view === 1

        // soft shadow under the body
        Part {
            d: "M 120 44 C 160 26 206 40 204 120 L 210 300 C 206 384 168 418 126 418 C 80 418 50 390 34 350 C 6 320 0 250 20 208 C 40 180 58 172 62 120 C 66 60 86 36 120 44 Z"
            fill: "#050506"
            opacity: 0.8
            x: 4; y: 6
        }
        // body outline: front prongs, straight right side, thumb shelf on the left
        Shade {
            d: "M 120 34 C 110 22 96 16 84 18 C 72 20 66 34 64 52 L 60 168 C 48 176 32 186 24 204 C 14 228 14 266 26 292 C 36 314 52 332 66 350 C 82 384 102 404 128 406 C 160 406 184 382 192 340 C 200 292 198 232 194 172 C 190 122 186 72 180 42 C 176 24 162 14 150 16 C 138 18 128 24 120 34 Z"
            from: "#34363d"; to: "#141518"; x1: 60; y1: 0; x2: 200; y2: 420
            stroke: "#53565f"; strokeWidth: 1.4
        }
        // thumb rest: rubber grip panel with a fine texture
        Shade {
            d: "M 60 176 C 46 184 32 194 26 210 C 18 232 18 266 28 290 C 38 310 52 326 64 338 C 70 300 68 230 60 176 Z"
            from: "#1a1b1f"; to: "#0e0f11"; x1: 20; y1: 180; x2: 70; y2: 340
        }
        Repeater {
            model: 9
            delegate: Part {
                required property int index
                d: "M " + (30 + index * 3) + " " + (214 + index * 12) + " L " + (52 + index * 1.4) + " " + (204 + index * 12)
                fill: "transparent"; stroke: "#24262b"; strokeWidth: 1.2
            }
        }
        // right-side grip strip
        Shade {
            d: "M 192 176 C 196 230 198 290 192 336 C 189 320 186 250 186 180 Z"
            from: "#1a1b1f"; to: "#0e0f11"; x1: 186; y1: 180; x2: 196; y2: 330
        }
        // palm piece with faceted cuts
        Shade {
            d: "M 66 196 C 100 206 150 206 188 194 C 192 250 190 300 182 336 C 168 384 146 398 128 398 C 104 398 84 380 72 344 C 70 300 70 240 66 196 Z"
            from: "#2c2e34"; to: "#18191c"; x1: 120; y1: 196; x2: 120; y2: 398
        }
        Part { d: "M 74 214 L 124 258 L 182 210"; fill: "transparent"; stroke: "#0b0b0d"; strokeWidth: 2 }
        Part { d: "M 76 216 L 124 260 L 180 212"; fill: "transparent"; stroke: "#3b3e46"; strokeWidth: 0.8 }
        Part { d: "M 88 356 L 124 330 L 166 356"; fill: "transparent"; stroke: "#0b0b0d"; strokeWidth: 1.6 }
        // left main button (G1)
        Shade {
            d: "M 117 40 C 108 28 96 22 86 24 C 76 26 71 38 70 54 L 67 170 C 84 182 104 184 117 182 Z"
            from: "#3a3c44"; to: "#1d1e22"; x1: 90; y1: 20; x2: 90; y2: 184
            stroke: "#0b0b0d"; strokeWidth: 1.6
        }
        // right main button (G2)
        Shade {
            d: "M 123 40 C 132 28 146 22 156 22 C 168 24 176 36 178 52 L 184 170 C 166 182 140 184 123 182 Z"
            from: "#3a3c44"; to: "#1d1e22"; x1: 150; y1: 20; x2: 150; y2: 184
            stroke: "#0b0b0d"; strokeWidth: 1.6
        }
        // highlight along the front of the buttons
        Part { d: "M 82 28 C 92 24 104 28 112 38"; fill: "transparent"; stroke: Qt.rgba(1, 1, 1, 0.18); strokeWidth: 1.5 }
        Part { d: "M 128 38 C 136 28 148 24 160 26"; fill: "transparent"; stroke: Qt.rgba(1, 1, 1, 0.18); strokeWidth: 1.5 }
        // wheel channel
        Part { d: "M 108 46 C 108 42 132 42 132 46 L 132 132 C 132 136 108 136 108 132 Z"; fill: "#0a0a0c" }
        // G7 / G8 strip on the left edge of the left button
        Shade {
            d: "M 58 62 C 58 58 70 58 70 62 L 70 98 C 70 101 58 101 58 98 Z"
            from: "#33353c"; to: "#1b1c20"; x1: 58; y1: 60; x2: 70; y2: 100
            stroke: "#0b0b0d"; strokeWidth: 1.2
        }
        Shade {
            d: "M 58 106 C 58 103 70 103 70 106 L 70 142 C 70 146 58 146 58 142 Z"
            from: "#33353c"; to: "#1b1c20"; x1: 58; y1: 104; x2: 70; y2: 146
            stroke: "#0b0b0d"; strokeWidth: 1.2
        }
        // DPI lights (primary zone) in the left button
        Repeater {
            model: 3
            delegate: Item {
                required property int index
                anchors.fill: parent
                Rectangle {
                    x: 77; y: 118 + index * 13; width: 5; height: 9; radius: 2
                    color: art.primaryLit ? art.primary : "#2a2c31"
                }
                Rectangle {   // glow
                    visible: art.primaryLit
                    x: 73; y: 114 + index * 13; width: 13; height: 17; radius: 6
                    color: art.primary; opacity: 0.25
                }
            }
        }
        // scroll wheel: metal with ridges
        Shade {
            d: "M 111 52 C 111 46 129 46 129 52 L 129 102 C 129 108 111 108 111 102 Z"
            from: "#8d9098"; to: "#3d4046"; x1: 111; y1: 0; x2: 129; y2: 0
            stroke: "#16171a"; strokeWidth: 1
        }
        Repeater {
            model: 11
            delegate: Part {
                required property int index
                d: "M 113 " + (54 + index * 4.6) + " L 127 " + (54 + index * 4.6)
                fill: "transparent"; stroke: Qt.rgba(0, 0, 0, 0.45); strokeWidth: 1.2
            }
        }
        Part { d: "M 114 50 L 114 104"; fill: "transparent"; stroke: Qt.rgba(1, 1, 1, 0.35); strokeWidth: 1 }
        // tilt marks (G10 / G11)
        Part { d: "M 104 72 L 101 77 L 104 82"; fill: "transparent"; stroke: "#6b6e76"; strokeWidth: 1.4 }
        Part { d: "M 136 72 L 139 77 L 136 82"; fill: "transparent"; stroke: "#6b6e76"; strokeWidth: 1.4 }
        // G9 behind the wheel
        Shade {
            d: "M 112 112 C 112 109 128 109 128 112 L 128 124 C 128 127 112 127 112 124 Z"
            from: "#33353c"; to: "#1b1c20"; x1: 0; y1: 110; x2: 0; y2: 127
            stroke: "#0b0b0d"; strokeWidth: 1.2
        }
        // logo: a ring with a chevron (our own mark)
        Rectangle {
            visible: art.logoLit
            x: 124 - 34; y: 296 - 34; width: 68; height: 68; radius: 34
            color: art.logo; opacity: 0.14
        }
        Part {
            d: "M 124 278 A 18 18 0 1 1 123.9 278 Z M 114 302 L 124 290 L 134 302"
            fill: "transparent"; stroke: art.logoLit ? art.logo : "#3a3c43"; strokeWidth: 3.4
        }
    }

    // ===================== side view =====================
    Item {
        anchors.fill: parent
        visible: art.view === 2

        Part {
            d: "M 30 184 L 392 184 C 400 184 404 190 398 194 L 36 196 C 26 196 22 188 30 184 Z"
            fill: "#050506"
        }
        // body silhouette: low nose, rising to the palm hump, rounded tail
        Shade {
            d: "M 24 150 C 20 122 40 98 80 86 C 140 68 220 50 292 56 C 352 62 394 98 400 140 C 404 162 392 176 372 178 L 52 180 C 34 180 26 168 24 150 Z"
            from: "#363840"; to: "#131416"; x1: 0; y1: 50; x2: 0; y2: 180
            stroke: "#53565f"; strokeWidth: 1.4
        }
        // main button line and top highlight
        Part { d: "M 40 112 C 90 92 150 80 214 72"; fill: "transparent"; stroke: "#0b0b0d"; strokeWidth: 1.8 }
        Part { d: "M 90 84 C 160 64 240 54 300 60"; fill: "transparent"; stroke: Qt.rgba(1, 1, 1, 0.16); strokeWidth: 1.6 }
        // scroll wheel peeking over the front
        Shade {
            d: "M 60 92 C 62 74 92 70 98 84 L 92 92 Z"
            from: "#8d9098"; to: "#3d4046"; x1: 60; y1: 70; x2: 100; y2: 92
        }
        // thumb rest shelf
        Shade {
            d: "M 84 150 C 150 142 260 142 340 152 C 352 156 350 172 336 176 L 92 178 C 78 176 76 156 84 150 Z"
            from: "#1d1e22"; to: "#0d0e10"; x1: 0; y1: 144; x2: 0; y2: 178
            stroke: "#0b0b0d"; strokeWidth: 1.2
        }
        Repeater {
            model: 14
            delegate: Part {
                required property int index
                d: "M " + (110 + index * 16) + " 156 L " + (102 + index * 16) + " 172"
                fill: "transparent"; stroke: "#25272c"; strokeWidth: 1.2
            }
        }
        // thumb buttons G5 (forward) and G4 (back)
        Shade {
            d: "M 140 104 C 140 98 196 96 202 100 C 206 104 206 118 200 120 C 186 124 146 124 140 120 C 136 116 136 108 140 104 Z"
            from: "#3a3c44"; to: "#1b1c20"; x1: 0; y1: 96; x2: 0; y2: 124
            stroke: "#0b0b0d"; strokeWidth: 1.2
        }
        Shade {
            d: "M 210 100 C 216 96 266 98 272 104 C 276 108 276 116 272 120 C 266 124 222 124 210 120 C 204 118 204 104 210 100 Z"
            from: "#3a3c44"; to: "#1b1c20"; x1: 0; y1: 96; x2: 0; y2: 124
            stroke: "#0b0b0d"; strokeWidth: 1.2
        }
        // G6 sniper button, in front of the thumb
        Shade {
            d: "M 96 120 C 100 114 116 114 120 120 C 124 128 122 140 116 144 C 110 148 102 148 96 144 C 90 138 90 126 96 120 Z"
            from: "#45474f"; to: "#1b1c20"; x1: 0; y1: 114; x2: 0; y2: 148
            stroke: "#0b0b0d"; strokeWidth: 1.2
        }
        // DPI lights seen from the side
        Repeater {
            model: 3
            delegate: Rectangle {
                required property int index
                x: 128 + index * 14; y: 88 - index * 2.4; width: 9; height: 4; radius: 2
                color: art.primaryLit ? art.primary : "#2a2c31"
            }
        }
    }

    // selection outline
    Repeater {
        model: art.buttons
        delegate: Rectangle {
            required property var modelData
            visible: modelData.id === art.selected
            x: modelData.x - 4; y: modelData.y - 4
            width: modelData.w + 8; height: modelData.h + 8
            radius: 6
            color: Qt.rgba(17 / 255, 150 / 255, 1, 0.12)
            border.color: art.selectColor; border.width: 2
        }
    }
}
