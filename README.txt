Switch2Pad - Switch 2 Joy-Cons and Pro Controller as Xbox controllers on Windows

SETUP (once)
1. Windows 10 or 11 with Bluetooth.
2. Install Python 3 from python.org (tick "Add python.exe to PATH").
3. Unzip this folder and double-click run.bat.
   The first run downloads two packages. If a "ViGEmBus" driver installer
   pops up, accept it: it is what creates the virtual Xbox controller.
   (ViGEmBus is no longer maintained by its author.)

BACKGROUND
- Run run.bat once, then use the Switch2Pad desktop shortcut: no terminal.
  Run run.bat again if you move this folder or update Python.
- Closing the window hides it; the icon by the clock (maybe under the ^ arrow)
  opens it again. Right-click it and choose Quit to stop.
- "Start with Windows" launches it hidden when you sign in. Tick it again if
  you move this folder.

USE
- Do NOT pair the controller in Windows Bluetooth settings. Remove it there
  if you already did.
- With Switch2Pad open, hold SYNC on the controller. Press SYNC again each
  time you reconnect.
- For a Joy-Con pair, sync one, wait for "Ready", then sync the other.
- Test at Win+R -> joy.cpl or a gamepad tester website.

BUTTONS
- ZL/ZR are the triggers (on/off; these controllers have digital triggers).
- -/+ are Back/Start, Home is Guide.
- GL, GR, C and Capture do nothing by default: edit EXTRA_BUTTONS near the
  top of switch2pad.py.

NOT INCLUDED
Gyro, Joy-Con mouse mode, headset audio, USB cable mode (Steam supports
wired Switch 2 controllers itself).

IF GAMES SEE DOUBLE INPUT
Turn off Steam Input for that game.

CREDITS
Protocol details from ndeadly/switch2_controller_research and
CareyScott/switch2controllerpc (and the projects it builds on).
