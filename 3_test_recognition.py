"""
STEP 3 - Live recognition test: FAMILY / PATIENT / UNKNOWN
-----------------------------------------------------------
Colors:
    GREEN  = family member   (later: door opens)
    ORANGE = patient         (later: door stays locked + family notified)
    RED    = unknown         (later: door stays locked + photo sent)

A decision is "CONFIRMED" only when the same result appears on
CONFIRMATION consecutive frames (avoids mistakes on one bad frame).

Needs in the same folder: common.py + the 2 .onnx models + visages/
Press q to quit.
"""

import glob
import os
import time
from collections import deque

import cv2
import numpy as np

from common import (Camera, FaceDetector, check_models, DETECTOR_MODEL,
                    RECOGNIZER_MODEL, FACES_DIR)

THRESHOLD = 0.45     # cosine similarity needed to accept a match (tune 0.40-0.60)
TOP_K = 3            # average of the K best samples of a person
CONFIRMATION = 5     # consecutive identical results to confirm

COLORS = {"famille": (0, 200, 0), "patient": (0, 165, 255),
          "inconnu": (0, 0, 255)}
ACTIONS = {"famille": "-> would OPEN the door",
           "patient": "-> door stays LOCKED + notify family",
           "inconnu": "-> door stays LOCKED + send photo"}


def load_database():
    """Returns a list of (name, role, normalized_samples)."""
    people = []
    for role in ("famille", "patient"):
        for path in glob.glob(os.path.join(FACES_DIR, role, "*.npy")):
            name = os.path.splitext(os.path.basename(path))[0]
            feats = np.load(path).astype(np.float32)
            feats /= np.linalg.norm(feats, axis=1, keepdims=True)
            people.append((name, role, feats))
            print(f"  - {name:15s} {role:8s} {len(feats)} samples")
    return people


def identify(feat, people):
    """Returns (name, role, score)."""
    f = feat.flatten().astype(np.float32)
    f /= np.linalg.norm(f)
    best = ("Inconnu", "inconnu", 0.0)
    for name, role, feats in people:
        scores = np.sort(feats @ f)[::-1]          # cosine similarities
        score = float(np.mean(scores[:TOP_K]))
        if score > best[2]:
            best = (name, role, score)
    if best[2] < THRESHOLD:
        return "Inconnu", "inconnu", best[2]
    return best


def main():
    if not check_models(DETECTOR_MODEL, RECOGNIZER_MODEL):
        return

    print("Known people:")
    people = load_database()
    if not people:
        print("[ERROR] Nobody registered. Run 2_register_face.py first.")
        return

    cam = Camera()
    if not cam.opened:
        print("[ERROR] Camera not found")
        return
    detector = FaceDetector()
    recognizer = cv2.FaceRecognizerSF.create(RECOGNIZER_MODEL, "")

    history = deque(maxlen=CONFIRMATION)
    confirmed = None
    prev = time.time()

    try:
        while True:
            ok, frame = cam.read()
            if not ok:
                time.sleep(0.01)
                continue

            w = frame.shape[1]
            faces = detector.detect(frame)

            if faces is None:
                history.clear()
                confirmed = None
            else:
                # biggest face = person closest to the door
                faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
                for i, f in enumerate(faces):
                    feat = recognizer.feature(recognizer.alignCrop(frame, f))
                    name, role, score = identify(feat, people)
                    x, y, fw, fh = map(int, f[:4])
                    c = COLORS[role]
                    cv2.rectangle(frame, (x, y), (x + fw, y + fh), c, 2)
                    cv2.putText(frame, f"{name} [{role}] {score:.2f}",
                                (x, max(y - 8, 15)), cv2.FONT_HERSHEY_SIMPLEX,
                                0.6, c, 2)
                    if i == 0:
                        history.append((name, role))

                if len(history) == CONFIRMATION and len(set(history)) == 1:
                    if history[0] != confirmed:
                        confirmed = history[0]
                        n, r = confirmed
                        print(f"[{time.strftime('%H:%M:%S')}] CONFIRMED: "
                              f"{n} ({r}) {ACTIONS[r]}")

            now = time.time()
            ai_fps = 1.0 / max(now - prev, 1e-3)
            prev = now
            status = (f"CONFIRMED: {confirmed[0]} ({confirmed[1]})"
                      if confirmed else "...")
            cv2.rectangle(frame, (0, 0), (w, 40), (0, 0, 0), -1)
            cv2.putText(frame, f"{status}   AI {ai_fps:.0f} FPS", (10, 28),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                        COLORS[confirmed[1]] if confirmed else (255, 255, 255), 2)
            cv2.imshow("Step 3 - Recognition (q = quit)", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    finally:
        cam.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
