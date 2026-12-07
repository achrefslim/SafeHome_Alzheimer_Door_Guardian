"""
STEP 2 - Register a person (family member or patient)
------------------------------------------------------
1. Run the script, answer the questions in the Thonny Shell:
      - role : 1 = family, 2 = patient
      - name : e.g. ahmed
2. Look at the camera ALONE. The script takes 20 face samples automatically.
   Move your head slowly (left, right, up, down, smile...) for better results.
3. The samples are saved in:
      visages/famille/<name>.npy   or   visages/patient/<name>.npy
   + a small photo <name>.jpg

Running it again with the same name ADDS samples (improves recognition).
Needs in the same folder: common.py + the 2 .onnx models.
Press q to cancel.
"""

import os
import re
import time

import cv2
import numpy as np

from common import (Camera, FaceDetector, check_models, DETECTOR_MODEL,
                    RECOGNIZER_MODEL, FACES_DIR)

NB_SAMPLES = 20          # face samples per registration
DELAY = 0.4              # seconds between two samples
ROLES = {"1": "famille", "2": "patient"}


def ask_role_and_name():
    while True:
        r = input("Role ? 1 = family, 2 = patient : ").strip()
        if r in ROLES:
            role = ROLES[r]
            break
        print("Type 1 or 2")
    while True:
        name = input("Name (letters/numbers, no spaces) : ").strip().lower()
        name = re.sub(r"[^a-z0-9_]", "", name.replace(" ", "_"))
        if name:
            return role, name
        print("Invalid name")


def main():
    if not check_models(DETECTOR_MODEL, RECOGNIZER_MODEL):
        return

    role, name = ask_role_and_name()
    out_dir = os.path.join(FACES_DIR, role)
    os.makedirs(out_dir, exist_ok=True)
    npy_path = os.path.join(out_dir, f"{name}.npy")
    jpg_path = os.path.join(out_dir, f"{name}.jpg")

    cam = Camera()
    if not cam.opened:
        print("[ERROR] Camera not found")
        return
    detector = FaceDetector()
    recognizer = cv2.FaceRecognizerSF.create(RECOGNIZER_MODEL, "")

    print(f"\nRegistering '{name}' as {role.upper()}")
    print("Look at the camera alone and move your head slowly...")

    samples = []
    last = 0.0
    cancelled = False

    try:
        while len(samples) < NB_SAMPLES:
            ok, frame = cam.read()
            if not ok:
                time.sleep(0.01)
                continue

            h, w = frame.shape[:2]
            faces = detector.detect(frame)
            display = frame.copy()

            if faces is None:
                msg, color = "No face", (0, 0, 255)
            elif len(faces) > 1:
                msg, color = "ONE person only please", (0, 0, 255)
            else:
                f = faces[0]
                x, y, fw, fh = map(int, f[:4])
                cv2.rectangle(display, (x, y), (x + fw, y + fh), (0, 255, 0), 2)
                msg, color = "Move your head slowly...", (0, 255, 0)
                now = time.time()
                if now - last >= DELAY:
                    crop = recognizer.alignCrop(frame, f)
                    samples.append(recognizer.feature(crop).flatten())
                    last = now
                    if len(samples) == 1:
                        cv2.imwrite(jpg_path, crop)

            done = int(w * len(samples) / NB_SAMPLES)
            cv2.rectangle(display, (0, h - 20), (done, h), (0, 255, 0), -1)
            cv2.putText(display, f"{name} ({role})  {len(samples)}/{NB_SAMPLES}",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 0), 2)
            cv2.putText(display, msg, (10, 60), cv2.FONT_HERSHEY_SIMPLEX,
                        0.7, color, 2)
            cv2.imshow("Step 2 - Registration (q = cancel)", display)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                cancelled = True
                break
    finally:
        cam.release()
        cv2.destroyAllWindows()

    if cancelled or not samples:
        print("Registration cancelled, nothing saved.")
        return

    new = np.array(samples, dtype=np.float32)
    if os.path.exists(npy_path):
        new = np.concatenate([np.load(npy_path), new])
        print(f"Existing samples found: added {len(samples)} (total {len(new)})")
    np.save(npy_path, new)
    print(f"[SAVED] {npy_path}  ({len(new)} samples)")


if __name__ == "__main__":
    main()
