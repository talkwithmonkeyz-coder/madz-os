#!/usr/bin/env python3
"""Generate the "Madz Knight" wallpaper collection (original noir-city art).

Procedural, no third-party art or marks (CC-BY-SA-4.0 like the rest of Madz
branding). Three scenes:

  skyline  - rain-soaked night city: layered tower silhouettes, lit windows,
             amber sodium haze, low clouds, two searchlight beams, rain
  plate    - armour plating: angular gunmetal panels, brushed metal, amber
             light leaking through the seams
  radar    - sonar sweep over a dark city grid with range rings and blips

  python3 tools/branding/make_knight_wallpapers.py OUTDIR [WIDTH HEIGHT [scene,scene]]
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

AMBER = np.array([255, 184, 28], np.float32) / 255
EMBER = np.array([255, 122, 26], np.float32) / 255
STEEL = np.array([138, 148, 163], np.float32) / 255


def grid(w, h):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    return x / w, y / h


def glow(x, y, cx, cy, rx, ry, power=2.0):
    d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
    return np.exp(-d * power)


def fbm(w, h, seed, octaves=5, base=6):
    """Cheap fractal value noise (bilinear-upsampled random grids)."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        n = base * (2 ** o)
        g = rng.random((max(2, int(n * h / w)) + 1, n + 1)).astype(np.float32)
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        out += np.asarray(im, np.float32) / 255 * amp
        tot += amp
        amp *= 0.5
    return out / tot


def to_img(rgb, grain_seed=7, grain=0.012):
    rng = np.random.default_rng(grain_seed)
    rgb = rgb + (rng.random(rgb.shape[:2], dtype=np.float32)[..., None] - 0.5) * grain
    return Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB")


def vignette(x, y, k=0.55):
    return 1 - k * np.clip(((x - 0.5) ** 2 * 1.3 + (y - 0.5) ** 2 * 1.6) * 1.6, 0, 1)


# ------------------------------------------------------------------ skyline
def towers(rng, w, h, base_y, min_h, max_h, min_w, max_w, density=1.0):
    """List of (x0, x1, top, kind) tower boxes across the width."""
    out, x = [], -rng.integers(0, max_w)
    while x < w:
        tw = int(rng.integers(min_w, max_w))
        th = int(rng.triangular(min_h, min_h + (max_h - min_h) * 0.35, max_h))
        out.append((x, x + tw, base_y - th, int(rng.integers(0, 6))))
        x += int(tw * rng.uniform(0.75, 1.1) / density)
    return out


