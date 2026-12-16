#!/usr/bin/env python3
"""Generate the Madz OS boot-splash artwork (macOS-style: black, white mark, thin bar).

usage: python3 tools/branding/make_boot_splash.py [repo-root]

Writes:
  config/includes.chroot/usr/share/plymouth/themes/madz/{logo,bar-track,bar-fill,entry,bullet}.png
  config/includes.binary/isolinux/splash.png             (BIOS live menu, 640x480)
  config/includes.binary/boot/grub/splash.png            (UEFI live menu background, 1920x1080)
  config/includes.binary/boot/grub/madz-theme/*          (UEFI live GRUB theme pixmaps)
  config/includes.chroot/usr/share/grub/themes/madz/*    (installed-system GRUB theme pixmaps)
GRUB .pf2 fonts are made with grub-mkfont from fonts-inter (needs grub-common + fonts-inter).
"""
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "..")
SS = 4  # supersampling factor for smooth edges
WHITE = (255, 255, 255, 255)
INTER = "/usr/share/fonts/opentype/inter/Inter-{}.otf"


def out(rel):
    p = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def mark(size, color=WHITE):
    """The Madz mark: a rounded single-stroke M whose middle vertex is a floating dot."""
    s = size * SS
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = s / 256.0
    w = int(22 * u)  # stroke width

    def line(pts):
        pts = [(x * u, y * u) for x, y in pts]
        d.line(pts, fill=color, width=w, joint="curve")
        for x, y in (pts[0], pts[-1]):
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=color)

    # two halves of the M, stopping short of the centre so the dot reads clearly
    line([(56, 200), (56, 64), (102, 115)])
    line([(154, 115), (200, 64), (200, 200)])
    r = 14 * u
    cx, cy = 128 * u, 146 * u
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)
    return im.resize((size, size), Image.LANCZOS)


def rounded(w, h, r, fill, outline=None, width=0):
    im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), r * SS, fill=fill,
                                         outline=outline, width=width * SS)
    return im.resize((w, h), Image.LANCZOS)


def text(draw, xy, s, size, weight="Regular", fill=WHITE, anchor="mm", spacing=0):
    f = ImageFont.truetype(INTER.format(weight), size)
    if spacing:
        # manual letter spacing for the airy wordmark
        widths = [draw.textlength(c, font=f) + spacing for c in s]
        x = xy[0] - (sum(widths) - spacing) / 2
        for c, cw in zip(s, widths):
            draw.text((x, xy[1]), c, font=f, fill=fill, anchor="lm")
            x += cw
    else:
        draw.text(xy, s, font=f, fill=fill, anchor=anchor)


# ---------------------------------------------------------------- Plymouth
PLY = "config/includes.chroot/usr/share/plymouth/themes/madz/"
mark(256).save(out(PLY + "logo.png"))
rounded(240, 6, 3, (255, 255, 255, 56)).save(out(PLY + "bar-track.png"))
rounded(240, 6, 3, (255, 255, 255, 235)).save(out(PLY + "bar-fill.png"))
rounded(280, 40, 20, (255, 255, 255, 26), (255, 255, 255, 90), 1).save(out(PLY + "entry.png"))
dot = Image.new("RGBA", (10 * SS, 10 * SS), (0, 0, 0, 0))
ImageDraw.Draw(dot).ellipse((0, 0, 10 * SS - 1, 10 * SS - 1), fill=WHITE)
dot.resize((10, 10), Image.LANCZOS).save(out(PLY + "bullet.png"))
# wordmark shown only on the password screen (no font needed inside the initramfs)
wm = Image.new("RGBA", (560, 40), (0, 0, 0, 0))
text(ImageDraw.Draw(wm), (280, 20), "Enter passphrase to unlock", 20, "Regular", (255, 255, 255, 200))
wm.save(out(PLY + "prompt.png"))


# ---------------------------------------------------------------- isolinux (BIOS live menu)
def isolinux():
    W, H = 640, 480
    im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    im.alpha_composite(mark(76), (320 - 38, 52))
    d = ImageDraw.Draw(im)
    text(d, (320, 158), "MADZ OS", 17, "Medium", (255, 255, 255, 235), spacing=6)
    text(d, (320, 183), "1.0 Nova", 12, "Regular", (255, 255, 255, 110))
    im.convert("RGB").save(out("config/includes.binary/isolinux/splash.png"))


isolinux()


# ---------------------------------------------------------------- GRUB theme (1920x1080 bg + pixmaps)
def grub_bg(path, version=True):
    W, H = 1920, 1080
    im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    im.alpha_composite(mark(168), (960 - 84, 170))
    d = ImageDraw.Draw(im)
    text(d, (960, 405), "MADZ OS", 38, "Medium", (255, 255, 255, 235), spacing=14)
    if version:
        text(d, (960, 452), "1.0 Nova", 24, "Regular", (255, 255, 255, 110))
    im.convert("RGB").save(path)


def grub_pixmaps(d):
    # 9-slice rounded selection highlight: select_{nw,n,ne,w,c,e,sw,s,se}.png
    r = 10
    full = rounded(3 * r, 3 * r, r, (255, 255, 255, 34), (255, 255, 255, 70), 1)
    names = {(0, 0): "nw", (1, 0): "n", (2, 0): "ne", (0, 1): "w", (1, 1): "c", (2, 1): "e",
             (0, 2): "sw", (1, 2): "s", (2, 2): "se"}
    for (cx, cy), n in names.items():
        full.crop((cx * r, cy * r, cx * r + r, cy * r + r)).save(os.path.join(d, f"select_{n}.png"))
    # GRUB bitmap fonts (names must match theme.txt)
    for size, weight in ((24, "Regular"), (24, "Medium"), (16, "Regular")):
        subprocess.run(["grub-mkfont", "-s", str(size), "-n", "Inter" if weight == "Regular" else f"Inter {weight}",
                        "-r", "0x20-0x7E,0xA0-0xFF,0x2022-0x2022",
                        "-o", os.path.join(d, f"inter-{weight.lower()}-{size}.pf2"), INTER.format(weight)],
                       check=True, stderr=subprocess.DEVNULL)


for themedir in ("config/includes.binary/boot/grub/madz-theme/",
                 "config/includes.chroot/usr/share/grub/themes/madz/"):
    p = out(themedir + "background.png")
    grub_bg(p)
    grub_pixmaps(os.path.dirname(p))
shutil.copy(out("config/includes.binary/boot/grub/madz-theme/background.png"),
            out("config/includes.binary/boot/grub/splash.png"))
print("boot splash artwork written")
