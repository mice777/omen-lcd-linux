#!/usr/bin/env python3
"""Render example screens for the 480x480 round cooler LCD into docs/gallery/.

Pure drawing with Pillow and sample data - no device access. Use these as starting
points: any function here returns a PIL image that `omen_lcd.LCD().send_image()` can show.

  python3 examples/gallery.py            # writes docs/gallery/*.png
  python3 examples/gallery.py --send 3   # also show screen #3 on the LCD
"""
import argparse
import colorsys
import math
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import dashboard  # noqa: E402
from metrics import Sample  # noqa: E402

S = 480
SS = 2
C = S * SS / 2


def font(bold, size):
    names = (["Ubuntu-B.ttf", "DejaVuSans-Bold.ttf"] if bold else ["Ubuntu-R.ttf", "DejaVuSans.ttf"])
    for n in names:
        for d in ("/usr/share/fonts/truetype/ubuntu/", "/usr/share/fonts/truetype/dejavu/"):
            try:
                return ImageFont.truetype(d + n, size * SS)
            except OSError:
                pass
    return ImageFont.load_default(size * SS)


def canvas(bg=(0, 0, 0)):
    img = Image.new("RGB", (S * SS, S * SS), bg)
    return img, ImageDraw.Draw(img)


def finish(img):
    return img.resize((S, S), Image.Resampling.LANCZOS)


def p(x, y):
    return x * SS, y * SS


# --- 1: the default dashboard -------------------------------------------------
def screen_dashboard():
    s = Sample(cpu_util=34, cpu_temp=58, ram_used=41, gpu_util=97, gpu_temp=71,
               vram_used=78, gpu_power=436)
    return dashboard.render(s, time.strptime("21:47:09", "%H:%M:%S"), angle=84)


# --- 2: analog clock ----------------------------------------------------------
def screen_clock():
    img, d = canvas((8, 10, 18))
    for i in range(60):
        a = math.radians(i * 6 - 90)
        r0 = 205 if i % 5 else 185
        col = (255, 255, 255) if i % 5 == 0 else (90, 95, 110)
        w = 6 if i % 5 == 0 else 2
        d.line((C + r0 * SS * math.cos(a), C + r0 * SS * math.sin(a),
                C + 222 * SS * math.cos(a), C + 222 * SS * math.sin(a)), fill=col, width=w * SS)
    d.text(p(240, 150), "LINUX", font=font(True, 26), fill=(230, 30, 50), anchor="mm")
    d.text(p(240, 330), "MON 28 DEC", font=font(False, 22), fill=(150, 155, 170), anchor="mm")
    hh, mm, ss = 10, 9, 36

    def hand(angle_deg, length, width, colour, tail=20):
        a = math.radians(angle_deg - 90)
        d.line((C - tail * SS * math.cos(a), C - tail * SS * math.sin(a),
                C + length * SS * math.cos(a), C + length * SS * math.sin(a)),
               fill=colour, width=width * SS)
    hand((hh % 12 + mm / 60) * 30, 120, 12, (240, 240, 245))
    hand((mm + ss / 60) * 6, 175, 8, (240, 240, 245))
    hand(ss * 6, 195, 3, (255, 60, 70), tail=40)
    d.ellipse((C - 12 * SS, C - 12 * SS, C + 12 * SS, C + 12 * SS), fill=(255, 60, 70))
    return finish(img)