def draw_tower(d, t, col, rng, w):
    x0, x1, top, kind = t
    bw = x1 - x0
    d.rectangle([x0, top, x1, 10 ** 6], fill=col)
    if kind == 0:   # stepped setbacks (art-deco)
        for i in range(1, 3):
            inset = int(bw * 0.16 * i)
            d.rectangle([x0 + inset, top - int(bw * 0.28 * i), x1 - inset, top], fill=col)
    elif kind == 1:  # spire + antenna
        cx = (x0 + x1) // 2
        d.polygon([(x0 + bw * 0.2, top), (cx, top - bw * 1.1), (x1 - bw * 0.2, top)], fill=col)
        d.line([(cx, top - bw * 1.1), (cx, top - bw * 1.7)], fill=col, width=max(2, bw // 28))
    elif kind == 2:  # slanted roof
        d.polygon([(x0, top), (x1, top - bw * 0.45), (x1, top)], fill=col)
    elif kind == 3:  # gothic twin pinnacles
        for fx in (0.12, 0.88):
            px = x0 + bw * fx
            d.polygon([(px - bw * 0.08, top), (px, top - bw * 0.6), (px + bw * 0.08, top)], fill=col)
    elif kind == 4:  # water tank / dome
        d.rectangle([x0 + bw * 0.3, top - bw * 0.25, x0 + bw * 0.55, top], fill=col)
    # kind 5: flat block


def windows(d, t, rng, density, colours, scale):
    x0, x1, top, _ = t
    ww, wh = max(2, int(5 * scale)), max(2, int(7 * scale))
    gx, gy = int(13 * scale), int(17 * scale)
    lit_rows = rng.random() < 0.85
    for yy in range(int(top + gy), 10 ** 4 * 3, gy):
        if yy > d.im.size[1]:
            break
        row_on = rng.random() < (0.45 if lit_rows else 0.08)
        for xx in range(int(x0 + gx * 0.6), int(x1 - ww), gx):
            if row_on and rng.random() < density:
                c = colours[int(rng.integers(0, len(colours)))]
                d.rectangle([xx, yy, xx + ww, yy + wh], fill=c)


def skyline(w, h, seed=11):
    rng = np.random.default_rng(seed)
    s = w / 3840
    x, y = grid(w, h)
    # sky: near-black top, sodium-amber haze sitting on the horizon
    top = np.array([5, 6, 9], np.float32) / 255
    hor = np.array([70, 44, 20], np.float32) / 255
    t = np.clip((y - 0.02) / 0.62, 0, 1) ** 1.8
    sky = top + (hor - top) * t[..., None]
    sky += (AMBER * 0.34) * glow(x, y, 0.58, 0.64, 0.6, 0.14)[..., None]
    sky += (EMBER * 0.16) * glow(x, y, 0.18, 0.66, 0.35, 0.10)[..., None]
    # hazy moon high on the right, half lost in cloud
    mx, my, mr = 0.78, 0.2, 0.055
    md = np.sqrt(((x - mx) * w / h) ** 2 + (y - my) ** 2)
    moon = np.clip((mr - md) / 0.006, 0, 1) * (0.78 + 0.22 * fbm(w, h, seed + 4, 3, 24))
    sky += (np.array([1.0, 0.9, 0.74], np.float32) * 0.6) * moon[..., None]
    sky += (np.array([1.0, 0.85, 0.6], np.float32) * 0.18) * np.exp(-((md / (mr * 3.2)) ** 2))[..., None]
    # low clouds lit from below
    cl = fbm(w, h, seed + 1, 6, 4)
    cl = np.clip((cl - 0.42) * 2.2, 0, 1) * np.clip(1 - np.abs(y - 0.24) / 0.3, 0, 1)
    under = np.clip((y - 0.05) / 0.4, 0, 1)  # clouds lit amber from the city below
    ccol = (np.array([30, 30, 34], np.float32) / 255) * (1 - under[..., None]) + (np.array([96, 64, 34], np.float32) / 255) * under[..., None]
    sky = sky * (1 - 0.6 * cl[..., None]) + cl[..., None] * ccol
    # searchlight beams (plain light, nothing projected)
    for bx, ang, wid, k in ((0.27, -0.38, 0.018, 0.75), (0.62, 0.22, 0.014, 0.55)):
        by = 0.62
        dx, dy = math.sin(ang), -math.cos(ang)
        px, py = (x - bx) * (w / h), y - by
        along = px * dx + py * dy
        perp = np.abs(px * -dy + py * dx)
        spread = wid + along * 0.06
        beam = np.exp(-(perp / np.maximum(spread, 1e-4)) ** 2 * 2) * (along > 0) * np.exp(-along * 1.1)
        beam *= (0.55 + 0.45 * cl)  # catches in the clouds
        sky += beam[..., None] * k * np.array([1.0, 0.86, 0.58], np.float32)
    img = to_img(sky, seed)

    # three depth layers of towers, back to front
    layers = [
        dict(base=0.80, mh=0.10, xh=0.40, mw=50, xw=150, col=(34, 26, 22), win=0.03, wc=[(150, 104, 48)]),
        dict(base=0.90, mh=0.12, xh=0.48, mw=80, xw=230, col=(15, 14, 16), win=0.06,
             wc=[(255, 190, 70), (230, 160, 60), (180, 190, 205)]),
        dict(base=1.02, mh=0.14, xh=0.50, mw=150, xw=380, col=(5, 5, 7), win=0.05,
             wc=[(255, 196, 80), (255, 170, 40), (210, 215, 225)]),
    ]
    for i, L in enumerate(layers):
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        ts = towers(rng, w, h, int(h * L["base"]), int(h * L["mh"]), int(h * L["xh"]),
                    int(L["mw"] * s), int(L["xw"] * s), density=1.05)
        for t in ts:
            draw_tower(d, t, L["col"] + (255,), rng, w)
        img.paste(Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB"))
        # windows + their bloom
        wl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        wd = ImageDraw.Draw(wl)
        for t in ts:
            windows(wd, t, rng, L["win"], [c + (255,) for c in L["wc"]], s * (0.7 + 0.35 * i))
        bloom = wl.filter(ImageFilter.GaussianBlur(6 * s + 2))
        img = Image.alpha_composite(img.convert("RGBA"), bloom)
        img = Image.alpha_composite(img, wl).convert("RGB")
        # aerial perspective: haze between layers
        if i < 2:
            a = np.asarray(img, np.float32) / 255
            fog = glow(x, y, 0.5, L["base"] - 0.02, 1.2, 0.06)[..., None] * 0.22
            a = a * (1 - fog) + fog * np.array([70, 48, 26], np.float32) / 255
            img = to_img(a, seed + i, 0.0)
    # aircraft warning lights on the tallest front spires
    a = np.asarray(img, np.float32) / 255
    # rain: thin slanted streaks
    rain = Image.new("L", (w, h), 0)
    rd = ImageDraw.Draw(rain)
    for _ in range(int(2600 * s * s) + 400):
        rx, ry = rng.uniform(0, w), rng.uniform(-h * 0.1, h)
        ln = rng.uniform(18, 60) * s
        rd.line([(rx, ry), (rx - ln * 0.18, ry + ln)], fill=int(rng.uniform(25, 70)), width=max(1, int(s)))
    rain = np.asarray(rain.filter(ImageFilter.GaussianBlur(0.6)), np.float32)[..., None] / 255
    a = a + rain * np.array([0.75, 0.72, 0.68], np.float32) * 0.5
    # wet street reflection at the very bottom
    a *= vignette(x, y, 0.5)[..., None]
    return to_img(a, seed + 9, 0.014)


# ------------------------------------------------------------------ plate
def plate(w, h, seed=21):
    """Faceted armour: a low-poly gunmetal surface lit from the top-left,
    split by a glowing amber chevron seam."""
    rng = np.random.default_rng(seed)
    s = w / 3840
    x, y = grid(w, h)
    nx, ny = 15, 9
    pts = np.zeros((ny + 1, nx + 1, 2), np.float32)
    for j in range(ny + 1):
        for i in range(nx + 1):
            jx = 0 if i in (0, nx) else rng.uniform(-0.32, 0.32)
            jy = 0 if j in (0, ny) else rng.uniform(-0.32, 0.32)
            pts[j, i] = ((i + jx) / nx * w, (j + jy) / ny * h)
    L = np.array([-0.45, -0.6, 0.66], np.float32)
    L /= np.linalg.norm(L)
    img = Image.new("RGB", (w, h), (10, 11, 13))
    d = ImageDraw.Draw(img)
    edges = []
    for j in range(ny):
        for i in range(nx):
            a, b, c, e = pts[j, i], pts[j, i + 1], pts[j + 1, i + 1], pts[j + 1, i]
            for tri in ((a, b, c), (a, c, e)) if (i + j) % 2 else ((a, b, e), (b, c, e)):
                n = np.array([rng.normal(0, 0.45), rng.normal(0, 0.45), 1.0], np.float32)
                n /= np.linalg.norm(n)
                cxm = sum(t[0] for t in tri) / 3 / w
                cym = sum(t[1] for t in tri) / 3 / h
                lit = max(0.0, float(n @ L)) ** 3
                fall = math.exp(-(((cxm - 0.3) / 0.9) ** 2 + ((cym - 0.2) / 0.8) ** 2))
                v = 0.035 + 0.15 * lit * fall + 0.02 * fall
                col = (int(255 * v * 0.95), int(255 * v), int(255 * v * 1.1))
                d.polygon([tuple(t) for t in tri], fill=col)
                edges.append(tri)
    # fine bevel highlight on facet edges
    hl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    for tri in edges:
        hd.line([tuple(tri[0]), tuple(tri[1])], fill=(190, 200, 215, 16), width=max(1, int(1.5 * s)))
    img = Image.alpha_composite(img.convert("RGBA"), hl)
    # brushed metal grain
    streak = rng.random((h, w // 48 + 1), dtype=np.float32).repeat(48, 1)[:, :w]
    streak = np.asarray(Image.fromarray((streak * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0)),
                        np.float32) / 255
    a = np.asarray(img.convert("RGB"), np.float32) / 255 + (streak[..., None] - 0.5) * 0.02
    img = to_img(a, seed, 0.0).convert("RGBA")
    # amber chevron seam: an upward "^" cut across the plates, light leaking out
    leak = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(leak)
    apex = (w * 0.5, h * 0.36)
    for dy, wd, al in ((0, 5, 255), (h * 0.07, 3, 200)):
        ld.line([(w * 0.05, h * 0.92 + dy), (apex[0], apex[1] + dy), (w * 0.95, h * 0.92 + dy)],
                fill=(255, 184, 28, al), width=max(2, int(wd * s)), joint="curve")
    gl = leak.filter(ImageFilter.GaussianBlur(50 * s + 4))
    for _ in range(5):
        img = Image.alpha_composite(img, gl)
    img = Image.alpha_composite(img, leak.filter(ImageFilter.GaussianBlur(6 * s + 1)))
    img = Image.alpha_composite(img, leak)
    a = np.asarray(img.convert("RGB"), np.float32) / 255
    a *= vignette(x, y, 0.6)[..., None]
    return to_img(a, seed + 3, 0.012)


# ------------------------------------------------------------------ radar
def radar(w, h, seed=31):
    rng = np.random.default_rng(seed)
    s = w / 3840
    x, y = grid(w, h)
    asp = w / h
    cx, cy = 0.5, 1.05
    px, py = (x - cx) * asp, y - cy
    r = np.sqrt(px ** 2 + py ** 2)
    th = np.arctan2(px, -py)  # 0 = straight up
    bg = np.array([6, 7, 9], np.float32) / 255 + (np.array([24, 18, 10], np.float32) / 255) * np.clip(1 - r / 1.4, 0, 1)[..., None]
    # city street grid (perspective-free, slightly rotated)
    ang = 0.32
    gx = (x * asp) * math.cos(ang) - y * math.sin(ang)
    gy = (x * asp) * math.sin(ang) + y * math.cos(ang)
    n = fbm(w, h, seed, 4, 5)
    blocks = 1 - np.clip(np.minimum(np.abs(((gx * 22) % 1) - 0.5), np.abs(((gy * 22) % 1) - 0.5)) * 40 - 0.2, 0, 1)
    major = 1 - np.clip(np.minimum(np.abs(((gx * 5.5) % 1) - 0.5), np.abs(((gy * 5.5) % 1) - 0.5)) * 160 - 0.4, 0, 1)
    rgb = bg + (STEEL * 0.05) * blocks[..., None] * (0.4 + n[..., None]) + (STEEL * 0.09) * major[..., None]
    # range rings + ticks
    rings = np.zeros_like(r)
    for k in np.arange(0.15, 1.5, 0.15):
        rings += np.exp(-((r - k) / (0.0016 / s ** 0.2)) ** 2)
    rgb += (AMBER * 0.30) * np.clip(rings, 0, 1)[..., None] * np.clip(1.3 - r, 0, 1)[..., None]
    spokes = np.exp(-((np.mod(th + math.pi / 12, math.pi / 6) - math.pi / 12) * r / 0.0012) ** 2)
    rgb += (AMBER * 0.08) * spokes[..., None] * (r < 1.4)[..., None]
    # sweep: bright leading edge with a fading trail
    sweep = 0.55
    lag = np.mod(sweep - th, 2 * math.pi)
    trail = np.exp(-lag * 2.2) * (r < 1.5)
    edge = np.exp(-(lag * r / 0.004) ** 2) * (r < 1.5)
    rgb += (AMBER * 0.35) * trail[..., None] + (np.array([1, 0.92, 0.7], np.float32) * 0.8) * edge[..., None]
    # contacts (blips) lit by the sweep
    img = to_img(rgb, seed, 0.0).convert("RGBA")
    bl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bl)
    for _ in range(26):
        rr = rng.uniform(0.2, 1.25)
        aa = rng.uniform(-1.3, 1.3)
        lg = (sweep - aa) % (2 * math.pi)
        a = int(255 * max(0.12, math.exp(-lg * 1.6)))
        bx = (cx + rr * math.sin(aa) / asp) * w
        by = (cy - rr * math.cos(aa)) * h
        if 0 < bx < w and 0 < by < h:
            rad = rng.uniform(4, 9) * s + 2
            bd.ellipse([bx - rad, by - rad, bx + rad, by + rad], fill=(255, 196, 70, a))
    img = Image.alpha_composite(img, bl.filter(ImageFilter.GaussianBlur(10 * s + 2)))
    img = Image.alpha_composite(img, bl)
    a = np.asarray(img.convert("RGB"), np.float32) / 255
    a *= vignette(x, y, 0.55)[..., None]
    return to_img(a, seed + 5, 0.012)


SCENES = {"skyline": skyline, "plate": plate, "radar": radar}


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
