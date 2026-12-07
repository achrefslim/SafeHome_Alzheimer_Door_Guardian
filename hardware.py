"""
hardware.py - sensors and actuators of SafeHome Alzheimer
==========================================================
RealHardware : the real GPIO (Raspberry Pi)
SimHardware  : same functions, sensors simulated with the keyboard

Both offer the same functions, so main.py does not care which one is used.
"""

import math
import threading
import time

import config as C


# =====================================================================
# MPU-9250 / MPU-6500 : detects shaking or forcing of the door
# =====================================================================
class MPUShake:
    def __init__(self, address=C.MPU_ADDRESS):
        self.available = False
        self.last_shake = 0.0
        self.level_g = 0.0
        self.level_dps = 0.0
        self.addr = address
        try:
            try:
                from smbus2 import SMBus
            except ImportError:
                from smbus import SMBus
            self.bus = SMBus(1)
            self.bus.write_byte_data(self.addr, 0x6B, 0x00)   # wake up
            time.sleep(0.1)
            self.bus.write_byte_data(self.addr, 0x1C, 0x00)   # +-2 g
            self.bus.write_byte_data(self.addr, 0x1B, 0x00)   # +-250 deg/s
            self.baseline = self._calibrate()
            self.available = True
            threading.Thread(target=self._loop, daemon=True).start()
            print("[MPU] ready (keep the door still during start-up)")
        except Exception as e:
            print("[MPU] not available:", e)

    @staticmethod
    def _signed(h, l):
        v = (h << 8) | l
        return v - 65536 if v > 32767 else v

    def _read(self):
        d = self.bus.read_i2c_block_data(self.addr, 0x3B, 14)
        a = tuple(self._signed(d[i], d[i + 1]) / 16384.0 for i in (0, 2, 4))
        g = tuple(self._signed(d[i], d[i + 1]) / 131.0 for i in (8, 10, 12))
        return a, g

    def _calibrate(self, n=50):
        sx = sy = sz = 0.0
        for _ in range(n):
            (ax, ay, az), _ = self._read()
            sx, sy, sz = sx + ax, sy + ay, sz + az
            time.sleep(0.01)
        return [sx / n, sy / n, sz / n]

    def _loop(self):
        while True:
            try:
                a, g = self._read()
            except OSError:
                time.sleep(0.2)
                continue
            da = math.dist(a, self.baseline)
            dg = math.sqrt(sum(x * x for x in g))
            self.level_g, self.level_dps = da, dg
            if da > C.SHAKE_THRESHOLD_G or dg > C.SHAKE_GYRO_DPS:
                self.last_shake = time.time()
            else:
                # slowly follow small changes (temperature drift, door angle)
                self.baseline = [0.99 * b + 0.01 * x for b, x in zip(self.baseline, a)]
            time.sleep(0.02)

    def shaking(self, within=1.0):
        return self.available and time.time() - self.last_shake < within