# --- 3: single big temperature gauge -------------------------------------------
def screen_gauge():
    img, d = canvas()
    r, w = 210 * SS, 26 * SS
    box = (C - r, C - r, C + r, C + r)
    d.arc(box, 135, 405, fill=(35, 35, 42), width=w)
    temp = 67
    frac = (temp - 30) / 70
    for i in range(int(270 * frac)):
        t = 30 + 70 * i / 270
        d.arc(box, 135 + i, 135 + i + 1.6, fill=dashboard.gradient(t, dashboard.TEMP_STOPS), width=w)
    d.text(p(240, 108), "CPU", font=font(False, 34), fill=(170, 170, 180), anchor="mm")
    d.text(p(240, 268), f"{temp}°", font=font(True, 140), fill=(255, 255, 255), anchor="ms")
    pts = [(p(140 + i * 200 / 59, 335 - 25 * (0.5 + 0.5 * math.sin(i / 6)) - i / 4)) for i in range(60)]
    d.line(pts, fill=dashboard.gradient(temp, dashboard.TEMP_STOPS), width=3 * SS, joint="curve")
    d.text(p(240, 380), "max 74°  ·  2 min", font=font(False, 22), fill=(120, 120, 130), anchor="mm")
    return finish(img)


# --- 4: long job progress -------------------------------------------------------
def screen_progress():
    img, d = canvas((5, 5, 12))
    r, w = 215 * SS, 18 * SS
    box = (C - r, C - r, C + r, C + r)
    d.arc(box, 0, 360, fill=(30, 32, 45), width=w)
    frac = 0.73
    for i in range(int(360 * frac)):
        h = 0.55 + 0.25 * i / 360
        rgb = tuple(int(v * 255) for v in colorsys.hsv_to_rgb(h, 0.8, 1))
        d.arc(box, -90 + i, -90 + i + 1.6, fill=rgb, width=w)
    d.text(p(240, 135), "RENDERING", font=font(False, 26), fill=(140, 150, 190), anchor="mm")
    d.text(p(240, 250), "73%", font=font(True, 120), fill=(255, 255, 255), anchor="ms")
    d.text(p(240, 300), "frame 1752 / 2400", font=font(False, 26), fill=(200, 205, 225), anchor="mm")
    d.text(p(240, 345), "ETA 12:40", font=font(True, 30), fill=(120, 200, 255), anchor="mm")
    return finish(img)


# --- 5: generative art ------------------------------------------------------------
def screen_art():
    small = Image.new("RGB", (240, 240))
    px = small.load()
    for y in range(240):
        for x in range(240):
            zx, zy = (x - 120) / 80, (y - 120) / 80
            cx, cy = -0.79, 0.15
            n = 0
            while zx * zx + zy * zy < 4 and n < 60:
                zx, zy = zx * zx - zy * zy + cx, 2 * zx * zy + cy
                n += 1
            h = (0.62 + n / 60 * 0.9) % 1
            v = 0 if n == 60 else min(1, n / 18)
            px[x, y] = tuple(int(c * 255) for c in colorsys.hsv_to_rgb(h, 0.85, v))
    return small.resize((S, S), Image.Resampling.BICUBIC).filter(ImageFilter.SMOOTH)


# --- 6: a message -----------------------------------------------------------------
def screen_message():
    img = Image.new("RGB", (S * SS, S * SS))
    d = ImageDraw.Draw(img)
    for y in range(S * SS):
        k = y / (S * SS)
        d.line((0, y, S * SS, y), fill=(int(70 + 120 * k), int(20 + 30 * k), int(120 - 40 * k)))
    d.text(p(240, 175), "back in", font=font(False, 44), fill=(255, 235, 245), anchor="mm")
    d.text(p(240, 265), "5 min", font=font(True, 110), fill=(255, 255, 255), anchor="mm")
    d.text(p(240, 345), "coffee break", font=font(False, 30), fill=(255, 210, 230), anchor="mm")
    return finish(img)


