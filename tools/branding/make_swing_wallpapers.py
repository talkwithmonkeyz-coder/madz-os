#!/usr/bin/env python3
"""Generate the "Madz Swing" wallpaper collection (original high-energy city art).

Procedural, no third-party art, characters or marks (CC-BY-SA-4.0). Scenes:

  dusk      - twilight skyline seen from a rooftop: crimson horizon, electric-blue
              windows, a web strung across the upper sky
  web       - abstract web geometry glowing crimson + blue over midnight navy
  halftone  - comic-print energy: crimson / blue halftone split with speed lines

  python3 tools/branding/make_swing_wallpapers.py OUTDIR [WIDTH HEIGHT [scene,scene]]
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_knight_wallpapers import draw_tower, fbm, glow, grid, to_img, towers, vignette, windows  # noqa: E402

RED = np.array([232, 38, 58], np.float32) / 255
BLUE = np.array([47, 107, 255], np.float32) / 255
NAVY = np.array([7, 11, 28], np.float32) / 255


def web_lines(d, cx, cy, reach, spokes, rings, a0, a1, col, width, rng, sag=0.14):
    """Draw a web: radial spokes between angles a0..a1 and sagging rings."""
    angs = [a0 + (a1 - a0) * i / (spokes - 1) for i in range(spokes)]
    ends = []
    for a in angs:
        r = reach * rng.uniform(0.88, 1.05)
        e = (cx + math.cos(a) * r, cy + math.sin(a) * r)
        ends.append((a, r))
        d.line([(cx, cy), e], fill=col, width=width)
    for k in range(1, rings + 1):
        rr = k / (rings + 0.6)
        pts = [(cx + math.cos(a) * r * rr, cy + math.sin(a) * r * rr) for a, r in ends]
        for p0, p1 in zip(pts, pts[1:]):
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            ctrl = (mx + (cx - mx) * sag, my + (cy - my) * sag)
            seg = [(
                (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * ctrl[0] + t * t * p1[0],
                (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * ctrl[1] + t * t * p1[1]) for t in np.linspace(0, 1, 12)]
            d.line(seg, fill=col, width=width)


def glow_layer(img, layer, radius, passes=1):
    g = layer.filter(ImageFilter.GaussianBlur(radius))
    for _ in range(passes):
        img = Image.alpha_composite(img, g)
    return Image.alpha_composite(img, layer)


# ------------------------------------------------------------------ dusk
def dusk(w, h, seed=41):
    rng = np.random.default_rng(seed)
    s = w / 3840
    x, y = grid(w, h)
    top = np.array([5, 8, 26], np.float32) / 255
    mid = np.array([30, 22, 78], np.float32) / 255
    hor = np.array([200, 40, 70], np.float32) / 255
    t1 = np.clip(y / 0.5, 0, 1)[..., None]
    t2 = np.clip((y - 0.45) / 0.25, 0, 1)[..., None] ** 1.4
    sky = top + (mid - top) * t1
    sky = sky + (hor - sky) * t2 * 0.85
    sky += (RED * 0.35) * glow(x, y, 0.42, 0.7, 0.7, 0.12)[..., None]
    sky += (BLUE * 0.18) * glow(x, y, 0.85, 0.25, 0.5, 0.35)[..., None]
    # thin high clouds catching the last light
    cl = fbm(w, h, seed + 2, 6, 3)
    band = np.clip((cl - 0.5) * 3, 0, 1) * np.exp(-((y - 0.5) / 0.12) ** 2)
    sky += band[..., None] * np.array([0.55, 0.22, 0.35], np.float32) * 0.5
    # stars in the upper sky
    st = (rng.random((h, w)) > 0.9993).astype(np.float32) * np.clip(1 - y / 0.45, 0, 1)
    sky += st[..., None] * 0.7
    img = to_img(sky, seed, 0.0)

    layers = [
        dict(base=0.80, mh=0.08, xh=0.30, mw=50, xw=150, col=(46, 24, 58), win=0.02, wc=[(255, 120, 140)]),
        dict(base=0.90, mh=0.10, xh=0.40, mw=80, xw=230, col=(18, 16, 44), win=0.05,
             wc=[(120, 170, 255), (255, 90, 110), (230, 235, 255)]),
        dict(base=1.04, mh=0.16, xh=0.50, mw=170, xw=420, col=(5, 7, 20), win=0.04,
             wc=[(130, 175, 255), (255, 80, 100), (235, 240, 255)]),
    ]
    for i, L in enumerate(layers):
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        ts = towers(rng, w, h, int(h * L["base"]), int(h * L["mh"]), int(h * L["xh"]),
                    int(L["mw"] * s), int(L["xw"] * s), density=1.05)
        for t in ts:
            draw_tower(d, t, L["col"] + (255,), rng, w)
        img = Image.alpha_composite(img.convert("RGBA"), layer)
        wl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        wd = ImageDraw.Draw(wl)
        for t in ts:
            windows(wd, t, rng, L["win"], [c + (255,) for c in L["wc"]], s * (0.7 + 0.35 * i))
        img = glow_layer(img, wl, 6 * s + 2).convert("RGB")
        if i < 2:
            a = np.asarray(img, np.float32) / 255
            fog = glow(x, y, 0.5, L["base"] - 0.02, 1.2, 0.05)[..., None] * 0.25
            a = a * (1 - fog) + fog * np.array([120, 40, 80], np.float32) / 255
            img = to_img(a, seed + i, 0.0)

    # a web strung across the upper-left sky
    img = img.convert("RGBA")
    web = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    wd = ImageDraw.Draw(web)
    web_lines(wd, -0.02 * w, -0.03 * h, h * 0.62, 9, 7, math.radians(5), math.radians(85),
              (235, 240, 255, 120), max(1, int(2 * s)), rng)
    img = glow_layer(img, web, 5 * s + 1)
    a = np.asarray(img.convert("RGB"), np.float32) / 255
    a *= vignette(x, y, 0.45)[..., None]
    return to_img(a, seed + 9, 0.012)


# ------------------------------------------------------------------ web
def web(w, h, seed=51):
    rng = np.random.default_rng(seed)
    s = w / 3840
    x, y = grid(w, h)
    bg = NAVY + (np.array([22, 30, 80], np.float32) / 255 - NAVY) * glow(x, y, 0.62, 0.42, 0.9, 0.8, 1.2)[..., None]
    bg += (RED * 0.20) * glow(x, y, 0.66, 0.4, 0.35, 0.3)[..., None]
    bg += (BLUE * 0.18) * glow(x, y, 0.15, 0.85, 0.5, 0.4)[..., None]
    img = to_img(bg, seed, 0.0).convert("RGBA")
    cx, cy = w * 0.66, h * 0.42
    # back web: blue, wide and soft
    back = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    web_lines(ImageDraw.Draw(back), cx, cy, h * 1.05, 18, 11, 0, 2 * math.pi * 17 / 18,
              (60, 120, 255, 150), max(1, int(2 * s)), rng, sag=0.1)
    img = glow_layer(img, back, 10 * s + 2)
    # front web: crimson, closer, tighter
    front = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    web_lines(ImageDraw.Draw(front), cx, cy, h * 0.5, 14, 8, 0, 2 * math.pi * 13 / 14,
              (255, 60, 80, 230), max(2, int(3 * s)), rng, sag=0.12)
    img = glow_layer(img, front, 14 * s + 2, passes=2)
    # bokeh droplets on the threads
    bk = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bk)
    for _ in range(60):
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(0.1, 1.0) * h * 0.95
        px, py = cx + math.cos(a) * r, cy + math.sin(a) * r
        rad = rng.uniform(2, 6) * s + 1
        bd.ellipse([px - rad, py - rad, px + rad, py + rad], fill=(255, 235, 240, int(rng.uniform(80, 200))))
    img = glow_layer(img, bk, 4 * s + 1)
    a = np.asarray(img.convert("RGB"), np.float32) / 255
    a *= vignette(x, y, 0.55)[..., None]
    return to_img(a, seed + 3, 0.012)


# ------------------------------------------------------------------ halftone
def halftone(w, h, seed=61):
    rng = np.random.default_rng(seed)
    s = w / 3840
    x, y = grid(w, h)
    # diagonal split: crimson upper-left, deep blue lower-right
    d = (x * w / h) * 0.6 + y - 1.05
    split = np.clip(d * 40 + 0.5, 0, 1)[..., None]
    red_side = np.array([150, 14, 30], np.float32) / 255 + (RED - np.array([150, 14, 30], np.float32) / 255) * glow(x, y, 0.2, 0.25, 0.6, 0.6)[..., None]
    blue_side = np.array([10, 20, 70], np.float32) / 255 + (BLUE * 0.7 - np.array([10, 20, 70], np.float32) / 255) * glow(x, y, 0.85, 0.8, 0.6, 0.6)[..., None]
    base = red_side * (1 - split) + blue_side * split
    # halftone dots: size grows towards the split line
    cell = int(26 * s) + 4
    gx = (np.arange(w)[None, :] % cell) - cell / 2
    gy = (np.arange(h)[:, None] % cell) - cell / 2
    rr = np.sqrt(gx ** 2 + gy ** 2)
    strength = np.exp(-np.abs(d) * 3.2)
    dots = (rr < (cell * 0.46) * strength).astype(np.float32)[..., None]
    dot_col = np.where(split > 0.5, np.array([90, 140, 255], np.float32) / 255, np.array([255, 120, 130], np.float32) / 255)
    rgb = base * (1 - dots * 0.55) + dot_col * dots * 0.55
    img = to_img(rgb, seed, 0.0).convert("RGBA")
    # speed lines bursting from a point on the split
    sp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sp)
    ox, oy = w * 0.58, h * 0.47
    for _ in range(140):
        a = rng.uniform(0, 2 * math.pi)
        r0 = rng.uniform(0.18, 0.4) * h
        r1 = r0 + rng.uniform(0.25, 0.9) * h
        wd = max(1, int(rng.uniform(1, 4) * s))
        sd.line([(ox + math.cos(a) * r0, oy + math.sin(a) * r0), (ox + math.cos(a) * r1, oy + math.sin(a) * r1)],
                fill=(255, 255, 255, int(rng.uniform(30, 110))), width=wd)
    img = Image.alpha_composite(img, sp)
    # a bold web corner in the lower-left
    wb = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    web_lines(ImageDraw.Draw(wb), 0, h, h * 0.55, 8, 6, math.radians(-90), 0, (255, 255, 255, 120),
              max(2, int(3 * s)), rng)
    img = glow_layer(img, wb, 3 * s + 1)
    a = np.asarray(img.convert("RGB"), np.float32) / 255
    a *= vignette(x, y, 0.4)[..., None]
    return to_img(a, seed + 5, 0.01)


SCENES = {"dusk": dusk, "web": web, "halftone": halftone}


def main(argv):
    out = argv[0] if argv else "."
    w, h = (int(argv[1]), int(argv[2])) if len(argv) >= 3 else (3840, 2160)
    names = argv[3].split(",") if len(argv) >= 4 else list(SCENES)
    os.makedirs(out, exist_ok=True)
    for n in names:
        im = SCENES[n](w, h)
        p = os.path.join(out, f"{n}-{w}x{h}.jpg")
        im.save(p, quality=88, optimize=True, progressive=True)
        print("wrote", p, os.path.getsize(p) // 1024, "KB")


if __name__ == "__main__":
    main(sys.argv[1:])