# =====================================================================
# REAL HARDWARE
# =====================================================================
class RealHardware:
    simulated = False

    def __init__(self):
        from gpiozero import AngularServo, Button, Buzzer, DigitalInputDevice

        self.door = Button(C.PIN_DOOR, pull_up=True, bounce_time=0.05)
        self.ir = DigitalInputDevice(C.PIN_IR, pull_up=True, bounce_time=0.02)
        self.buzzer = Buzzer(C.PIN_BUZZER)
        self.servo = AngularServo(C.PIN_SERVO, min_angle=0, max_angle=180,
                                  min_pulse_width=0.0005, max_pulse_width=0.0025)
        self.medbox = (Button(C.PIN_MEDBOX, pull_up=True, bounce_time=0.05)
                       if C.MEDBOX_ENABLED else None)
        self.button = (Button(C.PIN_BUTTON, pull_up=True, bounce_time=0.1)
                       if C.BUTTON_ENABLED else None)
        self.mpu = MPUShake() if C.MPU_ENABLED else None
        self.locked = None
        self._servo_lock = threading.Lock()
        print("[HARDWARE] real GPIO ready")

    # ---------------- sensors ----------------
    def door_open(self):
        closed = self.door.is_pressed          # magnet near = contact closed
        if C.DOOR_SENSOR_NC:
            closed = not closed
        return not closed

    def medbox_open(self):
        if self.medbox is None:
            return False
        closed = self.medbox.is_pressed
        if C.MEDBOX_SENSOR_NC:
            closed = not closed
        return not closed

    def ir_detected(self):
        return self.ir.is_active               # FC-51: LOW = obstacle

    def button_pressed(self):
        return self.button is not None and self.button.is_pressed

    def shaking(self):
        return self.mpu is not None and self.mpu.shaking()

    def mpu_status(self):
        if self.mpu is None or not self.mpu.available:
            return "off"
        return "SHAKE" if self.mpu.shaking() else "ok"

    def medbox_status(self):
        if self.medbox is None:
            return "-"
        return "OPEN" if self.medbox_open() else "closed"

    # ---------------- lock ----------------
    def set_lock(self, locked):
        self.locked = locked
        angle = C.LOCK_ANGLE if locked else C.UNLOCK_ANGLE

        def move():
            with self._servo_lock:
                self.servo.angle = angle
                time.sleep(0.6)
                self.servo.detach()            # no jitter, no noise
        threading.Thread(target=move, daemon=True).start()

    # ---------------- buzzer ----------------
    def chime(self):           # soft: patient near the door
        self.buzzer.beep(on_time=0.08, off_time=0.15, n=2, background=True)

    def confirm(self):         # short: access granted
        self.buzzer.beep(on_time=0.05, off_time=0.05, n=1, background=True)

    def reminder(self):        # medication reminder
        self.buzzer.beep(on_time=0.3, off_time=0.3, n=3, background=True)

    def alarm_on(self):        # loud: door forced
        self.buzzer.beep(on_time=0.15, off_time=0.15, background=True)

    def alarm_off(self):
        self.buzzer.off()

    def handle_key(self, key):
        return False

    def close(self):
        self.buzzer.off()
        try:
            self.servo.detach()
        except Exception:
            pass


# =====================================================================
# SIMULATED HARDWARE (keyboard)
# =====================================================================
class SimHardware:
    simulated = True
    KEYS_HELP = "d=door  i=IR  b=pill box  k=shake  e=button"

    def __init__(self):
        self._door = False
        self._ir = False
        self._medbox = False
        self._shake_until = 0.0
        self._button_until = 0.0
        self.locked = None
        print("[SIMULATION] keys in the video window:", self.KEYS_HELP)

    def door_open(self):
        return self._door

    def medbox_open(self):
        return self._medbox

    def ir_detected(self):
        return self._ir

    def button_pressed(self):
        return time.time() < self._button_until

    def shaking(self):
        return time.time() < self._shake_until

    def mpu_status(self):
        return "SHAKE" if self.shaking() else "sim"

    def medbox_status(self):
        return "OPEN" if self._medbox else "closed"

    def set_lock(self, locked):
        self.locked = locked
        print("[SERVO]", "LOCKED" if locked else "UNLOCKED")

    def chime(self):
        print("[BUZZER] soft chime")

    def confirm(self):
        print("[BUZZER] beep")

    def reminder(self):
        print("[BUZZER] medication reminder")

    def alarm_on(self):
        print("[BUZZER] ALARM ON")

    def alarm_off(self):
        print("[BUZZER] off")

    def handle_key(self, key):
        if key == ord('d'):
            self._door = not self._door
            print("[SIM] door", "OPEN" if self._door else "closed")
        elif key == ord('i'):
            self._ir = not self._ir
            print("[SIM] IR", "obstacle" if self._ir else "clear")
        elif key == ord('b'):
            self._medbox = not self._medbox
            print("[SIM] pill box", "OPEN" if self._medbox else "closed")
        elif key == ord('k'):
            self._shake_until = time.time() + 1.0
            print("[SIM] door shaken")
        elif key == ord('e'):
            self._button_until = time.time() + 0.5
            print("[SIM] emergency button pressed")
        else:
            return False
        return True

    def close(self):
        pass