# --- 7: retro LCD ------------------------------------------------------------------
def screen_retro():
    img, d = canvas((10, 20, 12))
    green, dim = (90, 255, 120), (25, 70, 35)
    mono = None
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",):
        try:
            mono = lambda s: ImageFont.truetype(f, s * SS)  # noqa: E731
        except OSError:
            pass
    mono = mono or (lambda s: font(True, s))
    rows = [("CPU", "58°C", "34%"), ("GPU", "71°C", "97%"), ("RAM", "41%", ""), ("PWR", "436W", "")]
    d.text(p(240, 100), "SYSTEM", font=mono(30), fill=green, anchor="mm")
    for i, (a, b, c) in enumerate(rows):
        y = 165 + i * 55
        d.text(p(95, y), a, font=mono(34), fill=green, anchor="lm")
        d.text(p(205, y), b, font=mono(34), fill=green, anchor="lm")
        d.text(p(330, y), c, font=mono(34), fill=green, anchor="lm")
    for y in range(0, S * SS, 4 * SS):  # scanlines
        d.line((0, y, S * SS, y), fill=(0, 0, 0), width=SS)
    d.ellipse((C - 228 * SS, C - 228 * SS, C + 228 * SS, C + 228 * SS), outline=dim, width=4 * SS)
    return finish(img).filter(ImageFilter.GaussianBlur(0.6))


# --- 8: weather-style card (sample data) -----------------------------------------
def screen_weather():
    img, d = canvas((12, 28, 60))
    for y in range(S * SS):
        k = y / (S * SS)
        d.line((0, y, S * SS, y), fill=(int(15 + 40 * k), int(40 + 60 * k), int(90 + 80 * k)))
    cx, cy, r = 240 * SS, 128 * SS, 40 * SS
    for i in range(12):
        a = math.radians(i * 30)
        d.line((cx + (r + 14 * SS) * math.cos(a), cy + (r + 14 * SS) * math.sin(a),
                cx + (r + 30 * SS) * math.cos(a), cy + (r + 30 * SS) * math.sin(a)),
               fill=(255, 210, 80), width=6 * SS)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 205, 60))
    d.text(p(240, 312), "-2°", font=font(True, 96), fill=(255, 255, 255), anchor="ms")
    d.text(p(240, 350), "sunny · wind 12 km/h", font=font(False, 24), fill=(215, 230, 255), anchor="mm")
    d.text(p(240, 388), "tomorrow  1° / -6°", font=font(False, 22), fill=(170, 195, 235), anchor="mm")
    return finish(img)


# --- 9: RGB test pattern ----------------------------------------------------------
def screen_rgb_test():
    img = Image.new("HSV", (S, S))
    px = img.load()
    c = S / 2
    for y in range(S):
        for x in range(S):
            dx, dy = x - c + 0.5, y - c + 0.5
            r = math.hypot(dx, dy) / c
            if r <= 1:
                px[x, y] = (int((math.atan2(dy, dx) / (2 * math.pi) % 1) * 255), int(min(1, r * 1.15) * 255), 255)
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    d.ellipse((c - 120, c - 120, c + 120, c + 120), fill=(0, 0, 0))
    f = font(True, 32)
    f = ImageFont.truetype(f.path, 64) if hasattr(f, "path") else f
    d.text((c, c - 38), "RGB", font=f, fill=(255, 255, 255), anchor="mm")
    for i, col in enumerate([(255, 0, 0), (0, 255, 0), (0, 0, 255)]):
        d.rectangle((c - 90 + i * 60, c + 10, c - 34 + i * 60, c + 40), fill=col)
    return img


SCREENS = [
    ("01-dashboard", screen_dashboard),
    ("02-analog-clock", screen_clock),
    ("03-temp-gauge", screen_gauge),
    ("04-render-progress", screen_progress),
    ("05-julia-art", screen_art),
    ("06-message", screen_message),
    ("07-retro-lcd", screen_retro),
    ("08-weather-card", screen_weather),
    ("09-rgb-test", screen_rgb_test),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--send", type=int, metavar="N", help="also show screen N (1-based) on the LCD")
    ap.add_argument("--out", default=str(ROOT / "docs" / "gallery"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    images = []
    for name, fn in SCREENS:
        im = fn()
        im.save(out / f"{name}.png")
        images.append(im)
        print(out / f"{name}.png")
    if args.send:
        from omen_lcd import LCD
        with LCD() as lcd:
            lcd.claim()
            lcd.send_image(images[args.send - 1])


if __name__ == "__main__":
    main()
