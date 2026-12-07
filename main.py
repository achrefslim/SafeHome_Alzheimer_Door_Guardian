"""
SafeHome Alzheimer - MAIN PROGRAM
==================================
Smart home safety system for a person with Alzheimer's disease.

- The camera recognizes faces: FAMILY / PATIENT / UNKNOWN (YuNet + SFace)
- Family member  -> the door unlocks (servo), then relocks after they pass
- Patient        -> the door stays LOCKED, soft chime, photo + video to the family
- Unknown        -> the door stays LOCKED, photo to the family
- Door forced    -> ALARM (siren) + photo + video
- Door shaken    -> alert (MPU-9250)
- Medication     -> reminders + check that the pill box was opened
- Emergency      -> button / Telegram /open / key o always opens the door

Run:   python3 main.py          (real hardware)
       python3 main.py --sim    (sensors simulated with the keyboard)

Keys in the video window:
   q = quit   o = open (manual / emergency)   l = lock
   s = stop alarm   m = medication reminder test   c = camera to centre
   Simulation only: d = door  i = IR  b = pill box  k = shake  e = button
"""

import os
import queue
import sqlite3
import sys
import time
from collections import deque
from datetime import datetime

import cv2

import config as C
from common import (BASE, DETECTOR_MODEL, RECOGNIZER_MODEL, Camera,
                    FaceDatabase, FaceDetector, check_models)
from hardware import RealHardware, SimHardware
from telegram_bot import TelegramBot

CAPTURES_DIR = os.path.join(BASE, "captures")
CLIPS_DIR = os.path.join(BASE, "clips")
DB_PATH = os.path.join(BASE, "safehome.db")
WINDOW = "SafeHome Alzheimer (q = quit)"

LOCKED, IDENTIFYING, UNLOCKED, ALARM = "LOCKED", "IDENTIFYING", "UNLOCKED", "ALARM"
STATE_COLORS = {LOCKED: (0, 200, 0), IDENTIFYING: (0, 200, 255),
                UNLOCKED: (255, 180, 0), ALARM: (0, 0, 255)}
ROLE_COLORS = {"famille": (0, 200, 0), "patient": (0, 165, 255),
               "inconnu": (0, 0, 255)}


def is_night():
    h = datetime.now().hour
    if C.NIGHT_START > C.NIGHT_END:
        return h >= C.NIGHT_START or h < C.NIGHT_END
    return C.NIGHT_START <= h < C.NIGHT_END


def now_hm():
    return datetime.now().strftime("%H:%M")


class NoCamera:
    """Used in simulation when no camera is plugged: a black image."""
    def __init__(self):
        import numpy as np
        self.img = np.zeros((480, 640, 3), np.uint8)
        cv2.putText(self.img, "NO CAMERA - simulation", (150, 250),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)

    def read(self):
        time.sleep(0.05)
        return True, self.img.copy()

    def release(self):
        pass


