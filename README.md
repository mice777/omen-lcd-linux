# omen-lcd-linux

**Use the round LCD on your HP OMEN CPU cooler from Linux** — temperatures, a clock, a render
progress ring, your own art — without OMEN Gaming Hub and without Windows.

<p align="center">
  <img src="docs/gallery/01-dashboard.png" width="200">
  <img src="docs/gallery/02-analog-clock.png" width="200">
  <img src="docs/gallery/04-render-progress.png" width="200">
</p>

<p align="center">
  <img src="docs/real-omen-45l.jpg" width="640" alt="The default dashboard running on a real OMEN 45L under Ubuntu">
  <br><sub>The real thing: OMEN 45L on Ubuntu, default dashboard (time, CPU/GPU temperature and load, RAM/VRAM, GPU watts).</sub>
</p>

> ▶ **Video (1:37):** [HP OMEN cooler LCD on Ubuntu — no Windows, no OMEN Gaming Hub](https://www.youtube.com/watch?v=QfQHZCWfzP8)

## The problem

OMEN 45L desktops ship an AIO cooler with a 2.1" round 480×480 screen on the pump. The only
software for it is OMEN Gaming Hub — a Windows Store app. Install Ubuntu and the screen just
shows the factory logo forever. Wine can't run the Hub, and even in a Windows VM it refuses to
work without HP's firmware interfaces.

## The solution

The pump is a plain USB HID device (`03f0:7397`). The community worked out its protocol: a
handshake, then a JPEG cut into 1 KB packets. This repo is a ~130-line Python driver for that, a
live dashboard, a set of example screens — and a `CLAUDE.md` that lets
[Claude Code](https://claude.com/claude-code) do the setup and design for you.

## Quick start (with Claude Code)

```bash
git clone https://github.com/mice777/omen-lcd-linux ~/omen-lcd
cd ~/omen-lcd
claude
```

Then just talk to it:

> *install it*

> *show the CPU temperature in huge digits and the time under it, with a thin rainbow ring that turns once a minute*

Claude checks your hardware, tells you the one or two `sudo` commands to run (a udev rule so you
don't need root), puts a test picture on the cooler, starts a background service and then designs
the screen from your description — previewing every frame before it touches the device.

## Gallery

Everything below is a 480×480 image rendered by `examples/gallery.py` — anything Pillow can draw
fits on the cooler.

| | | |
|:-:|:-:|:-:|
| <img src="docs/gallery/01-dashboard.png" width="220"><br>live dashboard | <img src="docs/gallery/02-analog-clock.png" width="220"><br>analog clock | <img src="docs/gallery/03-temp-gauge.png" width="220"><br>temperature gauge |
| <img src="docs/gallery/04-render-progress.png" width="220"><br>long job progress | <img src="docs/gallery/05-julia-art.png" width="220"><br>generative art | <img src="docs/gallery/06-message.png" width="220"><br>a message |
| <img src="docs/gallery/07-retro-lcd.png" width="220"><br>retro LCD | <img src="docs/gallery/08-weather-card.png" width="220"><br>weather card (sample data) | <img src="docs/gallery/09-rgb-test.png" width="220"><br>RGB test |

## Manual install

```bash
sudo apt install python3-pil                        # if missing
sudo cp udev/99-omen-lcd.rules /etc/udev/rules.d/   # lets group plugdev write to the pump
sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=hidraw
id -nG | grep -w plugdev || sudo usermod -aG plugdev $USER   # then log out and in

python3 omen_lcd.py docs/gallery/09-rgb-test.png     # a picture on the cooler?
python3 dashboard.py --preview /tmp/p.png            # render without the device
systemctl --user enable --now ~/omen-lcd/systemd/omen-lcd.service   # live dashboard at login
```

The default dashboard shows the time with seconds, CPU and GPU temperature and load, RAM and
VRAM use and GPU power, refreshed every second (~3 % of one CPU core). GPU values need an
NVIDIA card (NVML); without one they show `--`.

## Supported hardware

| Device | Status |
|---|---|
| OMEN by HP 45L GT22-3xxx, LCD pump `03f0:7397`, firmware V3.05.019 | tested |
| OMEN MAX 45L GT23-0xxx | same pump, reported working by other projects |

Check yours: `lsusb -d 03f0:7397`.

## How it works

| Op | Report | Meaning |
|---|---|---|
| `0x41` | ID 1, 64 B | claim / keep-alive |
| `0x6E` | ID 2, 1024 B each | one 480×480 baseline JPEG (≤ 64 KB) in 1013-byte chunks with an 11-byte header |

Nothing else is ever sent — no firmware commands. Details in [CLAUDE.md](CLAUDE.md).

## Credits

Protocol research by [Xedecimal/omen-led-lcd](https://github.com/Xedecimal/omen-led-lcd) and
[frankfeigit/omen-max-45l-lcd](https://github.com/frankfeigit/omen-max-45l-lcd). This is an
independent, minimal implementation.

Not affiliated with HP. OMEN is a trademark of HP Inc. Use at your own risk.

## License

MIT
