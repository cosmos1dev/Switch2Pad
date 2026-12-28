<div align="center">

<img src="banner.png" alt="Switch2Pad" width="100%">

Switch2Pad lets you play PC games with your Switch 2 Joy-Cons or Pro Controller.<br>
It connects over Bluetooth, and Windows sees an Xbox controller.

![Windows 10+](https://img.shields.io/badge/Windows-10%2B-ff6f59?style=for-the-badge&labelColor=1b1f3b)
![Python 3](https://img.shields.io/badge/Python-3-ff6f59?style=for-the-badge&labelColor=1b1f3b&logo=python&logoColor=white)
![Status](https://img.shields.io/badge/status-experimental-ff6f59?style=for-the-badge&labelColor=1b1f3b)

</div>

## Getting started

1. Install [Python 3](https://www.python.org/downloads/). Tick **Add python.exe to PATH**.
2. Click **Code > Download ZIP** here and unzip it somewhere it can stay.
3. Run `run.bat`. If it asks to install the ViGEmBus driver, accept.
4. Hold **SYNC** on the controller until the lights sweep.

From then on, open it with the **Switch2Pad** shortcut on your desktop. Closing the window leaves it running by the clock.

> Don't pair the controller in Windows Bluetooth settings. Switch2Pad connects to it directly.

Using two Joy-Cons? Sync one, wait for **Ready**, then sync the other.

## Buttons

Face buttons match by position, so Nintendo's B is Xbox A. There's a checkbox to match by letter instead. ZL and ZR are the triggers, minus and plus are Back and Start, and Home is Guide.

GL, GR, C and Capture aren't assigned. You can set them in `EXTRA_BUTTONS` inside `switch2pad.py`.

## If something goes wrong

- **Won't connect:** turn the Switch 2 off, keep the controller close and hold SYNC again.
- **Unreachable or TimeoutError:** turn Bluetooth off and on, then wait a few minutes.
- **Double input in a game:** turn off Steam Input for that game.
- **Shortcut stopped working:** run `run.bat` again.

## Roadmap

<img src="roadmap.png" alt="Done: Pro Controller, Joy-Con pairs, sideways mode, rumble, tray app, start with Windows, button layouts. Next: reconnect without SYNC, remapping in the app. Later: gyro, mouse mode, USB cable." width="100%">

## Credits

Built on the reverse-engineering work of [ndeadly/switch2_controller_research](https://github.com/ndeadly/switch2_controller_research) and [CareyScott/switch2controllerpc](https://github.com/CareyScott/switch2controllerpc), along with the projects it builds on.

<sub>Unofficial fan project, not affiliated with Nintendo or Microsoft.</sub>
