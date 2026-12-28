"""Switch2Pad: use Switch 2 Joy-Con 2 / Pro Controller as Xbox 360 pads on Windows.

Connects over Bluetooth LE and feeds a virtual controller through ViGEmBus.
The protocol is community reverse-engineered (ndeadly/switch2_controller_research);
Nintendo does not publish it.
"""
import asyncio
import json
import os
import queue
import sys
import threading

NINTENDO_BLE_COMPANY = 0x0553
NINTENDO_VID = 0x057E
RIGHT, LEFT, PRO = 0x2066, 0x2067, 0x2069
NAMES = {RIGHT: "Joy-Con 2 (R)", LEFT: "Joy-Con 2 (L)", PRO: "Pro Controller 2"}

SERVICE_UUID = "ab7de9be-89fe-49ad-828f-118f09df7fd0"
INPUT_UUID = "ab7de9be-89fe-49ad-828f-118f09df7fd2"
COMMAND_UUID = "649d4ac9-8eb7-4e6c-af44-1ea54fe5f005"
RESPONSE_UUID = "c765a961-d9d8-4d36-a20a-5315b111836a"
RUMBLE_UUID = {
    LEFT: "289326cb-a471-485d-a8f4-240c14f18241",
    RIGHT: "fa19b0fb-cd1f-46a7-84a1-bbb09e00c149",
    PRO: "cc483f51-9258-427d-a939-630c31f72b05",
}

BUTTONS = {
    "Y": 0x1, "X": 0x2, "B": 0x4, "A": 0x8, "SR_R": 0x10, "SL_R": 0x20,
    "R": 0x40, "ZR": 0x80, "MINUS": 0x100, "PLUS": 0x200, "R_STICK": 0x400,
    "L_STICK": 0x800, "HOME": 0x1000, "CAPTURE": 0x2000, "C": 0x4000,
    "DOWN": 0x10000, "UP": 0x20000, "RIGHT": 0x40000, "LEFT": 0x80000,
    "SR_L": 0x100000, "SL_L": 0x200000, "L": 0x400000, "ZL": 0x800000,
    "GR": 0x1000000, "GL": 0x2000000,
}

# Xbox pads have no spare buttons. To use the extra ones, add entries here,
# e.g. {"GL": "A", "GR": "B", "C": "BACK"} (right-hand side = Xbox button).
EXTRA_BUTTONS = {}

COMMON = {
    "UP": "UP", "DOWN": "DOWN", "LEFT": "LEFT", "RIGHT": "RIGHT",
    "L": "LB", "R": "RB", "PLUS": "START", "MINUS": "BACK", "HOME": "GUIDE",
    "L_STICK": "LS", "R_STICK": "RS",
}
# Default: same physical position (Nintendo's bottom button = Xbox A).
FACE_BY_POSITION = {"B": "A", "A": "B", "Y": "X", "X": "Y"}
FACE_BY_LABEL = {"A": "A", "B": "B", "X": "X", "Y": "Y"}

# One Joy-Con held sideways: which button sits at bottom/right/left/top.
SIDEWAYS = {
    LEFT: {"bottom": "LEFT", "right": "DOWN", "left": "UP", "top": "RIGHT",
           "SL_L": "LB", "SR_L": "RB", "L": "LB", "ZL": "RB",
           "MINUS": "START", "L_STICK": "LS"},
    RIGHT: {"bottom": "A", "right": "X", "left": "B", "top": "Y",
            "SL_R": "LB", "SR_R": "RB", "R": "LB", "ZR": "RB",
            "PLUS": "START", "R_STICK": "LS", "HOME": "GUIDE"},
}

DEFAULT_CAL = ((2048, 2048), (1500, 1500), (1500, 1500))


def unpack12(b):
    v = int.from_bytes(b[:3], "little")
    return v & 0xFFF, v >> 12


def parse_calibration(data):
    """9 bytes: center, distance to max, distance to min."""
    if len(data) < 9 or data[:3] == b"\xff\xff\xff":
        return DEFAULT_CAL
    cal = unpack12(data[0:3]), unpack12(data[3:6]), unpack12(data[6:9])
    if 0 in cal[0] + cal[1] + cal[2]:
        return DEFAULT_CAL
    return cal


def stick(raw, cal, deadzone=0.08):
    center, high, low = cal
    out = []
    for value, c, hi, lo in zip(raw, center, high, low):
        d = value - c
        out.append(max(-1.0, min(1.0, d / (hi if d >= 0 else lo))))
    if (out[0] ** 2 + out[1] ** 2) ** 0.5 < deadzone:
        return 0.0, 0.0
    return out[0], out[1]


class State:
    def __init__(self):
        self.buttons = set()
        self.lt = self.rt = 0
        self.ls = self.rs = (0.0, 0.0)


