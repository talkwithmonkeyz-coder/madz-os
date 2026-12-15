// Madz Live — animated aurora wallpaper for Plasma 6.
// Pure QtQuick Canvas (no risky imports): drifting cyan/magenta glow blobs,
// a soft vignette, and a few floating particles over deep navy.
import QtQuick
import org.kde.plasma.plasmoid

WallpaperItem {
    id: root

    Rectangle {
        id: base
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#101a33" }
            GradientStop { position: 0.55; color: "#0b1326" }
            GradientStop { position: 1.0; color: "#070b16" }
        }
    }

    // animation clock
    QtObject {
        id: clock
        property real t: 0
    }
    Timer {
        interval: 55          // ~18 fps — smooth but light for a wallpaper
        running: root.visible
        repeat: true
        onTriggered: { clock.t += 0.055; aurora.requestPaint(); }
    }

    Canvas {
        id: aurora
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative
        antialiasing: true

        property var blobs: [
            { hue: "0,240,255",  r: 0.55, ax: 0.22, ay: 0.16, sx: 0.07, sy: 0.05, ph: 0.0 },
            { hue: "255,43,214", r: 0.50, ax: 0.20, ay: 0.14, sx: 0.05, sy: 0.08, ph: 2.1 },
            { hue: "120,90,255", r: 0.60, ax: 0.18, ay: 0.18, sx: 0.06, sy: 0.04, ph: 4.0 },
            { hue: "0,200,180",  r: 0.42, ax: 0.24, ay: 0.12, sx: 0.09, sy: 0.06, ph: 1.0 }
        ]

        onPaint: {
            var ctx = getContext("2d");
            var W = width, H = height, t = clock.t;
            ctx.clearRect(0, 0, W, H);

            // drifting glow blobs (additive)
            ctx.globalCompositeOperation = "lighter";
            for (var i = 0; i < blobs.length; ++i) {
                var b = blobs[i];
                var cx = W * (0.5 + b.ax * Math.sin(t * b.sx + b.ph));
                var cy = H * (0.45 + b.ay * Math.cos(t * b.sy + b.ph * 1.3));
                var rad = Math.max(W, H) * b.r;
                var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, rad);
                var a = 0.22 + 0.06 * Math.sin(t * 0.3 + b.ph);
                g.addColorStop(0.0, "rgba(" + b.hue + "," + a.toFixed(3) + ")");
                g.addColorStop(0.5, "rgba(" + b.hue + "," + (a * 0.35).toFixed(3) + ")");
                g.addColorStop(1.0, "rgba(" + b.hue + ",0)");
                ctx.fillStyle = g;
                ctx.fillRect(0, 0, W, H);
            }

            // floating particles
            ctx.globalCompositeOperation = "lighter";
            var n = 46;
            for (var k = 0; k < n; ++k) {
                var seed = k * 12.9898;
                var px = (Math.abs(Math.sin(seed) * 43758.5453) % 1) * W;
                var baseY = (Math.abs(Math.cos(seed) * 12543.123) % 1) * H;
                var py = (baseY - (t * (6 + (k % 5) * 3))) % H;
                if (py < 0) py += H;
                var tw = 0.25 + 0.25 * Math.sin(t * 1.5 + k);
                var sz = 1.0 + (k % 3) * 0.6;
                ctx.fillStyle = "rgba(180,235,255," + tw.toFixed(3) + ")";
                ctx.beginPath();
                ctx.arc(px, py, sz, 0, 6.2832);
                ctx.fill();
            }

            // vignette
            ctx.globalCompositeOperation = "source-over";
            var vg = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.35,
                                              W / 2, H / 2, Math.max(W, H) * 0.75);
            vg.addColorStop(0.0, "rgba(0,0,0,0)");
            vg.addColorStop(1.0, "rgba(0,0,0,0.45)");
            ctx.fillStyle = vg;
            ctx.fillRect(0, 0, W, H);
        }
    }
}
