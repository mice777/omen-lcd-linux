#!/usr/bin/env python3
"""HP OMEN 45L cooler LCD (USB 03f0:7397 "LCD-PUMP") - minimal driver.

Only two protocol ops are used (see CLAUDE.md):
  0x41 claim/keep-alive  (report ID 1, 64 B)
  0x6E JPEG frame chunk  (report ID 2, 1024 B: 11 B header + up to 1013 B data)
No firmware ops. Never add 0x6B / flash writes here.

CLI:  python3 omen_lcd.py IMAGE [quality] [subsampling 2=4:2:0|0=4:4:4]
"""
import glob
import io
import os
import select
import sys
import time
from pathlib import Path

from PIL import Image

SIZE = 480
CHUNK = 1013
MAX_JPEG = 65535


def find_device() -> str:
    """Return /dev/hidrawN of the pump's data interface (the one with OUT endpoint 0x02)."""
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        dev = (Path(node) / "device").resolve()
        try:
            uevent = (dev / "uevent").read_text().upper()
        except OSError:
            continue
        if "000003F0:00007397" in uevent and (dev.parent / "ep_02").exists():
            return "/dev/" + Path(node).name
    raise FileNotFoundError("LCD-PUMP 03f0:7397 data interface not found")


def to_jpeg(img: Image.Image, quality: int = 90, subsampling: int = 2) -> bytes:
    """480x480 baseline JPEG under the pump's 64 KiB limit (quality steps down if needed)."""
    img = img.convert("RGB")
    if img.size != (SIZE, SIZE):
        w, h = img.size
        s = min(w, h)
        img = img.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2))
        img = img.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    for q in (quality, 82, 74, 65, 55, 45):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q, subsampling=subsampling, progressive=False)
        data = buf.getvalue()
        if len(data) <= MAX_JPEG:
            return data
    raise ValueError("cannot fit frame under 64 KiB")


class LCD:
    def __init__(self, path: str | None = None):
        self.path = path or find_device()
        self.fd = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _drain(self, timeout: float = 0.0) -> list[bytes]:
        out = []
        while select.select([self.fd], [], [], timeout)[0]:
            try:
                data = os.read(self.fd, 2048)
            except BlockingIOError:
                break
            if not data:
                break
            out.append(data)
            timeout = 0.05
        return out

    def _write(self, pkt: bytes, timeout: float = 2.0):
        end = time.monotonic() + timeout
        while True:
            try:
                os.write(self.fd, pkt)
                return
            except BlockingIOError:
                if time.monotonic() > end:
                    raise TimeoutError("HID write timed out")
                select.select([], [self.fd], [], 0.05)

    def claim(self) -> list[bytes]:
        self._drain()
        self._write(bytes([0x01, 0x41, 0, 0, 0, 1]).ljust(64, b"\0"))
        return self._drain(0.25)

    def send_jpeg(self, jpeg: bytes):
        if not jpeg or len(jpeg) > MAX_JPEG:
            raise ValueError(f"bad JPEG size {len(jpeg)}")
        n = (len(jpeg) + CHUNK - 1) // CHUNK
        for i in range(n):
            part = jpeg[i * CHUNK:(i + 1) * CHUNK]
            hdr = (bytes([0x02, 0x6E]) + len(jpeg).to_bytes(4, "big")
                   + i.to_bytes(3, "big") + len(part).to_bytes(2, "big"))
            self._write((hdr + part).ljust(1024, b"\0"))
            time.sleep(0.0005)
        self._drain()
        return n

    def send_image(self, img: Image.Image, quality: int = 90, subsampling: int = 2):
        jpeg = to_jpeg(img, quality, subsampling)
        return len(jpeg), self.send_jpeg(jpeg)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    q = int(sys.argv[2]) if len(sys.argv) > 2 else 90
    sub = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    with LCD() as lcd:
        lcd.claim()
        size, pkts = lcd.send_image(Image.open(sys.argv[1]), q, sub)
        print(f"{lcd.path}: {size} B JPEG in {pkts} packets")
