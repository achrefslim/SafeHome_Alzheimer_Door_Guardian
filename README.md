<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:2b0a3d,100:8e44ad&height=170&section=header&text=SafeHome&fontColor=ffffff&fontSize=52&desc=Raspberry%20Pi%20door%20guardian%20for%20Alzheimer%20patients&descAlignY=72&animation=fadeIn" width="100%"/>

![Raspberry Pi](https://img.shields.io/badge/Raspberry%20Pi%204-A22846?style=flat-square&logo=raspberrypi&logoColor=white) ![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) ![OpenCV](https://img.shields.io/badge/OpenCV-face%20recognition-5C3EE8?style=flat-square&logo=opencv&logoColor=white) ![Telegram](https://img.shields.io/badge/Telegram-alerts-26A5E4?style=flat-square&logo=telegram&logoColor=white) ![SQLite](https://img.shields.io/badge/SQLite-event%20log-003B57?style=flat-square&logo=sqlite&logoColor=white)

</div>

# SafeHome Alzheimer: complete guide

Smart home safety system for a person with Alzheimer's disease, built on a Raspberry Pi 4.

The camera watches the **exit door from inside the house** and recognizes who wants to go out:

| Who | What happens |
|---|---|
| **Family member** | Door unlocks (servo), then relocks automatically after they pass |
| **Patient** | Door stays **LOCKED**, soft chime, **photo + 10 s video** sent to the family on Telegram. 3 attempts in 10 min = **URGENT** alert. At night = **NIGHT ALERT** |
| **Unknown person** | Door stays locked, photo sent to the family (they can `/open` remotely) |
| **Face hidden** | Fail-safe: door stays locked, family notified |

Extra protections:
- **Door forced** (opened while locked) -> siren + photo + video
- **Door shaken** (MPU-9250) -> alert, "probably the patient insisting" if the patient was just seen
- **Patient approaches while the door is unlocked** -> door relocks immediately (or urgent alert if already open)
- **Door left open** more than 60 s -> warning
- **Medication**: reminders at fixed times, family notified if the pill box was (or was NOT) opened
- **Emergency / fire safety**: the button inside, the `o` key or Telegram `/open` ALWAYS open the door
- Every event is saved in a database (`safehome.db`) with photos and videos

---

## 1. Hardware list

| Component | Role |
|---|---|
| Raspberry Pi 4 + official power supply | brain |
| USB camera | face recognition |
| SG90 micro servo | door lock (bolt) |
| White magnetic sensor MC-38 (with its magnet) | door open / closed |
| Metal magnetic sensor + any magnet | medication box open / closed |
| IR obstacle sensor FC-51 (MH-Sensor-Series) | someone approaches the door |
| Active buzzer SFM-27 | chime, reminders, siren |
| MPU-9250 / MPU-6500 | door shaken / forced |
| Push button (optional) | emergency exit button |
| 28BYJ-48 stepper motor + ULN2003 driver | rotates the camera (scans the room, follows faces) |
| Female-female jumper wires | connections |

---

## 2. Project files

```
SafeHome Alzheimer/alzheimer/
  install.sh                  install everything on a new Raspberry Pi
  config.py                   ALL settings (pins, Telegram, times, thresholds)
  common.py                   camera + face detection + face database
  hardware.py                 sensors and actuators (real or simulated)
  telegram_bot.py             notifications and remote commands
  main.py                     THE MAIN PROGRAM
  1_test_face_detection.py    test: camera + face detection
  2_register_face.py          register family members and the patient
  3_test_recognition.py       test: recognition only
  4_test_hardware.py          test: every sensor one by one
  5_telegram_setup.py         get your Telegram chat id + test message
  face_detection_yunet_2023mar.onnx     AI model (downloaded by install.sh)
  face_recognition_sface_2021dec.onnx   AI model (downloaded by install.sh)
  visages/famille/  visages/patient/    registered faces
  captures/  clips/  safehome.db        photos, videos, event log
```

---

## 3. Wiring (Raspberry Pi switched OFF)

### GPIO header (looking at the Pi with the USB ports at the bottom)

```
                 3.3V [ 1][ 2] 5V
          SDA  GPIO2  [ 3][ 4] 5V
          SCL  GPIO3  [ 5][ 6] GND
                GPIO4 [ 7][ 8] GPIO14
                  GND [ 9][10] GPIO15
               GPIO17 [11][12] GPIO18
               GPIO27 [13][14] GND
               GPIO22 [15][16] GPIO23
                 3.3V [17][18] GPIO24
               GPIO10 [19][20] GND
                GPIO9 [21][22] GPIO25
               GPIO11 [23][24] GPIO8
                  GND [25][26] GPIO7
                        ...
                  GND [29..30] GND (pin 30)
                  GND      [34] GND
```
Pin 1 is the corner pin closest to the SD card. Odd numbers = inner row, even numbers = outer row (board edge).

### Step 1 - Servo SG90 (door lock)
| Servo wire | Pi pin |
|---|---|
| Brown (GND) | **Pin 6** (GND) |
| Red (+5V) | **Pin 2** (5V) |
| Orange (signal) | **Pin 12** (GPIO18) |

### Step 2 - Door sensor (white MC-38)
| Wire | Pi pin |
|---|---|
| Wire 1 | **Pin 11** (GPIO17) |
| Wire 2 | **Pin 9** (GND) |

No polarity. Fix the sensor on the door frame and the magnet on the door, facing each other (gap under 1.5 cm).

### Step 3 - IR sensor FC-51
| Module pin | Pi pin |
|---|---|
| VCC | **Pin 1** (3.3V) |
| GND | **Pin 20** (GND) |
| OUT | **Pin 13** (GPIO27) |

Use 3.3V, NOT 5V. Adjust the blue potentiometer so the obstacle LED is OFF when nobody is in front (about 10 to 20 cm range).

### Step 4 - Buzzer SFM-27
| Wire | Pi pin |
|---|---|
| Red (+) | **Pin 15** (GPIO22) |
| Black (-) | **Pin 14** (GND) |

Polarity matters.

### Step 5 - MPU-9250 (fixed on the door)
| Module pin | Pi pin |
|---|---|
| VCC | **Pin 17** (3.3V) |
| GND | **Pin 25** (GND) |
| SCL | **Pin 5** (GPIO3) |
| SDA | **Pin 3** (GPIO2) |

Other MPU pins: not connected. Keep the door still for 1 second when the program starts (calibration).

### Step 6 - Medication box sensor (metal sensor)
| Wire | Pi pin |
|---|---|
| Wire 1 | **Pin 16** (GPIO23) |
| Wire 2 | **Pin 30** (GND) |

Sensor on the box, a magnet on the lid. Not wired? Set `MEDBOX_ENABLED = False` in config.py.

### Step 7 - Emergency button (optional)
| Button leg | Pi pin |
|---|---|
| Leg 1 | **Pin 18** (GPIO24) |
| Leg 2 | **Pin 34** (GND) |

No button? Set `BUTTON_ENABLED = False` (the `o` key and `/open` still work).

### Step 8 - Stepper motor 28BYJ-48 + ULN2003 driver (camera rotation)
| Driver pin | Pi pin |
|---|---|
| IN1 | **Pin 29** (GPIO5) |
| IN2 | **Pin 31** (GPIO6) |
| IN3 | **Pin 33** (GPIO13) |
| IN4 | **Pin 35** (GPIO19) |
| + (5-12V) | **Pin 4** (5V) |
| - | **Pin 39** (GND) |

Motor plugged into the white connector of the driver, black jumper in place. Fix the camera on the motor shaft.
When nobody is seen for 10 s, the camera scans from -45 to +45 degrees. When a face appears, it follows it.
If the camera turns AWAY from people, set `STEPPER_REVERSE = True` in config.py.

### Step 9 - Camera
Plug the USB camera into a **blue USB 3.0 port**. Place it near the door, facing INTO the house, at face height (about 1 m from people).

### Summary table
| Component | Signal | Power | GND |
|---|---|---|---|
| Servo | 12 (GPIO18) | 2 (5V) | 6 |
| Door sensor | 11 (GPIO17) | - | 9 |
| IR sensor | 13 (GPIO27) | 1 (3.3V) | 20 |
| Buzzer | 15 (GPIO22) | - | 14 |
| Pill box sensor | 16 (GPIO23) | - | 30 |
| Button (optional) | 18 (GPIO24) | - | 34 |
| MPU-9250 (optional) | SDA 3, SCL 5 | 17 (3.3V) | 25 |
| Stepper driver | IN1-IN4: 29, 31, 33, 35 | 4 (5V) | 39 |

---

## 4. Installation on a NEW Raspberry Pi

Requirements: Raspberry Pi OS **64-bit with desktop**, connected to the internet.

### 4.1 Create the folder and copy the files
In the Pi terminal:
```bash
mkdir -p ~/Desktop/"SafeHome Alzheimer"/alzheimer
```
Copy all the project files into this folder (WinSCP, USB key, or download from the Pi browser).

> **WinSCP needs SSH.** On a brand new Pi, enable it first:
> `sudo raspi-config nonint do_ssh 0` then find the IP with `hostname -I`.

### 4.2 Install everything (one command)
```bash
cd ~/Desktop/"SafeHome Alzheimer"/alzheimer
bash install.sh
sudo reboot
```
The script installs OpenCV, NumPy, gpiozero, lgpio, smbus, i2c-tools, v4l-utils, requests, sqlite3, Thonny, enables I2C + SSH, checks the OpenCV version (installs 4.10 if too old), downloads the 2 AI models and creates the folders.

### 4.3 Manual commands (if you prefer, same result)
```bash
sudo apt update
sudo apt install -y python3-opencv python3-numpy python3-gpiozero python3-lgpio \
    python3-smbus i2c-tools v4l-utils python3-requests python3-pip wget sqlite3 thonny
sudo raspi-config nonint do_i2c 0
sudo raspi-config nonint do_ssh 0
cd ~/Desktop/"SafeHome Alzheimer"/alzheimer
wget https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
wget https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx
mkdir -p visages/famille visages/patient captures clips
python3 -c "import cv2; print(cv2.__version__)"     # must be 4.8 or newer
# only if it is older than 4.8:
pip3 install --break-system-packages opencv-python==4.10.0.84
sudo reboot
```

### 4.4 Quick checks after reboot
```bash
ls /dev/video*          # camera -> /dev/video0
i2cdetect -y 1          # MPU-9250 -> 68
ls -lh *.onnx           # 228K and 37M
```

---

## 5. Telegram setup (10 minutes)

1. On your phone: Telegram -> search **@BotFather** -> `/newbot` -> choose a name (e.g. `SafeHome Achref`) and a username ending with `bot`.
2. BotFather gives a **token**. Paste it in `config.py`: `TELEGRAM_TOKEN = "..."`
3. Run `5_telegram_setup.py` in Thonny, then send "hello" to your bot.
   For a family group: add the bot to the group and send a message there.
4. The script prints `CHAT ID = ...`. Paste it in `config.py`: `TELEGRAM_CHAT_ID = "..."`
5. Run `5_telegram_setup.py` again -> you receive "Telegram works!".

Without Telegram the system still works (everything is shown on screen and saved in the database).

---

## 6. Register the faces

Run `2_register_face.py` once per person (only ONE face in front of the camera, move the head slowly):
- you -> role `1` (family)
- a teammate -> role `1` (family)
- the teammate playing the patient -> role `2` (patient)

Then check with `3_test_recognition.py`: green = family, orange = patient, red = unknown.
**The patient must NEVER appear green.** If it happens, raise `THRESHOLD` in config.py (0.50, 0.55).

Register in the **same place and light as the demo**.

---

## 7. Test the hardware

Run `4_test_hardware.py`:
1. `1` = live monitor: move the door magnet, the pill box magnet, put your hand in front of the IR sensor, press the button, shake the MPU. Each change is printed.
2. `2` / `3` = lock / unlock: check that the servo angles fit your lock (change `LOCK_ANGLE` / `UNLOCK_ANGLE` if needed).
3. `4` `5` `6` = chime, medication beeps, alarm.

---

## 8. Run the system

In Thonny open `main.py` and press **F5**, or in the terminal:
```bash
cd ~/Desktop/"SafeHome Alzheimer"/alzheimer
python3 main.py
```
Simulation mode (no sensors needed, keyboard instead):
```bash
python3 main.py --sim
```
(or `FORCE_SIMULATION = True` in config.py to use F5 in Thonny)

### Keys (click on the video window first)
| Key | Action |
|---|---|
| `q` | quit |
| `o` | open the door (manual / emergency) |
| `l` | lock the door |
| `s` | stop the alarm |
| `m` | medication reminder test (60 s window) |
| `c` | camera back to the centre |
| Simulation: `d` `i` `b` `k` `e` | door, IR, pill box, shake, button |

### Telegram commands
`/status` `/photo` `/open` `/lock` `/stop` `/medtest` `/history` `/help`

### Screen
- Top line: system state (LOCKED green, IDENTIFYING yellow, UNLOCKED blue, ALARM red), clock, red dot = recording
- Second line: Door, Lock, IR, Pills, MPU, FPS
- Face box: green = family, orange = patient, red = unknown
- Bottom banner: last important event

---

## 9. Demo scenario (for the supervisor)

Roles: **Achref = family**, **teammate A = patient**, **teammate B = not registered**. Keep your phone with Telegram open on the table.

| # | Action | Expected result |
|---|---|---|
| 0 | Start `main.py` | Servo locks, screen "LOCKED", Telegram "SafeHome started" |
| 1 | **Family leaves**: Achref walks to the door | Green box "achref [famille]" -> beep, servo UNLOCKS, Telegram photo "achref (family) recognized" |
| 2 | Open the door (move the magnet away), then close it | Log "Door opened (authorized)", 3 s after closing: servo RELOCKS |
| 3 | **Patient wants to go out**: teammate A walks to the door | Orange box -> soft chime, door stays LOCKED, Telegram photo "patient1 (patient) is at the door", then a 10 s video |
| 4 | Patient insists (stays / comes back 3 times, 15 s apart) | Telegram "URGENT: 3 attempts in the last 10 min" |
| 5 | Patient shakes the door (shake the MPU) | Telegram "Someone is shaking the door, probably the PATIENT" |
| 6 | **Patient follows the family**: Achref unlocks (step 1), then teammate A comes in front of the camera before the door is opened | Door RELOCKS immediately + Telegram "relocked because the patient approached" |
| 7 | **Stranger**: teammate B in front of the camera | Red box "Inconnu", door locked, Telegram photo "Unknown person" |
| 8 | Family opens remotely: send `/open` on Telegram | Servo unlocks, Telegram confirmation |
| 9 | **Forced door**: while LOCKED, move the door magnet away | SIREN, screen ALARM (red), Telegram photo + video. Send `/stop` (or key `s`) |
| 10 | **Medication**: send `/medtest` (or key `m`) | Reminder beeps + Telegram "Medication time". Open the pill box (magnet away) -> "medication taken". Do not open it -> after 60 s "NOT taken" |
| 11 | **Emergency / fire**: press the button (or key `o`) | Door opens immediately, Telegram notification |
| 12 | Send `/history` and `/status` | Last 10 events and full system state |

Tips for the demo:
- Set `EVENT_COOLDOWN = 15` (already the default) so alerts repeat quickly.
- Do the full scenario once before the meeting.
- If a sensor fails during the demo, restart with `python3 main.py --sim` and use the keys: the logic is identical.

---

## 10. Troubleshooting

| Problem | Solution |
|---|---|
| `Model not found` | run `bash install.sh` in the project folder |
| `Camera not found` | `ls /dev/video*`, replug the camera, close other programs using it |
| `No module named cv2 / gpiozero / smbus` | run `bash install.sh` again |
| Door says OPEN all the time | magnet too far from the sensor, or wrong pins (11 and 9) |
| Alarm at start-up | the door sensor reads OPEN: put the magnet in front of the sensor |
| IR always YES | turn the blue potentiometer counter-clockwise, point the sensor to free space |
| MPU "off" | `i2cdetect -y 1` must show 68; check SDA (pin 3) / SCL (pin 5); I2C enabled |
| MPU says SHAKE all the time | raise `SHAKE_THRESHOLD_G` (0.5) and `SHAKE_GYRO_DPS` (120) |
| Servo shakes / Pi reboots | servo power: use the official power supply, or a separate 5V with common GND |
| Patient recognized as family | raise `THRESHOLD`, register the patient again with more samples |
| Family shown as Inconnu | lower `THRESHOLD` a little (0.40), register again in the demo light |
| No Telegram message | token / chat id in config.py, internet OK, run `5_telegram_setup.py` |
| Video not playing in Telegram | it is still saved in `clips/`, open it on the Pi |
| Slow / laggy | normal through VNC; real FPS on the Pi is higher. Lower VNC quality |

See the event log:
```bash
sqlite3 safehome.db "SELECT date, type, detail FROM events ORDER BY id DESC LIMIT 20;"
```

---

## 11. Talking points for the presentation

**Problem**: wandering is one of the most dangerous behaviors of people with Alzheimer's: they leave home alone and get lost. Families cannot watch the door 24/7.

**Solution**: an embedded AI system on Raspberry Pi that recognizes who wants to leave. Family members go out normally, the patient is kept safe inside, and the family is informed in real time on their phone.

**AI**: two deep learning models run locally on the Pi (no cloud, privacy preserved):
- YuNet: face detection (CNN, about 230 KB)
- SFace: face recognition, produces a 128-value "fingerprint" of the face compared by cosine similarity
- A decision is taken only after 5 identical results in a row (robust to errors)

**Safety by design**:
- Fail-safe: the door opens ONLY for a confirmed family face; any doubt = stays locked
- Emergency exit always possible (button, Telegram, keyboard): never trap someone in case of fire
- Gentle with the patient: soft chime instead of a loud siren
- Privacy: video recorded only during events, everything stored locally

**Future work**: fall detection with pose estimation (YOLOv8-pose), second camera outside for entering family members, recorded family voice messages to calm the patient, smoke detector link, web dashboard, anti-spoofing (photo of a face), GPS tracker if the patient still leaves.
