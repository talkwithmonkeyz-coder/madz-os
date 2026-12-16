// Madz Live 2.0 — "living silk" wallpaper for Plasma 6.
// The Madz Silk image, with slow light drifting across the ribbons like a
// sheen on fabric, and a breath of colour. Pure QtQuick (no shaders, no extra
// modules), ~12 fps, pauses when hidden.
//
// Performance: the soft lights are pre-rendered glow textures moved by the GPU
// scene graph. (The first version painted four full-screen radial gradients on
// the CPU every frame through Canvas, which kept a core of a low-end PC busy.)
// On a PC without a working GPU driver Madz Smart Performance sets Animate=false
// and the silk stays still, so the desktop never stutters.
import QtQuick
import org.kde.plasma.plasmoid

WallpaperItem {
    id: root

    readonly property bool animate: !root.configuration || root.configuration.Animate !== false

    Rectangle { anchors.fill: parent; color: "#05060f" }

    Image {
        id: silk
        anchors.fill: parent
        source: "file:///usr/share/wallpapers/MadzOS/contents/images/3840x2160-night.jpg"
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        cache: true
        smooth: true
        sourceSize.width: Math.max(1, root.width)
        sourceSize.height: Math.max(1, root.height)
        // very slow "breathing" zoom: depth without distraction
        transform: Scale {
            origin.x: silk.width * 0.6; origin.y: silk.height * 0.55
            xScale: 1.0 + 0.018 * (0.5 + 0.5 * Math.sin(clock.t * 0.06))
            yScale: xScale
        }
    }

    // t starts mid-way so a still (Animate=false) frame already shows the lights on the silk
    QtObject { id: clock; property real t: 40 }
    Timer {
        interval: 80          // ~12 fps is plenty for slow light
        running: root.visible && root.animate
        repeat: true
        onTriggered: clock.t += 0.08
    }

    // soft light sources that glide along the ribbon direction
    Repeater {
        model: [
            { img: "blue",    r: 0.42, sp: 0.020, ph: 0.0, y0: 0.58, a: 0.16 },
            { img: "violet",  r: 0.36, sp: 0.014, ph: 2.2, y0: 0.44, a: 0.14 },
            { img: "magenta", r: 0.30, sp: 0.011, ph: 4.1, y0: 0.36, a: 0.10 },
            { img: "cyan",    r: 0.26, sp: 0.025, ph: 1.3, y0: 0.66, a: 0.12 }
        ]
        delegate: Image {
            required property var modelData
            readonly property real u: ((clock.t * modelData.sp + modelData.ph / 6.2832) % 1.4) - 0.2
            readonly property real rad: Math.max(root.width, root.height) * modelData.r
            source: Qt.resolvedUrl("../images/glow-" + modelData.img + ".png")
            width: rad * 2
            height: rad * 2
            x: root.width * u - rad
            y: root.height * (modelData.y0 - 0.32 * (u - 0.5) + 0.03 * Math.sin(clock.t * 0.2 + modelData.ph)) - rad
            opacity: modelData.a * (0.75 + 0.25 * Math.sin(clock.t * 0.25 + modelData.ph))
            smooth: true
            asynchronous: true
            cache: true
        }
    }
}
