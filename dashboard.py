#!/usr/bin/env python3
"""HP OMEN cooler LCD dashboard, refreshed every second.

Layout (480x480 round):  clock on top; two columns CPU | GPU with temperature,
load % + bar, RAM % | VRAM % + bar, GPU watts; RGB ring at the edge turning 6°/s (1 rev/min).

  python3 dashboard.py                  # run loop (what the systemd user service runs)
  python3 dashboard.py --once           # send one frame and exit
  python3 dashboard.py --preview a.png  # render to PNG only, no device access
"""
import argparse
import math
import signal
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import Metrics, Sample  # noqa: E402
from omen_lcd import LCD, SIZE  # noqa: E402

SS = 2                      # supersampling factor
RING_R, RING_W = 238, 5     # RGB ring outer radius / width (px)
COL_L, COL_R = 155, 325     # column centres (px)

FONT_BOLD = ["/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
FONT_REG = ["/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]

GREY, DIM, WHITE, TRACK = (150, 150, 160), (110, 110, 120), (255, 255, 255), (40, 40, 46)
TEMP_STOPS = [(30, (0, 200, 255)), (50, (0, 230, 120)), (65, (180, 230, 0)),
              (75, (255, 190, 0)), (85, (255, 90, 0)), (95, (255, 0, 40))]
LOAD_STOPS = [(0, (0, 200, 255)), (40, (0, 230, 120)), (70, (255, 200, 0)), (90, (255, 40, 40))]


def _font(paths, size):
    for path in paths:
        try:
            return ImageFont.truetype(path, size * SS)
        except OSError:
            pass
    return ImageFont.load_default(size * SS)


F_TIME = _font(FONT_BOLD, 48)
F_LABEL = _font(FONT_REG, 26)
F_TEMP = _font(FONT_BOLD, 84)
F_LOAD = _font(FONT_BOLD, 30)
F_MEM = _font(FONT_REG, 24)
F_EXTRA = _font(FONT_BOLD, 28)
EXTRA_Y = 380  # row under the columns: (empty) | GPU watts


def gradient(v, stops):
    if v is None:
        return DIM
    if v <= stops[0][0]:
        return stops[0][1]
    for (v0, c0), (v1, c1) in zip(stops, stops[1:]):
        if v <= v1:
            k = (v - v0) / (v1 - v0)
            return tuple(int(a + (b - a) * k) for a, b in zip(c0, c1))
    return stops[-1][1]


def fmt(v, suffix=""):
    return "--" if v is None else f"{v:.0f}{suffix}"


def bar(d, cx, y, w, h, value, colour):
    x0, x1 = (cx - w / 2) * SS, (cx + w / 2) * SS
    y0, y1 = y * SS, (y + h) * SS
    d.rounded_rectangle((x0, y0, x1, y1), radius=h * SS / 2, fill=TRACK)
    if value:
        xf = x0 + (x1 - x0) * max(0.0, min(1.0, value / 100))
        xf = max(xf, x0 + h * SS)  # any non-zero value shows at least a dot
        d.rounded_rectangle((x0, y0, xf, y1), radius=h * SS / 2, fill=colour)


def column(d, cx, name, temp, load, mem_name, mem):
    d.text((cx * SS, 128 * SS), name, font=F_LABEL, fill=GREY, anchor="mm")
    d.text((cx * SS, 212 * SS), fmt(temp, "°"), font=F_TEMP, fill=gradient(temp, TEMP_STOPS), anchor="ms")
    load_c = gradient(load, LOAD_STOPS)
    d.text((cx * SS, 250 * SS), fmt(load, " %"), font=F_LOAD, fill=WHITE, anchor="mm")
    bar(d, cx, 270, 120, 8, load, load_c)
    label = f"{mem_name} "
    value = fmt(mem, " %")
    lw, vw = d.textlength(label, font=F_MEM), d.textlength(value, font=F_MEM)
    x = cx * SS - (lw + vw) / 2
    d.text((x, 318 * SS), label, font=F_MEM, fill=GREY, anchor="lm")
    d.text((x + lw, 318 * SS), value, font=F_MEM, fill=WHITE, anchor="lm")
    bar(d, cx, 334, 120, 6, mem, gradient(mem, LOAD_STOPS))


def extra_row(d, s: Sample):
    # GPU column: board power (CPU column slot intentionally left empty)
    d.text((COL_R * SS, EXTRA_Y * SS), fmt(s.gpu_power, "W"), font=F_EXTRA, fill=WHITE, anchor="mm")


def render(s: Sample, now: time.struct_time, angle: float = 0.0) -> Image.Image:
    S = SIZE * SS
    img = Image.new("RGB", (S, S), (0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((S / 2, 80 * SS), time.strftime("%H:%M:%S", now), font=F_TIME, fill=WHITE, anchor="mm")
    column(d, COL_L, "CPU", s.cpu_temp, s.cpu_util, "RAM", s.ram_used)
    column(d, COL_R, "GPU", s.gpu_temp, s.gpu_util, "VRAM", s.vram_used)
    extra_row(d, s)
    out = img.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    ring, mask = rgb_ring()
    out.paste(ring.rotate(-angle, resample=Image.Resampling.BICUBIC), (0, 0), mask)
    return out


_RING = None


def rgb_ring():
    """Full-hue ring and its antialiased mask; built once, colours rotated per frame."""
    global _RING
    if _RING is None:
        S = SIZE * SS
        c = S / 2
        hue = Image.new("HSV", (S, S))
        px = hue.load()
        for y in range(S):
            for x in range(S):
                a = math.atan2(y - c + 0.5, x - c + 0.5)
                px[x, y] = (int((a / (2 * math.pi) % 1.0) * 255), 255, 255)
        m = Image.new("L", (S, S), 0)
        md = ImageDraw.Draw(m)
        ro, ri = RING_R * SS, (RING_R - RING_W) * SS
        md.ellipse((c - ro, c - ro, c + ro, c + ro), fill=255)
        md.ellipse((c - ri, c - ri, c + ri, c + ri), fill=0)
        _RING = (hue.convert("RGB").resize((SIZE, SIZE), Image.Resampling.LANCZOS),
                 m.resize((SIZE, SIZE), Image.Resampling.LANCZOS))
    return _RING


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--preview", metavar="PNG")
    ap.add_argument("--interval", type=float, default=1.0)
    args = ap.parse_args()

    metrics = Metrics()
    if args.preview:
        time.sleep(0.5)  # so CPU load has a measurement window
        render(metrics.sample(), time.localtime(), 0).save(args.preview)
        print(args.preview)
        return

    running = True

    def stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    lcd, last_claim = None, 0.0
    while running:
        t0 = time.monotonic()
        now = time.time()
        sample = metrics.sample()
        angle = (int(now) % 60) * 6  # 6°/s locked to the wall clock = one turn per minute
        try:
            if lcd is None:
                lcd = LCD()
                last_claim = 0.0
            if t0 - last_claim > 30:  # keep-alive
                lcd.claim()
                last_claim = t0
            lcd.send_image(render(sample, time.localtime(now), angle))
        except (OSError, TimeoutError) as e:  # unplugged, suspended, taken by a VM...
            print(f"LCD error: {e}; retrying", file=sys.stderr, flush=True)
            if lcd:
                lcd.close()
            lcd = None
            time.sleep(2)
        if args.once:
            break
        # wake just after the next wall-clock tick so the seconds never skip or repeat
        time.sleep(args.interval - (time.time() % args.interval) + 0.005)
    if lcd:
        lcd.close()


if __name__ == "__main__":
    main()
