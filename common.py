"""
common.py - shared code for the SafeHome Alzheimer project
-----------------------------------------------------------
- Camera       : threaded USB camera (always gives the LATEST frame, no lag)
- FaceDetector : YuNet running on a reduced copy of the image (much faster)
- FaceDatabase : registered faces (family / patient) + identification (SFace)

Keep this file in the same folder as the other scripts.
"""

import glob
import os
import threading
import time

import cv2
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
DETECTOR_MODEL = os.path.join(BASE, "face_detection_yunet_2023mar.onnx")
RECOGNIZER_MODEL = os.path.join(BASE, "face_recognition_sface_2021dec.onnx")
FACES_DIR = os.path.join(BASE, "visages")

# ---------------- camera settings ----------------
CAM_INDEX = 0
CAM_WIDTH = 640      # try 1280 x 720 if the image looks too zoomed
CAM_HEIGHT = 480
DETECT_WIDTH = 320   # width used by the AI (smaller = faster, 320 is a good value)
# -------------------------------------------------


def check_models(*paths):
    ok = True
    for p in paths:
        if not os.path.exists(p):
            print("[ERROR] Model not found:", p)
            ok = False
    return ok


class Camera:
    """USB camera read in a background thread."""

    def __init__(self, index=CAM_INDEX, width=CAM_WIDTH, height=CAM_HEIGHT):
        self.cap = cv2.VideoCapture(index, cv2.CAP_V4L2)
        # MJPG = compressed format -> much higher FPS over USB than raw YUYV
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self.opened = self.cap.isOpened()
        self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.frame = None
        self.fps = 0.0
        self._lock = threading.Lock()
        self._running = self.opened

        if self.opened:
            fourcc = int(self.cap.get(cv2.CAP_PROP_FOURCC))
            fmt = "".join(chr((fourcc >> 8 * i) & 0xFF) for i in range(4))
            print(f"[CAMERA] {self.width}x{self.height}  format {fmt}")
            threading.Thread(target=self._loop, daemon=True).start()
            t0 = time.time()
            while self.frame is None and time.time() - t0 < 3:
                time.sleep(0.05)

    def _loop(self):
        count, t0 = 0, time.time()
        while self._running:
            ok, f = self.cap.read()
            if not ok:
                time.sleep(0.01)
                continue
            with self._lock:
                self.frame = f
            count += 1
            if time.time() - t0 >= 1.0:
                self.fps = count / (time.time() - t0)
                count, t0 = 0, time.time()

    def read(self):
        with self._lock:
            if self.frame is None:
                return False, None
            return True, self.frame.copy()

    def release(self):
        self._running = False
        time.sleep(0.1)
        self.cap.release()


class FaceDetector:
    """YuNet face detector working on a smaller copy of the frame."""

    def __init__(self, detect_width=DETECT_WIDTH, score=0.9):
        self.det = cv2.FaceDetectorYN.create(DETECTOR_MODEL, "", (320, 240),
                                             score, 0.3, 5000)
        self.detect_width = detect_width
        self.size = None

    def detect(self, frame):
        """Returns an array of faces in FULL-frame coordinates, or None."""
        h, w = frame.shape[:2]
        scale = w / self.detect_width if w > self.detect_width else 1.0
        if scale > 1.0:
            small = cv2.resize(frame, (int(w / scale), int(h / scale)))
        else:
            small = frame
        sh, sw = small.shape[:2]
        if self.size != (sw, sh):
            self.det.setInputSize((sw, sh))
            self.size = (sw, sh)
        _, faces = self.det.detect(small)
        if faces is None:
            return None
        faces = faces.copy()
        faces[:, :14] *= scale   # box (4) + 5 landmarks (10) back to full size
        return faces


class FaceDatabase:
    """Faces registered with 2_register_face.py, in visages/famille and visages/patient."""

    def __init__(self, threshold=0.45, top_k=3):
        self.threshold = threshold
        self.top_k = top_k
        self.people = []   # list of (name, role, normalized samples)

    def load(self):
        self.people = []
        for role in ("famille", "patient"):
            for path in sorted(glob.glob(os.path.join(FACES_DIR, role, "*.npy"))):
                name = os.path.splitext(os.path.basename(path))[0]
                feats = np.load(path).astype(np.float32)
                feats /= np.linalg.norm(feats, axis=1, keepdims=True)
                self.people.append((name, role, feats))
                print(f"  - {name:15s} {role:8s} {len(feats)} samples")
        return len(self.people)

    def count(self, role):
        return sum(1 for _, r, _ in self.people if r == role)

    def identify(self, feat):
        """Returns (name, role, score). role is 'famille', 'patient' or 'inconnu'."""
        f = feat.flatten().astype(np.float32)
        f /= np.linalg.norm(f)
        best = ("Inconnu", "inconnu", 0.0)
        for name, role, feats in self.people:
            scores = np.sort(feats @ f)[::-1]       # cosine similarities
            score = float(np.mean(scores[:self.top_k]))
            if score > best[2]:
                best = (name, role, score)
        if best[2] < self.threshold:
            return "Inconnu", "inconnu", best[2]
        return best