def translate(parts, sideways, by_label):
    """parts: {product_id: (button_bits, left_stick, right_stick)}."""
    out = State()
    face = FACE_BY_LABEL if by_label else FACE_BY_POSITION
    for pid, (bits, ls, rs) in parts.items():
        pressed = {name for name, mask in BUTTONS.items() if bits & mask}
        if sideways and pid in SIDEWAYS:
            table = SIDEWAYS[pid]
            positions = {"bottom": "A", "right": "B", "left": "X", "top": "Y"}
            for key, value in table.items():
                if key in positions:
                    if value in pressed:
                        out.buttons.add(positions[key])
                elif key in pressed:
                    out.buttons.add(value)
            x, y = ls if pid == LEFT else rs
            out.ls = (-y, x) if pid == LEFT else (y, -x)
            continue
        mapping = {**COMMON, **face, **EXTRA_BUTTONS}
        out.buttons |= {mapping[n] for n in pressed if n in mapping}
        if "ZL" in pressed:
            out.lt = 255
        if "ZR" in pressed:
            out.rt = 255
        if pid in (LEFT, PRO):
            out.ls = ls
        if pid in (RIGHT, PRO):
            out.rs = rs
    return out


def rumble_packet(pid, seq, large, small):
    """large/small are the XInput motor values, 0-255."""
    value = (0x0E1 | (large * 800 // 255) << 10
             | 0x1E1 << 20 | (small * 800 // 255) << 30)
    block = bytes([0x50 | (seq & 0x0F)]) + value.to_bytes(5, "little") * 3
    return b"\x00" + block * (2 if pid == PRO else 1)


class VirtualPad:
    def __init__(self, sideways, app):
        import vgamepad as vg
        self.vg = vg
        self.pad = vg.VX360Gamepad()
        self.app = app
        self.sideways = sideways
        self.controllers = {}   # product_id -> Controller
        self.parts = {}         # product_id -> latest input
        self.motors = (0, 0)
        self.pad.register_notification(callback_function=self.on_rumble)

    def on_rumble(self, client, target, large_motor, small_motor, led_number, user_data):
        self.motors = (large_motor, small_motor)

    def update(self):
        s = translate(self.parts, self.sideways, self.app.by_label)
        names = {"UP": "DPAD_UP", "DOWN": "DPAD_DOWN", "LEFT": "DPAD_LEFT",
                 "RIGHT": "DPAD_RIGHT", "LB": "LEFT_SHOULDER",
                 "RB": "RIGHT_SHOULDER", "LS": "LEFT_THUMB", "RS": "RIGHT_THUMB"}
        self.pad.reset()
        for b in s.buttons:
            self.pad.press_button(getattr(self.vg.XUSB_BUTTON, "XUSB_GAMEPAD_" + names.get(b, b)))
        self.pad.left_trigger(value=s.lt)
        self.pad.right_trigger(value=s.rt)
        self.pad.left_joystick_float(*s.ls)
        self.pad.right_joystick_float(*s.rs)
        self.pad.update()

    def close(self):
        try:
            self.pad.unregister_notification()
            self.pad.reset()
            self.pad.update()
        finally:
            self.pad = None     # releasing the object unplugs the virtual pad


class Controller:
    def __init__(self, device, pid):
        self.device, self.pid = device, pid
        self.client = None
        self.reply = None
        self.step = "connecting"
        self.warning = None
        self.cal = [DEFAULT_CAL, DEFAULT_CAL]

    async def command(self, cmd, sub, data=b""):
        self.reply = asyncio.get_running_loop().create_future()
        packet = bytes([cmd, 0x91, 0x01, sub, 0x00, len(data), 0x00, 0x00]) + data
        await self.client.write_gatt_char(COMMAND_UUID, packet, response=False)
        answer = await asyncio.wait_for(self.reply, 3)
        if len(answer) < 8 or answer[0] != cmd or answer[1] != 0x01:
            raise RuntimeError(f"command {cmd:#x} failed: {bytes(answer).hex()}")
        return bytes(answer[8:])

    async def read_memory(self, address, length):
        data = await self.command(0x02, 0x04, bytes([length, 0x7E, 0, 0]) + address.to_bytes(4, "little"))
        return data[8:8 + length]

    def on_reply(self, _, data):
        if self.reply and not self.reply.done():
            self.reply.set_result(data)

    async def open_link(self, on_disconnect):
        """Ask for a fresh feature list; a stale Windows cache breaks setup."""
        from bleak import BleakClient
        error = None
        for services in ([SERVICE_UUID], [SERVICE_UUID], None):
            extra = {"services": services} if services else {}
            client = BleakClient(self.device, disconnected_callback=lambda cl: on_disconnect(self, cl),
                                 winrt={"use_cached_services": False}, **extra)
            self.client = client
            try:
                await client.connect(timeout=20)
                return
            except Exception as e:
                error = e
                try:
                    await client.disconnect()
                except Exception:
                    pass
                await asyncio.sleep(1)
        raise error

    async def connect(self, on_disconnect):
        await self.open_link(on_disconnect)
        await asyncio.sleep(1)
        self.step = "opening the reply channel"
        await self.client.start_notify(RESPONSE_UUID, self.on_reply)
        sticks = [(0x1FC042, 0x0130A8)]                 # (user, factory)
        if self.pid == PRO:
            sticks.append((0x1FC062, 0x0130E8))
        try:
            for i, (user, factory) in enumerate(sticks):
                data = await self.read_memory(user, 11)
                if data[:3] == b"\xff\xff\xff":
                    data = await self.read_memory(factory, 11)
                self.cal[i] = parse_calibration(data)
        except Exception as e:                          # not fatal: use defaults
            self.warning = f"no stick calibration ({e!r})"

    def decode(self, data):
        bits = int.from_bytes(data[4:8], "little")
        left_raw, right_raw = unpack12(data[10:13]), unpack12(data[13:16])
        if self.pid == LEFT:
            return bits, stick(left_raw, self.cal[0]), (0.0, 0.0)
        if self.pid == RIGHT:
            return bits, (0.0, 0.0), stick(right_raw, self.cal[0])
        return bits, stick(left_raw, self.cal[0]), stick(right_raw, self.cal[1])


class Bridge:
    def __init__(self, log):
        self.log = log
        self.by_label = False
        self.separate = False
        self.rumble = True
        self.pads = []
        self.seen = set()
        self.stopping = threading.Event()

    def pad_for(self, c):
        if c.pid != PRO and not self.separate:
            other = LEFT if c.pid == RIGHT else RIGHT
            for pad in self.pads:
                if not pad.sideways and set(pad.controllers) == {other}:
                    return pad
        pad = VirtualPad(self.separate and c.pid != PRO, self)
        self.pads.append(pad)
        return pad

    def drop(self, c, client=None):
        if client is not None and client is not c.client:
            return              # an abandoned connection attempt
        self.seen.discard(c.device.address)
        for pad in list(self.pads):
            if pad.controllers.get(c.pid) is c:
                del pad.controllers[c.pid]
                pad.parts.pop(c.pid, None)
                if pad.controllers:
                    pad.update()
                else:
                    pad.close()
                    self.pads.remove(pad)
                self.log(f"Disconnected: {NAMES[c.pid]}")

    async def add(self, c):
        self.log(f"Found {NAMES[c.pid]}, connecting...")
        try:
            await c.connect(self.drop)
            pad = self.pad_for(c)
            pad.controllers[c.pid] = c

            def on_input(_, data, c=c, pad=pad):
                if len(data) >= 16 and pad.pad is not None:
                    pad.parts[c.pid] = c.decode(data)
                    pad.update()

            c.step = "starting button input"
            await c.client.start_notify(INPUT_UUID, on_input)
            number = self.pads.index(pad) + 1
            try:
                await c.command(0x09, 0x07, bytes([(1 << min(number, 4)) - 1, 0, 0, 0]))
            except Exception as e:
                c.warning = f"player lights failed ({e!r})"
            if c.warning:
                self.log(f"Note: {c.warning}")
            self.log(f"Ready: {NAMES[c.pid]} is player {number}")
        except Exception as e:
            self.log(f"Could not set up {NAMES[c.pid]} while {c.step}: {e!r}. Hold SYNC to retry.")
            if c.client:
                await c.client.disconnect()
            self.drop(c)

    async def rumble_loop(self):
        seq, active = 0, set()
        while not self.stopping.is_set():
            for pad in list(self.pads):
                large, small = pad.motors if self.rumble else (0, 0)
                for c in list(pad.controllers.values()):
                    if large or small or c in active:
                        try:
                            await c.client.write_gatt_char(
                                RUMBLE_UUID[c.pid], rumble_packet(c.pid, seq, large, small), response=False)
                        except Exception:
                            pass
                        (active.add if large or small else active.discard)(c)
            seq += 1
            await asyncio.sleep(0.02)

    async def run(self):
        from bleak import BleakScanner
        found = asyncio.Queue()

        def on_advert(device, adv):
            data = adv.manufacturer_data.get(NINTENDO_BLE_COMPANY)
            if not data or len(data) < 7 or device.address in self.seen:
                return
            vid = int.from_bytes(data[3:5], "little")
            pid = int.from_bytes(data[5:7], "little")
            if vid == NINTENDO_VID and pid in NAMES:
                self.seen.add(device.address)
                found.put_nowait(Controller(device, pid))

        rumbler = asyncio.create_task(self.rumble_loop())
        try:
            self.log("Scanning. Hold the SYNC button on a controller until its lights sweep.")
            while not self.stopping.is_set():
                # Scanning is paused during setup: some adapters can't do both well.
                async with BleakScanner(on_advert):
                    while found.empty() and not self.stopping.is_set():
                        await asyncio.sleep(0.2)
                if not found.empty():
                    await self.add(found.get_nowait())
        finally:
            await rumbler
            for pad in list(self.pads):
                for c in list(pad.controllers.values()):
                    await c.client.disconnect()


APP = "Switch2Pad"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def settings_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")


def load_settings():
    try:
        with open(settings_path()) as f:
            return dict(json.load(f))
    except (OSError, ValueError, TypeError):
        return {}


def startup_command():
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{exe}" "{os.path.abspath(__file__)}" --background'


def starts_with_windows():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, APP)[0] == startup_command()
    except OSError:
        return False


def set_start_with_windows(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, APP, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(key, APP)
            except FileNotFoundError:
                pass


def tray_image():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 14, 62, 50), radius=16, fill=(40, 120, 220))
    d.ellipse((12, 24, 28, 40), fill="white")
    d.ellipse((38, 26, 50, 38), fill="white")
    return img


def main():
    import ctypes
    import tkinter as tk
    from tkinter import messagebox
    import pystray

    root = tk.Tk()
    root.withdraw()

    # Two copies would fight over the controllers.
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW(None, False, APP)
    if ctypes.get_last_error() == 183:          # already exists
        messagebox.showinfo(APP, "Switch2Pad is already running. Look for its icon by the clock.")
        return

    root.title(APP)
    root.geometry("520x360")
    messages, actions = queue.Queue(), queue.Queue()
    bridge = Bridge(messages.put)
    saved = load_settings()

    def option(text, attr, default=False):
        var = tk.BooleanVar(value=saved.get(attr, default))
        setattr(bridge, attr, var.get())

        def changed():
            setattr(bridge, attr, var.get())
            saved[attr] = var.get()
            try:
                with open(settings_path(), "w") as f:
                    json.dump(saved, f)
            except OSError as e:
                messages.put(f"Could not save settings: {e}")

        tk.Checkbutton(root, text=text, variable=var, command=changed).pack(anchor="w", padx=10)

    option("Match button letters (Nintendo A = Xbox A)", "by_label")
    option("Use each Joy-Con as its own sideways controller (set before connecting)", "separate")
    option("Rumble", "rumble", True)

    startup = tk.BooleanVar(value=starts_with_windows())

    def change_startup():
        try:
            set_start_with_windows(startup.get())
        except OSError as e:
            messages.put(f"Could not change startup setting: {e}")

    tk.Checkbutton(root, text="Start with Windows (hidden)", variable=startup,
                   command=change_startup).pack(anchor="w", padx=10)
    tk.Label(root, text="Closing this window keeps Switch2Pad running by the clock.").pack(anchor="w", padx=10)
    box = tk.Text(root, height=12, state="disabled", wrap="word")
    box.pack(fill="both", expand=True, padx=10, pady=10)

    def work():
        while not bridge.stopping.is_set():
            try:
                asyncio.run(bridge.run())
            except Exception as e:      # e.g. Bluetooth not on yet after sign-in
                messages.put(f"Problem: {e!r}. Check Bluetooth; trying again in 10 seconds.")
                bridge.seen.clear()
                bridge.stopping.wait(10)

    worker = threading.Thread(target=work, daemon=True)

    def show():
        root.deiconify()
        root.lift()
        root.focus_force()

    def quit_app():
        bridge.stopping.set()
        worker.join(timeout=8)
        icon.stop()
        root.destroy()

    # Tray clicks arrive on another thread, so hand them to the window's thread.
    icon = pystray.Icon(APP, tray_image(), APP, pystray.Menu(
        pystray.MenuItem("Open", lambda: actions.put(show), default=True),
        pystray.MenuItem("Quit", lambda: actions.put(quit_app))))

    def poll():
        while not messages.empty():
            box.config(state="normal")
            box.insert("end", messages.get() + "\n")
            if int(box.index("end-1c").split(".")[0]) > 500:
                box.delete("1.0", "100.0")
            box.see("end")
            box.config(state="disabled")
        while not actions.empty():
            action = actions.get()
            action()
            if action is quit_app:
                return
        root.after(100, poll)

    root.protocol("WM_DELETE_WINDOW", root.withdraw)
    icon.run_detached()
    worker.start()
    if "--background" not in sys.argv:
        show()
    poll()
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # There is no console window, so show errors in a popup.
        import traceback
        import tkinter.messagebox
        tkinter.messagebox.showerror("Switch2Pad crashed", traceback.format_exc())
