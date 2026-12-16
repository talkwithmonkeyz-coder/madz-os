#!/usr/bin/env python3
"""Generate the Madz OS 2.0 "Aurora Silk" wallpaper collection.

Procedural, resolution-independent: layered translucent silk ribbons with a
glass sheen on their crest, soft depth shadow, a glow bloom and fine film grain
(the grain also kills 8-bit banding on big gradients). No third-party art, so
the license is clean (CC-BY-SA-4.0 like the rest of Madz branding).

  python3 tools/branding/make_wallpapers.py OUTDIR [WIDTH HEIGHT [name,name]]
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np
from PIL import Image


def hexrgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32) / 255.0


def lerp(a, b, t):
    return a + (b - a) * t


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


# Each palette: background top/bottom, glow, then ribbons back -> front
PALETTES = {
    # Default (night): ink navy, electric blue -> violet -> magenta, cyan rim
    "silk-night": dict(
        bg=("#05060f", "#0a0b1e"), glow=("#3b5bff", 0.55), glow2=("#ff3dbb", 0.30),
        ribbons=["#1b1f6b", "#3a2aa8", "#6a35d9", "#c23fd6", "#2f7bff", "#18d4ff"],
        sheen="#ffffff", dark=True),
    # Day: pearl white, sky blue, lilac, soft peach
    "silk-day": dict(
        bg=("#eef2ff", "#dfe6fb"), glow=("#8fb8ff", 0.55), glow2=("#ffb8e0", 0.35),
        ribbons=["#c9d6ff", "#a8b8ff", "#b9a4ff", "#ffb3d9", "#7fb2ff", "#5fd3ff"],
        sheen="#ffffff", dark=False),
    # Classic aurora refresh: teal/cyan/green over midnight
    "aurora": dict(
        bg=("#030a12", "#06121f"), glow=("#00e0ff", 0.45), glow2=("#7a5cff", 0.30),
        ribbons=["#0b2a4a", "#0d4f6e", "#0a8c9e", "#17c4b2", "#6f6bff", "#00e5ff"],
        sheen="#e9ffff", dark=True),
    # Ember: graphite with warm amber/rose (for people who want warm)
    "ember": dict(
        bg=("#0b0809", "#150d10"), glow=("#ff6a3d", 0.40), glow2=("#ff2f7a", 0.30),
        ribbons=["#3a1420", "#6d1f3a", "#b02a4f", "#e8503f", "#ff8a3d", "#ffc06b"],
        sheen="#fff2e6", dark=True),
    # Mono: graphite/silver, very calm, for focus
    "graphite": dict(
        bg=("#0c0d10", "#141519"), glow=("#8a93a6", 0.25), glow2=("#5b6478", 0.20),
        ribbons=["#1a1c22", "#23262e", "#2e323c", "#3b404c", "#4d5462", "#6b7385"],
        sheen="#ffffff", dark=True),
}


def render(name, W, H, seed=7):
    p = PALETTES[name]
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    u = x / W            # 0..1
    v = y / H            # 0..1
    asp = W / H

    top, bot = hexrgb(p["bg"][0]), hexrgb(p["bg"][1])
    img = lerp(top, bot, v[..., None])

    # big soft blooms
    def bloom(cx, cy, r, col, a):
        d = np.sqrt(((u - cx) * asp) ** 2 + (v - cy) ** 2)
        k = np.exp(-(d / r) ** 2)[..., None]
        return k * hexrgb(col) * a

    if p["dark"]:
        img = img + bloom(0.30, 0.62, 0.55, p["glow"][0], p["glow"][1])
        img = img + bloom(0.80, 0.30, 0.45, p["glow2"][0], p["glow2"][1])
    else:
        img = lerp(img, hexrgb(p["glow"][0]), (np.exp(-(((u - .25) * asp) ** 2 + (v - .65) ** 2) / .35) * p["glow"][1])[..., None])
        img = lerp(img, hexrgb(p["glow2"][0]), (np.exp(-(((u - .82) * asp) ** 2 + (v - .28) ** 2) / .25) * p["glow2"][1])[..., None])

    # silk ribbons: each is a band between two warped curves
    n = len(p["ribbons"])
    sheen = hexrgb(p["sheen"])
    for i, col in enumerate(p["ribbons"]):
        c = hexrgb(col)
        f = i / max(1, n - 1)
        ph = rng.uniform(0, 2 * math.pi, 4)
        # centre line sweeps from lower-left up to the right, like a fold of silk
        base = 0.80 - 0.38 * u - 0.05
        warp = (0.060 * np.sin(2 * math.pi * (u * (0.55 + 0.06 * i)) + ph[0])
                + 0.020 * np.sin(2 * math.pi * (u * (1.05 + 0.08 * i)) + ph[1]))
        centre = base + warp + (f - 0.5) * 0.30
        thick = (0.085 + 0.07 * (1 - f)) * (0.70 + 0.50 * np.sin(2 * math.pi * u * 0.45 + ph[3]) ** 2)
        dist = (v - centre) / thick                     # -1..1 inside band
        inside = smooth(1.15, 0.80, np.abs(dist))      # soft edges
        # fake 3D cylinder shading across the band
        shade = 0.50 + 0.50 * np.cos(np.clip(dist, -1.6, 1.6) * 0.85)
        alpha = (0.30 + 0.45 * f) * inside
        if not p["dark"]:
            alpha = alpha * 0.85
        layer = c * shade[..., None]
        # depth shadow just below the ribbon
        sh = np.exp(-((dist - 1.5) / 0.9) ** 2) * (0.30 if p["dark"] else 0.10)
        img = img * (1 - sh[..., None])
        img = lerp(img, layer, alpha[..., None])
        # glass sheen on the crest (upper edge)
        crest = np.exp(-((dist + 0.55) / 0.22) ** 2) * (0.16 + 0.24 * f)
        crest *= 0.6 + 0.4 * np.sin(2 * math.pi * u * 1.3 + ph[0]) ** 2
        img = img + (crest * (0.55 if p["dark"] else 0.45))[..., None] * sheen
        # thin bright rim line for a hi-fi edge
        rim = np.exp(-((dist + 0.95) / 0.02) ** 2) * (0.05 + 0.14 * f)
        img = img + rim[..., None] * lerp(c, sheen, 0.6)

    # vignette
    d = np.sqrt(((u - 0.5) * 1.1) ** 2 + ((v - 0.5) * 1.25) ** 2)
    vig = smooth(0.35, 0.95, d)[..., None]
    img = img * (1 - vig * (0.55 if p["dark"] else 0.12))

    # gentle filmic tone curve + grain (dither)
    img = np.clip(img, 0, None)
    img = img / (1 + img * 0.18) * 1.18
    grain = rng.normal(0, 1.0 / 255 * 1.4, (H, W, 1)).astype(np.float32)
    img = np.clip(img + grain, 0, 1)
    return Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGB")


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "wallpapers-out"
    W = int(sys.argv[2]) if len(sys.argv) > 2 else 3840
    H = int(sys.argv[3]) if len(sys.argv) > 3 else 2160
    only = sys.argv[4].split(",") if len(sys.argv) > 4 else list(PALETTES)
    os.makedirs(out, exist_ok=True)
    for name in only:
        im = render(name, W, H)
        path = os.path.join(out, f"{name}.jpg")
        # 4:4:4 + high quality: no chroma smear on the thin rim lines
        im.save(path, quality=92, subsampling=0, optimize=True, progressive=True)
        print(path, os.path.getsize(path) // 1024, "KB")


if __name__ == "__main__":
    main()