class SafeHome:
    def __init__(self, simulation):
        os.makedirs(CAPTURES_DIR, exist_ok=True)
        os.makedirs(CLIPS_DIR, exist_ok=True)

        # ---------- hardware ----------
        if simulation:
            self.hw = SimHardware()
        else:
            try:
                self.hw = RealHardware()
            except Exception as e:
                print("[HARDWARE] GPIO error:", e)
                print("[HARDWARE] -> switching to SIMULATION mode")
                self.hw = SimHardware()

        # ---------- camera rotation (stepper) ----------
        self.mount = None
        if C.STEPPER_ENABLED and not self.hw.simulated:
            try:
                from stepper import CameraMount
                self.mount = CameraMount(C.STEPPER_PINS, C.STEPPER_DELAY,
                                         C.CAMERA_MIN_ANGLE, C.CAMERA_MAX_ANGLE,
                                         C.STEPPER_REVERSE)
            except Exception as e:
                print("[CAMERA MOUNT] not available:", e)
        self.scanning = False
        self.scan_dir = 1

        # ---------- event log ----------
        self.db = sqlite3.connect(DB_PATH)
        self.db.execute("""CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT, type TEXT, detail TEXT, photo TEXT)""")
        self.db.commit()

        # ---------- Telegram ----------
        self.tg = TelegramBot(C.TELEGRAM_TOKEN, C.TELEGRAM_CHAT_ID)
        self.commands = queue.Queue()
        self.tg.start_listening(self.commands)

        # ---------- AI ----------
        self.detector = FaceDetector()
        self.recognizer = cv2.FaceRecognizerSF.create(RECOGNIZER_MODEL, "")
        self.faces = FaceDatabase(C.THRESHOLD, C.TOP_K)
        print("[AI] registered people:")
        if self.faces.load() == 0:
            print("[AI] WARNING: nobody registered, everyone will be UNKNOWN."
                  " Run 2_register_face.py first.")

        # ---------- state ----------
        self.state = LOCKED
        self.state_since = time.time()
        self.history = deque(maxlen=C.CONFIRMATION)
        self.last_event = {}
        self.patient_attempts = deque()
        self.last_patient_seen = 0.0
        self.last_face_seen = 0.0
        self.alarm_sounding = False

        self.door_was_open = self.hw.door_open()
        self.door_open_since = time.time() if self.door_was_open else None
        self.door_closed_since = None
        self.door_warned = False
        self.door_opened_during_unlock = False

        self.medbox_was_open = self.hw.medbox_open()
        self.med_pending = None
        self.med_window = 0
        self.med_label = ""
        self.med_last_beep = 0.0
        self.med_triggered = set()

        self.last_button = 0.0
        self.recording = None
        self.last_frame = None
        self.fps = 10.0
        self.banner = ""
        self.banner_until = 0.0

        self.hw.set_lock(True)

    # =================================================================
    # helpers
    # =================================================================
    def log(self, kind, detail, photo=""):
        date = datetime.now().isoformat(sep=" ", timespec="seconds")
        self.db.execute("INSERT INTO events(date,type,detail,photo) VALUES(?,?,?,?)",
                        (date, kind, detail, photo))
        self.db.commit()
        print(f"[{date[11:]}] {kind:12s} {detail}")

    def show(self, text, seconds=4):
        self.banner, self.banner_until = text, time.time() + seconds

    def save_photo(self, frame, tag):
        if frame is None:
            return ""
        path = os.path.join(CAPTURES_DIR, f"{datetime.now():%Y%m%d_%H%M%S}_{tag}.jpg")
        cv2.imwrite(path, frame)
        return path

    def cooldown_ok(self, key, seconds=None):
        seconds = C.EVENT_COOLDOWN if seconds is None else seconds
        now = time.time()
        if now - self.last_event.get(key, 0) < seconds:
            return False
        self.last_event[key] = now
        return True

    def set_state(self, state):
        if state != self.state:
            self.state = state
            self.state_since = time.time()

    # =================================================================
    # door actions
    # =================================================================
    def unlock(self, reason, frame, notify=True):
        self.hw.alarm_off()
        self.alarm_sounding = False
        self.hw.set_lock(False)
        self.hw.confirm()
        self.set_state(UNLOCKED)
        self.door_opened_during_unlock = self.hw.door_open()
        self.door_closed_since = None
        self.history.clear()
        path = self.save_photo(frame, "access")
        self.log("UNLOCK", reason, path)
        self.show("DOOR UNLOCKED: " + reason)
        if notify:
            self.tg.send_photo(path, "🔓 " + reason)

    def lock(self, reason):
        self.hw.set_lock(True)
        self.set_state(LOCKED)
        self.history.clear()
        self.log("LOCK", reason)
        self.show("DOOR LOCKED")

    def manual_unlock(self, reason):
        self.unlock(reason, self.last_frame, notify=True)

    def trigger_alarm(self, reason, frame):
        if self.state == ALARM:
            return
        self.set_state(ALARM)
        self.alarm_sounding = True
        self.hw.alarm_on()
        path = self.save_photo(frame, "alarm")
        self.log("ALARM", reason, path)
        self.show("ALARM: " + reason, 10)
        self.tg.send_photo(path, f"🚨 ALARM: {reason}\nSend /stop to silence the siren.")
        self.start_clip("🎥 Video of the alarm")

    def stop_alarm(self, who):
        if self.state != ALARM:
            return
        self.hw.alarm_off()
        self.alarm_sounding = False
        self.log("ALARM_STOP", f"Alarm stopped ({who})")
        if not self.hw.door_open():
            self.lock("Back to normal after the alarm")

    # =================================================================
    # face events
    # =================================================================
    def start_identifying(self):
        if self.state == LOCKED:
            self.set_state(IDENTIFYING)
            self.history.clear()

    def on_confirmed(self, name, role, score, frame):
        if role == "famille":
            if self.state in (LOCKED, IDENTIFYING):
                self.unlock(f"{name} (family) recognized, score {score:.2f}",
                            frame, notify=C.NOTIFY_FAMILY_ACCESS)
        elif role == "patient":
            self.on_patient(name, score, frame)
        else:
            if self.state in (LOCKED, IDENTIFYING):
                self.set_state(LOCKED)
                if self.cooldown_ok("unknown"):
                    path = self.save_photo(frame, "unknown")
                    self.log("UNKNOWN", f"Unknown person at the door (score {score:.2f})", path)
                    self.show("UNKNOWN PERSON - door stays locked")
                    self.tg.send_photo(path, "❓ Unknown person at the door.\n"
                                       "The door stays LOCKED. Send /open to let them in.")

    def on_patient(self, name, score, frame):
        now = time.time()
        self.last_patient_seen = now

        # patient near the door while it is unlocked (e.g. a family member just came in)
        if self.state == UNLOCKED:
            if self.hw.door_open():
                if self.cooldown_ok("patient_open_door", 20):
                    self.hw.chime()
                    path = self.save_photo(frame, "patient_open_door")
                    self.log("PATIENT", f"{name} near the OPEN door", path)
                    self.tg.send_photo(path, f"🚨 URGENT: {name} (patient) is near the "
                                       "OPEN door! Please check now.")
                    self.start_clip(f"🎥 {name} near the open door")
            else:
                self.lock(f"{name} (patient) approached the unlocked door - relocked")
                self.tg.send(f"🔒 The door was relocked because {name} (patient) approached it.")
            return

        if self.state not in (LOCKED, IDENTIFYING):
            return
        self.set_state(LOCKED)
        if not self.cooldown_ok("patient"):
            return

        self.hw.chime()
        self.patient_attempts.append(now)
        while self.patient_attempts and now - self.patient_attempts[0] > C.PATIENT_ATTEMPTS_WINDOW:
            self.patient_attempts.popleft()
        n = len(self.patient_attempts)

        text = f"👵 {name} (patient) is at the door and may be trying to go out.\nThe door stays LOCKED."
        if is_night():
            text = "🌙 NIGHT ALERT\n" + text
        if n >= C.PATIENT_ATTEMPTS_URGENT:
            text = (f"🚨 URGENT: {n} attempts in the last "
                    f"{C.PATIENT_ATTEMPTS_WINDOW // 60} min!\n" + text)
        path = self.save_photo(frame, "patient")
        self.log("PATIENT", f"{name} at the door (attempt {n}, score {score:.2f})", path)
        self.show(f"PATIENT {name} - door stays locked (attempt {n})")
        self.tg.send_photo(path, text)
        self.start_clip(f"🎥 Video of {name} at the door")

    # =================================================================
    # update functions (called every frame)
    # =================================================================
    def update_sensors(self, frame):
        now = time.time()
        hw = self.hw

        # ---- door sensor ----
        door_open = hw.door_open()
        if door_open and not self.door_was_open:
            self.door_open_since, self.door_closed_since, self.door_warned = now, None, False
            if self.state == UNLOCKED:
                self.door_opened_during_unlock = True
                self.log("DOOR", "Door opened (authorized)")
            elif self.state != ALARM:
                self.trigger_alarm("Door opened while LOCKED (forced?)", frame)
        elif not door_open and self.door_was_open:
            self.door_open_since, self.door_closed_since = None, now
            self.log("DOOR", "Door closed")
        self.door_was_open = door_open

        if (door_open and self.door_open_since and not self.door_warned
                and now - self.door_open_since > C.DOOR_OPEN_WARNING):
            self.door_warned = True
            self.log("DOOR", "Door left open")
            self.tg.send_photo(self.save_photo(frame, "door_open"),
                               f"⚠️ The door has been open for more than {C.DOOR_OPEN_WARNING} s.")

        # ---- emergency / exit button ----
        if hw.button_pressed() and now - self.last_button > 2:
            self.last_button = now
            self.manual_unlock("Emergency button pressed (manual opening)")

        # ---- MPU: door shaken / forced ----
        if hw.shaking() and self.state in (LOCKED, IDENTIFYING):
            if self.cooldown_ok("shake", 20):
                patient_recent = now - self.last_patient_seen < 120
                text = "🚪 Someone is shaking / forcing the door."
                if patient_recent:
                    text += "\nIt is probably the PATIENT insisting to go out."
                path = self.save_photo(frame, "shake")
                self.log("SHAKE", "Door shaken" + (" (patient)" if patient_recent else ""), path)
                self.show("DOOR SHAKEN")
                self.hw.chime()
                self.tg.send_photo(path, text)

        # ---- medication box ----
        med_open = hw.medbox_open()
        if C.MEDBOX_ENABLED and med_open and not self.medbox_was_open:
            if self.med_pending:
                self.med_pending = None
                self.log("MEDICATION", f"Medication taken ({self.med_label})")
                self.show("MEDICATION TAKEN")
                self.tg.send(f"💊✅ Medication box opened at {now_hm()}: medication taken.")
            else:
                self.log("MEDICATION", "Pill box opened (no reminder pending)")
                self.tg.send(f"💊 Pill box opened at {now_hm()}.")
        self.medbox_was_open = med_open

        # ---- IR: someone approaches the door ----
        if hw.ir_detected() and self.state == LOCKED:
            self.start_identifying()

    def update_vision(self, display, frame):
        faces = self.detector.detect(frame)
        if faces is None:
            if self.state != IDENTIFYING:
                self.history.clear()
            return

        now = time.time()
        self.last_face_seen = now
        faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)

        # other faces: just a white box
        for f in faces[1:]:
            x, y, w, h = map(int, f[:4])
            cv2.rectangle(display, (x, y), (x + w, y + h), (200, 200, 200), 1)

        # main face (closest to the door): identify it
        f = faces[0]
        feat = self.recognizer.feature(self.recognizer.alignCrop(frame, f))
        name, role, score = self.faces.identify(feat)
        x, y, w, h = map(int, f[:4])
        color = ROLE_COLORS[role]
        cv2.rectangle(display, (x, y), (x + w, y + h), color, 2)
        cv2.putText(display, f"{name} [{role}] {score:.2f}", (x, max(y - 8, 50)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        self.track(x + w / 2, frame.shape[1])

        if self.state == LOCKED:
            self.start_identifying()
        self.history.append((name, role))
        if len(self.history) == C.CONFIRMATION and len(set(self.history)) == 1:
            self.history.clear()
            self.on_confirmed(name, role, score, frame)

    # =================================================================
    # camera rotation: follow the face, scan when nobody is there
    # =================================================================
    def track(self, face_cx, width):
        if not self.mount:
            return
        if self.scanning:                    # a face appeared: stop scanning here
            self.scanning = False
            self.mount.stop()
            return
        offset = (face_cx - width / 2) / width          # -0.5 (left) .. +0.5 (right)
        if abs(offset) < C.TRACK_DEADZONE or not self.mount.idle():
            return
        self.mount.set_target(self.mount.angle + offset * C.CAMERA_FOV_DEG * 0.8)

    def update_camera_mount(self):
        if not self.mount:
            return
        if time.time() - self.last_face_seen < C.IDLE_BEFORE_SCAN:
            return
        if not self.mount.idle():
            return
        if C.SCAN_WHEN_IDLE:
            self.scanning = True
            self.scan_dir = -self.scan_dir
            self.mount.set_target(self.scan_dir * C.SCAN_ANGLE)
        elif abs(self.mount.angle) > 1:
            self.mount.set_target(0)

    def update_timers(self, frame):
        now = time.time()
        d = now - self.state_since

        if self.state == IDENTIFYING and d > C.IDENTIFY_TIMEOUT:
            if self.last_face_seen >= self.state_since or self.hw.ir_detected():
                if self.cooldown_ok("unidentified", 60):
                    path = self.save_photo(frame, "unidentified")
                    self.log("UNIDENTIFIED", "Someone at the door, face not identified", path)
                    self.tg.send_photo(path, "👤 Someone is at the door but the face could "
                                       "not be identified (hidden or unclear).\n"
                                       "The door stays LOCKED.")
            self.set_state(LOCKED)
            self.history.clear()

        elif self.state == UNLOCKED:
            if self.hw.door_open():
                pass
            elif (self.door_opened_during_unlock and self.door_closed_since
                  and now - self.door_closed_since > C.RELOCK_DELAY):
                self.lock("Door closed again - relocked")
            elif not self.door_opened_during_unlock and d > C.UNLOCK_TIME:
                self.lock("Nobody opened the door - relocked")

        elif self.state == ALARM:
            if self.alarm_sounding and d > C.ALARM_DURATION:
                self.hw.alarm_off()
                self.alarm_sounding = False
                self.log("ALARM_STOP", "Siren stopped automatically")
            if not self.alarm_sounding and not self.hw.door_open():
                self.lock("Door closed after the alarm")

        # ---- medication schedule ----
        hm = now_hm()
        key = datetime.now().strftime("%Y-%m-%d ") + hm
        if hm in C.MED_TIMES and key not in self.med_triggered:
            self.med_triggered.add(key)
            self.start_med_reminder(hm, C.MED_WINDOW_MIN * 60)

        if self.med_pending:
            elapsed = now - self.med_pending
            if elapsed > self.med_window:
                self.med_pending = None
                self.log("MEDICATION", f"Medication NOT taken ({self.med_label})")
                self.show("MEDICATION NOT TAKEN")
                self.tg.send(f"⚠️💊 Medication of {self.med_label} NOT taken: "
                             "the pill box was not opened. Please check.")
            elif now - self.med_last_beep > 60:
                self.med_last_beep = now
                self.hw.reminder()

    def start_med_reminder(self, label, window_s):
        if not C.MEDBOX_ENABLED:
            return
        self.med_pending = time.time()
        self.med_window = window_s
        self.med_label = label
        self.med_last_beep = time.time()
        self.hw.reminder()
        self.log("MEDICATION", f"Reminder {label} (window {window_s // 60} min {window_s % 60} s)")
        self.show("MEDICATION TIME")
        self.tg.send(f"💊 Medication time ({label}). Waiting for the pill box to be opened...")

    # =================================================================
    # video clips
    # =================================================================
    def start_clip(self, caption):
        if self.recording or self.last_frame is None:
            return
        h, w = self.last_frame.shape[:2]
        path = os.path.join(CLIPS_DIR, f"{datetime.now():%Y%m%d_%H%M%S}.mp4")
        fps = max(5, min(15, round(self.fps)))
        writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
        if not writer.isOpened():
            print("[CLIP] cannot create video file")
            return
        self.recording = {"writer": writer, "end": time.time() + C.CLIP_SECONDS,
                          "path": path, "caption": caption}

    def update_recording(self, display):
        rec = self.recording
        if not rec:
            return
        rec["writer"].write(display)
        if time.time() >= rec["end"]:
            rec["writer"].release()
            self.recording = None
            self.log("CLIP", "Video saved", rec["path"])
            self.tg.send_video(rec["path"], rec["caption"])

    # =================================================================
    # commands (Telegram + keyboard)
    # =================================================================
    def handle_command(self, cmd):
        if cmd == "status":
            self.tg.send(self.status_text())
        elif cmd == "photo":
            self.tg.send_photo(self.save_photo(self.last_frame, "photo"),
                               f"📷 Live photo {now_hm()}")
        elif cmd == "open":
            self.manual_unlock("Door opened remotely from Telegram")
        elif cmd == "lock":
            if self.hw.door_open():
                self.tg.send("❌ Cannot lock: the door is open.")
            else:
                self.lock("Locked remotely from Telegram")
                self.tg.send("🔒 Door locked.")
        elif cmd == "stop":
            self.stop_alarm("Telegram")
            self.tg.send("🔕 Alarm stopped.")
        elif cmd == "medtest":
            self.start_med_reminder("TEST", C.MED_TEST_WINDOW_S)
        elif cmd == "history":
            rows = self.db.execute("SELECT date, type, detail FROM events "
                                   "ORDER BY id DESC LIMIT 10").fetchall()
            lines = [f"{d[11:16]} {t}: {x}" for d, t, x in reversed(rows)]
            self.tg.send("📜 Last events:\n" + "\n".join(lines))
        elif cmd == "help":
            self.tg.send("Commands:\n/status  system state\n/photo  live photo\n"
                         "/open  unlock the door\n/lock  lock the door\n"
                         "/stop  stop the alarm\n/medtest  test medication reminder\n"
                         "/history  last events")

    def status_text(self):
        now = time.time()
        attempts = sum(1 for t in self.patient_attempts
                       if now - t < C.PATIENT_ATTEMPTS_WINDOW)
        return ("📊 SafeHome status\n"
                f"State: {self.state}\n"
                f"Lock: {'LOCKED' if self.hw.locked else 'UNLOCKED'}\n"
                f"Door: {'OPEN' if self.hw.door_open() else 'closed'}\n"
                f"Pill box: {self.hw.medbox_status()}"
                f"{' (reminder pending)' if self.med_pending else ''}\n"
                f"Patient attempts (last {C.PATIENT_ATTEMPTS_WINDOW // 60} min): {attempts}\n"
                f"Registered: {self.faces.count('famille')} family, "
                f"{self.faces.count('patient')} patient")

    # =================================================================
    # display
    # =================================================================
    def draw_status(self, img):
        h, w = img.shape[:2]
        cv2.rectangle(img, (0, 0), (w, 46), (0, 0, 0), -1)
        cv2.putText(img, f"SafeHome | {self.state}", (8, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, STATE_COLORS[self.state], 2)
        right = datetime.now().strftime("%H:%M:%S")
        if self.hw.simulated:
            right = "SIM  " + right
        cv2.putText(img, right, (w - 150, 20), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, (0, 255, 255), 1)
        if self.recording:
            cv2.circle(img, (w - 170, 15), 7, (0, 0, 255), -1)
        info = (f"Door:{'OPEN' if self.hw.door_open() else 'closed'}  "
                f"Lock:{'ON' if self.hw.locked else 'OFF'}  "
                f"IR:{'YES' if self.hw.ir_detected() else '-'}  "
                f"Pills:{self.hw.medbox_status()}  MPU:{self.hw.mpu_status()}  ")
        if self.mount:
            info += f"Cam:{self.mount.angle:+.0f}  "
        info += f"{self.fps:.0f}FPS"
        cv2.putText(img, info, (8, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                    (255, 255, 255), 1)
        if time.time() < self.banner_until:
            cv2.rectangle(img, (0, h - 34), (w, h), (0, 0, 0), -1)
            cv2.putText(img, self.banner[:60], (8, h - 10), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, STATE_COLORS[self.state], 2)

    # =================================================================
    # main loop
    # =================================================================
    def run(self):
        cam = Camera()
        if not cam.opened:
            if not self.hw.simulated:
                print("[ERROR] Camera not found")
                return
            print("[SIMULATION] No camera: using a black image (no face recognition)")
            cam = NoCamera()

        self.log("START", "System started (" + ("simulation" if self.hw.simulated else "real") + ")")
        self.tg.send("🏠 SafeHome Alzheimer started. Door LOCKED.\nSend /help for commands.")
        print("\nKeys: q=quit  o=open  l=lock  s=stop alarm  m=medication test  c=camera centre")
        if self.hw.simulated:
            print("      " + SimHardware.KEYS_HELP)
        if self.hw.door_open():
            print("[WARNING] The door sensor says OPEN: close the door (magnet near).")

        prev = time.time()
        try:
            while True:
                ok, frame = cam.read()
                if not ok:
                    time.sleep(0.01)
                    continue
                self.last_frame = frame
                display = frame.copy()

                while not self.commands.empty():
                    self.handle_command(self.commands.get())

                self.update_sensors(frame)
                self.update_vision(display, frame)
                self.update_timers(frame)
                self.update_camera_mount()

                now = time.time()
                self.fps = 0.9 * self.fps + 0.1 / max(now - prev, 1e-3)
                prev = now
                self.draw_status(display)
                self.update_recording(display)
                cv2.imshow(WINDOW, display)

                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                elif key == ord('o'):
                    self.manual_unlock("Door opened manually (keyboard)")
                elif key == ord('l'):
                    if self.hw.door_open():
                        print("Cannot lock: the door is open")
                    else:
                        self.lock("Locked manually (keyboard)")
                elif key == ord('s'):
                    self.stop_alarm("keyboard")
                elif key == ord('m'):
                    self.start_med_reminder("TEST", C.MED_TEST_WINDOW_S)
                elif key == ord('c') and self.mount:
                    self.scanning = False
                    self.last_face_seen = time.time()   # pause scanning
                    self.mount.set_target(0)
                elif key != 255:
                    self.hw.handle_key(key)
        except KeyboardInterrupt:
            pass
        finally:
            if self.recording:
                self.recording["writer"].release()
            cam.release()
            cv2.destroyAllWindows()
            if self.mount:
                print("[CAMERA MOUNT] going back to 0...")
                self.mount.close()
            self.hw.alarm_off()
            self.hw.close()
            self.log("STOP", "System stopped")
            self.tg.send("⏹ SafeHome Alzheimer stopped.", wait=True)
            self.db.close()


if __name__ == "__main__":
    if not check_models(DETECTOR_MODEL, RECOGNIZER_MODEL):
        print("Run install.sh (or download the 2 .onnx models) first.")
        sys.exit(1)
    simulation = C.FORCE_SIMULATION or "--sim" in sys.argv
    SafeHome(simulation).run()
