# omen-lcd-linux — guide for Claude

This repo drives the round 480×480 LCD on the CPU cooler pump of HP OMEN desktops from Linux
(no OMEN Gaming Hub, no Windows). The user typically cloned it, started `claude` here and said
something like *"install it"* and/or *"show me X on the display"*. Your job:

1. **Install** — check the hardware, set up permissions, get a picture on the LCD, start the service.
2. **Customize** — turn the user's own words into a screen design (`dashboard.py` or a new script).

The user may not be technical. Keep their system clean: user-space only, every change reversible,
and explain each `sudo` command before asking them to run it (you usually cannot type their password).

## Safety rules (never relax)

- Talk to the pump **only** with op `0x41` (claim) and op `0x6E` (JPEG frame) as implemented in
  `omen_lcd.py`. **Never** send anything else, never implement firmware/flash ops (`0x6B` etc.),
  never write to interface 0 (boot-mouse endpoint).
- Don't install OMEN Gaming Hub (Wine won't run it; in a VM it hangs on missing HP WMI devices),
  `liquidctl` (doesn't know the device) or generic RGB suites for this — not needed.
- Don't run I2C/SMBus scanners (`i2cdetect` etc.): on some OMENs a bare read hangs the RAM-RGB
  controller and the whole DIMM SMBus until a full power-off.
- One process drives the LCD at a time. Stop the service before testing other scripts.

## Hardware

| | |
|---|---|
| USB device | `03f0:7397` "LCD-PUMP" (HP OEM, Witmod HID LCD controller) |
| Panel | 2.1" round IPS, **480×480**, the corners are not visible |
| Tested | OMEN by HP 45L GT22-3xxx (board 8D2C), firmware `OMEN-LCD-CAP V3.05.019`, Ubuntu 26.04, kernel 7.0 |
| Same pump, reported by others | OMEN MAX 45L GT23-0xxx |

Check with: `lsusb -d 03f0:7397` and `cat /sys/class/dmi/id/product_name`.
If the device is absent, stop and tell the user — this repo won't help them.

## Install (do it in this order, verify each step)

1. **Dependencies**: `python3 -c "import PIL"` (else `sudo apt install python3-pil`). Fonts: Ubuntu
   or DejaVu (`fonts-ubuntu` / `fonts-dejavu-core`), anything else falls back to Pillow's default.
2. **Permission** (one-time, needs the user's sudo):
   ```
   sudo cp udev/99-omen-lcd.rules /etc/udev/rules.d/
   sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=hidraw
   ```
   The rule gives group `plugdev` read/write on the pump's hidraw node. Check `id -nG` contains
   `plugdev`; if not: `sudo usermod -aG plugdev $USER` and the user must log out and in.
   Verify: `ls -l /dev/hidraw*` → the pump nodes show `root plugdev` and `crw-rw----`.
3. **First picture**: `python3 omen_lcd.py docs/gallery/09-rgb-test.png` → the user should see a
   colour wheel with "RGB". Ask them to confirm.
4. **Live dashboard**: `python3 dashboard.py --once`, then the service. `systemd/omen-lcd.service`
   assumes the repo is at `~/omen-lcd`; if it is elsewhere, fix `ExecStart` first. Then
   `systemctl --user enable --now "$PWD/systemd/omen-lcd.service"` and check
   `systemctl --user status omen-lcd`.
5. Optional: start before login with `loginctl enable-linger $USER` (ask first).

Uninstall: `systemctl --user disable --now omen-lcd`, `sudo rm /etc/udev/rules.d/99-omen-lcd.rules`,
delete the folder.

## Files

| File | What |
|---|---|
| `omen_lcd.py` | driver: `find_device()`, `LCD().claim()`, `.send_image(PIL.Image)`, `.send_jpeg(bytes)`. CLI: `python3 omen_lcd.py IMAGE [quality] [subsampling]` |
| `metrics.py` | `Metrics().sample()` → CPU load/temp, RAM %, NVIDIA GPU load/temp/VRAM %/watts (NVML via ctypes, ~2 ms). Missing values are `None` (shown as `--`) |
| `dashboard.py` | the default screen + the 1 Hz loop: `--preview out.png` (render only), `--once`, `--interval N` |
| `examples/gallery.py` | 9 example screens (clock, gauge, progress, art, message, retro, weather, test) → `docs/gallery/`; `--send N` shows one |
| `systemd/omen-lcd.service` | systemd **user** unit running `dashboard.py` |
| `udev/99-omen-lcd.rules` | hidraw permission rule |

## Customizing — turning the user's words into a screen

- Design loop: edit → `python3 dashboard.py --preview /tmp/p.png` → **look at the PNG yourself**
  (Read it) → fix overlaps → only then `systemctl --user restart omen-lcd` and ask the user how it
  looks on the real panel.
- Canvas: 480×480, but it's a circle — keep text inside radius ~215 px from the centre (240,240);
  the top/bottom rows are narrow. Black backgrounds look best on the IPS panel.
- Render at 2× and downscale (`SS = 2` in the scripts) for smooth arcs and text.
- Frames: baseline JPEG ≤ 65535 B; quality 90 with 4:2:0 is visually perfect. `to_jpeg()` steps the
  quality down automatically if a busy image is too big.
- Refresh: 1 fps costs ~3 % of one CPU core. Smooth animation is possible (the panel takes
  ≥ 25 fps) but costs CPU — ask before going above a few fps. The loop wakes just after each
  wall-clock second so a seconds display never skips.
- Re-use `examples/gallery.py` functions as starting points; copy one into `dashboard.py`'s
  `render()` or write a new script and point the service's `ExecStart` at it.
- New data sources: add a field to `Sample` in `metrics.py`. Ideas: AMD GPU (`/sys/class/drm/card*/device/gpu_busy_percent`
  + amdgpu hwmon), disk/network rates (`/proc/diskstats`, `/proc/net/dev`), weather (ask before
  adding network calls), media "now playing" (`playerctl`), a job's progress from a file.
- Fan RPM is generally **not** readable on these desktops (hp-wmi reports 0; real values need a
  kernel module) — tell the user instead of trying.
- Keep `CLAUDE.md` in the user's copy up to date when you change the design, so the next
  session knows what is on screen.

## Protocol (reference)

- Interface 1 (vendor HID, usage page 0xFF1A) has EP 0x02 OUT 1024 B — that is the hidraw node the
  driver picks (`ep_02` exists next to it). hidraw numbers change between boots.
- `0x41` claim / keep-alive: report ID 1, 64 B: `01 41 00 00 00 01 00…`. Sent at start and every 30 s.
- `0x6E` frame: report ID 2, 1024-B reports: `02 6e` · JPEG length (4 B, big-endian) · chunk index
  (3 B) · chunk length (2 B) · ≤ 1013 B of JPEG · zero padding. Fire-and-forget.
- The panel keeps the last frame across a warm reboot; after a power-off it shows HP's logo until
  the service sends a frame.
- If the pump is passed through to a VM, Linux doesn't see it; the service just retries every 2 s.

## Credits

The protocol was reverse-engineered by the community, notably
[Xedecimal/omen-led-lcd](https://github.com/Xedecimal/omen-led-lcd) and
[frankfeigit/omen-max-45l-lcd](https://github.com/frankfeigit/omen-max-45l-lcd).
This repo is an independent, minimal implementation.
