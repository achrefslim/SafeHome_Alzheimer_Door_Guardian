#!/bin/bash
# =====================================================================
# SafeHome Alzheimer - full installation on a NEW Raspberry Pi
# Run from the project folder:   bash install.sh
# =====================================================================
cd "$(dirname "$0")"
echo "=================================================="
echo " SafeHome Alzheimer - installation"
echo "=================================================="

echo; echo "[1/6] Updating the package list..."
sudo apt update

echo; echo "[2/6] Installing system packages..."
sudo apt install -y python3-opencv python3-numpy python3-gpiozero python3-lgpio \
    python3-smbus i2c-tools v4l-utils python3-requests python3-pip wget sqlite3
sudo apt install -y thonny || true

echo; echo "[3/6] Enabling I2C (MPU-9250) and SSH (WinSCP)..."
sudo raspi-config nonint do_i2c 0
sudo raspi-config nonint do_ssh 0
sudo usermod -aG gpio,i2c,video "$USER" || true

echo; echo "[4/6] Checking OpenCV (needs 4.8 or newer)..."
if python3 -c "import cv2,sys; v=tuple(map(int,cv2.__version__.split('.')[:2])); sys.exit(0 if v>=(4,8) else 1)"; then
    echo "OpenCV OK: $(python3 -c 'import cv2; print(cv2.__version__)')"
else
    echo "OpenCV too old -> installing OpenCV 4.10 with pip..."
    pip3 install --break-system-packages "opencv-python==4.10.0.84" \
        || pip3 install "opencv-python==4.10.0.84"
    echo "OpenCV now: $(python3 -c 'import cv2; print(cv2.__version__)')"
fi

echo; echo "[5/6] Downloading the AI models..."
wget -nc https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
wget -nc https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx
ls -lh *.onnx

echo; echo "[6/6] Creating folders..."
mkdir -p visages/famille visages/patient captures clips

echo
echo "=================================================="
echo " Installation finished."
echo " Check:  camera ->  ls /dev/video*"
echo " Then REBOOT once:   sudo reboot"
echo "=================================================="
