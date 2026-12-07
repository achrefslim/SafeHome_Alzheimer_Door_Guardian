"""
STEP 1 - Face detection test (YuNet)
-------------------------------------
Shows the camera with a box around every detected face + 5 landmarks.
Top line: camera FPS (how fast the camera delivers images)
          AI FPS     (how fast the program analyses them)

Needs in the same folder: common.py + face_detection_yunet_2023mar.onnx
Press q in the video window to quit.
"""

import time
import cv2
from common import Camera, FaceDetector, check_models, DETECTOR_MODEL


def main():
    if not check_models(DETECTOR_MODEL):
        return
    print("OpenCV version:", cv2.__version__)

    cam = Camera()
    if not cam.opened:
        print("[ERROR] Camera not found")
        return
    detector = FaceDetector()
    prev = time.time()

    try:
        while True:
            ok, frame = cam.read()
            if not ok:
                time.sleep(0.01)
                continue

            faces = detector.detect(frame)
            count = 0 if faces is None else len(faces)
            if faces is not None:
                for f in faces:
                    x, y, fw, fh = map(int, f[:4])
                    cv2.rectangle(frame, (x, y), (x + fw, y + fh), (0, 255, 0), 2)
                    cv2.putText(frame, f"{f[14]:.2f}", (x, max(y - 8, 15)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                    for i in range(5):
                        px, py = int(f[4 + 2 * i]), int(f[5 + 2 * i])
                        cv2.circle(frame, (px, py), 5, (0, 0, 255), -1)

            now = time.time()
            ai_fps = 1.0 / max(now - prev, 1e-3)
            prev = now
            cv2.rectangle(frame, (0, 0), (frame.shape[1], 40), (0, 0, 0), -1)
            cv2.putText(frame,
                        f"Faces: {count}   Camera {cam.fps:.0f} FPS   AI {ai_fps:.0f} FPS",
                        (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
            cv2.imshow("Step 1 - Face detection (q = quit)", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    finally:
        cam.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
