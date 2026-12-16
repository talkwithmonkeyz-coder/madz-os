// Madz Live 2.0 — "living silk" wallpaper for Plasma 6.
// The Madz Silk image, with slow light drifting across the ribbons like a
// sheen on fabric, and a breath of colour. Pure QtQuick (no shaders, no extra
// modules), ~12 fps, pauses when hidden, so it stays light on laptops.
import QtQuick
import org.kde.plasma.plasmoid

WallpaperItem {
    id: root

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

    QtObject { id: clock; property real t: 0 }
    Timer {
        interval: 80          // ~12 fps is plenty for slow light
        running: root.visible
        repeat: true
        onTriggered: { clock.t += 0.08; sheen.requestPaint(); }
    }

    Canvas {
        id: sheen
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative
        antialiasing: true

        // soft light sources that glide along the ribbon direction
        property var lights: [
            { hue: "61,155,255",  r: 0.42, sp: 0.020, ph: 0.0, y0: 0.58, a: 0.16 },
            { hue: "139,92,246",  r: 0.36, sp: 0.014, ph: 2.2, y0: 0.44, a: 0.14 },
            { hue: "217,70,239",  r: 0.30, sp: 0.011, ph: 4.1, y0: 0.36, a: 0.10 },
            { hue: "34,211,238",  r: 0.26, sp: 0.025, ph: 1.3, y0: 0.66, a: 0.12 }
        ]

        onPaint: {
            var ctx = getContext("2d");
            var W = width, H = height, t = clock.t;
            ctx.clearRect(0, 0, W, H);
            ctx.globalCompositeOperation = "lighter";
            for (var i = 0; i < lights.length; ++i) {
                var L = lights[i];
                // travel left->right along the silk's diagonal, wrap softly
                var u = ((t * L.sp + L.ph / 6.2832) % 1.4) - 0.2;
                var cx = W * u;
                var cy = H * (L.y0 - 0.32 * (u - 0.5) + 0.03 * Math.sin(t * 0.2 + L.ph));
                var rad = Math.max(W, H) * L.r;
                var a = L.a * (0.75 + 0.25 * Math.sin(t * 0.25 + L.ph));
                var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, rad);
                g.addColorStop(0.0, "rgba(" + L.hue + "," + a.toFixed(3) + ")");
                g.addColorStop(0.6, "rgba(" + L.hue + "," + (a * 0.25).toFixed(3) + ")");
                g.addColorStop(1.0, "rgba(" + L.hue + ",0)");
                ctx.fillStyle = g;
                ctx.fillRect(0, 0, W, H);
            }
        }
    }
}
