import QtQuick
import QtQuick.Shapes

// Original illustrations of the wired G502 HERO, in 240 × 420 and 420 × 220 drawing units.
Item {
    id: art
    property int view: 1
    property color primary: "#3a3c42"
    property color logo: "#3a3c42"
    property string selected: ""
    property color selectColor: Theme.accent
    property var buttons: []

    width: view === 1 ? 240 : 420
    height: view === 1 ? 420 : 220

    readonly property color shell: "#121318"
    readonly property color surface: "#1d1f25"
    readonly property color edge: "#2c2f37"
    readonly property color detail: "#555a64"
    readonly property bool primaryLit: primary.r + primary.g + primary.b > 0.35
    readonly property bool logoLit: logo.r + logo.g + logo.b > 0.35

    component Part: Shape {
        id: part
        property string outline
        property color fill: art.surface
        property color stroke: art.edge
        property real strokeWidth: 1.5
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            fillColor: part.fill
            strokeColor: part.stroke
            strokeWidth: part.strokeWidth
            joinStyle: ShapePath.RoundJoin
            capStyle: ShapePath.RoundCap
            PathSvg { path: part.outline }
        }
    }

    Item {
        anchors.fill: parent
        visible: art.view === 1

        Rectangle { x: 127; y: 2; width: 7; height: 39; radius: 3; color: art.surface; border.color: art.edge }
        Rectangle { x: 123; y: 22; width: 15; height: 27; radius: 4; color: art.surface; border.color: art.edge }

        Part {
            outline: "M 111 30 L 125 39 L 142 38 L 147 26 L 188 47 Q 209 57 215 83 Q 228 151 223 220 L 230 278 Q 228 328 183 370 Q 160 392 136 396 L 121 392 Q 100 403 76 385 L 35 352 Q 17 342 13 322 L 15 287 Q 19 266 36 250 L 52 218 L 42 171 L 55 89 Q 73 50 111 30 Z"
            fill: art.shell; stroke: Theme.line; strokeWidth: 2
        }
        // Raised thumb shelf and the lower-right grip.
        Part {
            outline: "M 53 212 L 82 224 L 74 284 Q 73 324 95 359 L 89 387 Q 70 387 35 349 Q 20 339 20 319 L 23 289 Q 28 266 47 251 Z"
        }
        Part {
            outline: "M 209 263 L 222 270 Q 222 332 174 372 Q 149 392 130 389 L 124 377 Q 161 352 169 314 Z"
        }
        // Palm shell with the offset seam that runs into the rear grip.
        Part {
            outline: "M 68 226 L 184 196 L 211 218 L 220 264 L 183 272 L 170 320 Q 159 355 126 379 Q 109 395 90 381 Q 77 359 72 328 L 62 278 Z"
        }
        // Left and right primary buttons with the open central wheel channel.
        Part {
            outline: "M 111 34 L 116 96 L 115 153 L 110 211 L 60 230 L 49 198 L 45 177 L 53 134 L 63 89 Q 76 62 111 34 Z"
        }
        Part {
            outline: "M 145 28 Q 184 39 204 63 Q 215 90 219 148 L 218 192 L 157 206 L 145 158 L 145 105 Q 143 62 145 28 Z"
        }
        // G8 and G7 on the outside edge of the left click.
        Part { outline: "M 60 100 L 62 142 L 44 145 L 47 128 Z"; fill: "#252830" }
        Part { outline: "M 62 148 L 61 180 L 44 200 L 43 151 Z"; fill: "#252830" }

        Part { outline: "M 116 78 Q 131 71 145 82 L 150 183 L 155 208 L 111 216 L 113 170 Z"; fill: art.shell }
        Rectangle { x: 118; y: 92; width: 27; height: 62; radius: 8; color: "#333740"; border.color: art.detail }
        Repeater {
            model: 6
            delegate: Rectangle {
                required property int index
                x: 123; y: 99 + index * 9; width: 17; height: 2; radius: 1
                color: art.detail
            }
        }
        // Mechanical wheel-mode switch and programmable profile button.
        Rectangle { x: 121; y: 160; width: 21; height: 19; radius: 5; color: art.surface; border.color: art.edge }
        Rectangle { x: 123; y: 185; width: 22; height: 21; radius: 5; color: art.surface; border.color: art.edge }
        Part { outline: "M 113 113 L 109 120 L 113 127 M 150 113 L 154 120 L 150 127"; fill: "transparent"; stroke: art.detail }

        // The left-side indicator is seen edge-on from above.
        Repeater {
            model: 3
            delegate: Rectangle {
                required property int index
                x: 65 + index * 2; y: 209 + index * 9
                width: 9; height: 3; radius: 1.5; rotation: -30
                color: art.primaryLit ? art.primary : art.detail
            }
        }

        Rectangle {
            x: 105; y: 276; width: 45; height: 45; radius: 22.5
            color: art.logo; opacity: art.logoLit ? 0.22 : 0
        }
        Part {
            outline: "M 127 285 A 14 14 0 1 1 126.9 285 Z M 120 303 L 127 294 L 134 303"
            fill: "transparent"; stroke: art.logoLit ? art.logo : art.detail; strokeWidth: 2.5
        }
    }

    Item {
        anchors.fill: parent
        visible: art.view === 2

        Rectangle { x: 4; y: 136; width: 47; height: 6; radius: 3; color: art.surface; border.color: art.edge }
        Rectangle { x: 25; y: 131; width: 25; height: 15; radius: 4; color: art.surface; border.color: art.edge }

        // Wheel protrudes just above the primary button near the nose.
        Part {
            outline: "M 103 109 Q 105 93 122 88 Q 143 85 153 101 L 151 110 Z"
            fill: "#333740"; stroke: art.detail
        }
        Part { outline: "M 117 99 L 116 94 M 126 97 L 126 90 M 135 97 L 137 91"; fill: "transparent"; stroke: art.detail }
        Part {
            outline: "M 44 136 L 71 119 L 134 102 L 178 89 Q 230 73 274 75 Q 334 78 372 104 Q 398 123 401 151 Q 403 169 381 177 L 321 179 L 298 190 L 169 188 L 139 181 L 66 180 Q 48 177 44 161 Z"
            fill: art.shell; stroke: Theme.line; strokeWidth: 2
        }
        Part {
            outline: "M 49 137 L 72 122 L 135 105 L 175 93 L 186 110 L 147 124 L 75 145 L 49 151 Z"
        }
        Part {
            outline: "M 183 92 Q 231 76 271 78 Q 334 81 369 107 Q 384 119 390 138 L 355 143 L 325 130 L 286 132 L 255 117 L 191 115 Z"
        }
        // Thumb grip sweeps down into its flared shelf.
        Part {
            outline: "M 69 151 L 144 135 L 193 130 L 255 134 L 286 145 L 326 140 L 357 153 L 364 169 L 321 174 L 293 186 L 174 183 L 136 176 L 77 176 Z"
        }
        Part { outline: "M 141 174 L 179 182 L 291 184 L 319 172"; fill: "transparent"; stroke: art.detail }

        // Forward and Back share the rail above the thumb. DPI Shift sits ahead of it.
        Part { outline: "M 149 120 L 195 112 L 204 116 L 201 130 L 153 135 Z"; fill: "#252830" }
        Part { outline: "M 210 113 L 255 114 L 263 122 L 256 134 L 209 130 Z"; fill: "#252830" }
        Part { outline: "M 93 147 L 128 129 L 138 130 L 134 151 L 102 161 L 94 156 Z"; fill: "#252830" }
        Repeater {
            model: 3
            delegate: Rectangle {
                required property int index
                x: 150 + index * 11; y: 105 - index * 2
                width: 7; height: 3; radius: 1.5; rotation: -20
                color: art.primaryLit ? art.primary : art.detail
            }
        }
    }

    Repeater {
        model: art.buttons
        delegate: Rectangle {
            required property var modelData
            visible: modelData.id === art.selected
            x: modelData.x - 3; y: modelData.y - 3
            width: modelData.w + 6; height: modelData.h + 6
            radius: 5
            color: Qt.rgba(art.selectColor.r, art.selectColor.g, art.selectColor.b, 0.12)
            border.color: art.selectColor
            border.width: 2
        }
    }
}
