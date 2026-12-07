"""
config.py - ALL the settings of SafeHome Alzheimer in one place
================================================================
Change the values here, never inside the other files.
"""

# ---------------------------------------------------------------------
# TELEGRAM  (leave empty to run without notifications)
# 1. Create a bot with @BotFather  -> copy the token here
# 2. Run 5_telegram_setup.py        -> copy the chat id here
# ---------------------------------------------------------------------
TELEGRAM_TOKEN = ""        # e.g. "7412345678:AAH3k...."
TELEGRAM_CHAT_ID = ""      # e.g. "123456789"  (or "-100..." for a group)

# ---------------------------------------------------------------------
# MODE
# True = no GPIO, sensors simulated with the keyboard (useful on a PC
# or if a sensor breaks before the demo). Same as: python3 main.py --sim
# ---------------------------------------------------------------------
FORCE_SIMULATION = False

# ---------------------------------------------------------------------
# GPIO PINS (BCM numbers, NOT physical pin numbers)
# ---------------------------------------------------------------------
PIN_SERVO = 18      # physical pin 12  - SG90 servo (door lock)
PIN_DOOR = 17       # physical pin 11  - door magnetic sensor (MC-38)
PIN_IR = 27         # physical pin 13  - IR obstacle sensor (FC-51)
PIN_BUZZER = 22     # physical pin 15  - active buzzer (SFM-27)
PIN_MEDBOX = 23     # physical pin 16  - medication box magnetic sensor
PIN_BUTTON = 24     # physical pin 18  - emergency / exit button (optional)
# MPU-9250 uses I2C: SDA = pin 3, SCL = pin 5

MEDBOX_ENABLED = True      # False if the medication box sensor is not wired
BUTTON_ENABLED = False     # True when an emergency button is wired (pin 18)
MPU_ENABLED = False        # True when the MPU-9250 is wired (I2C)

DOOR_SENSOR_NC = False     # True if your door sensor is "normally closed"
MEDBOX_SENSOR_NC = False

# ---------------------------------------------------------------------
# SERVO LOCK
# ---------------------------------------------------------------------
LOCK_ANGLE = 0             # servo angle when the door is LOCKED
UNLOCK_ANGLE = 90          # servo angle when the door is UNLOCKED

# ---------------------------------------------------------------------
# CAMERA ROTATION: 28BYJ-48 stepper + ULN2003 driver
# IN1..IN4 -> physical pins 29, 31, 33, 35   + -> pin 4 (5V)   - -> pin 39
# ---------------------------------------------------------------------
STEPPER_ENABLED = True
STEPPER_PINS = (5, 6, 13, 19)   # BCM numbers of IN1, IN2, IN3, IN4
STEPPER_REVERSE = False    # True if the camera turns AWAY from people
STEPPER_DELAY = 0.002      # s between steps (smaller = faster, min ~0.0015)
CAMERA_MIN_ANGLE = -90     # rotation limits (the camera cable must not twist)
CAMERA_MAX_ANGLE = 90
CAMERA_FOV_DEG = 60        # horizontal field of view of the USB camera
TRACK_DEADZONE = 0.12      # face this close to the centre = do not move
SCAN_WHEN_IDLE = True      # nobody seen: the camera scans left / right
SCAN_ANGLE = 45            # scan from -45 to +45 degrees
IDLE_BEFORE_SCAN = 10      # s without a face before scanning starts

# ---------------------------------------------------------------------
# MPU-9250: shake / forcing detection on the door
# ---------------------------------------------------------------------
MPU_ADDRESS = 0x68
SHAKE_THRESHOLD_G = 0.35   # acceleration change (g) considered a shake
SHAKE_GYRO_DPS = 80        # rotation speed (deg/s) considered a shake

# ---------------------------------------------------------------------
# FACE RECOGNITION
# ---------------------------------------------------------------------
THRESHOLD = 0.45           # similarity needed to recognize someone (0.40-0.60)
TOP_K = 3                  # average of the K best samples of a person
CONFIRMATION = 5           # identical results in a row before deciding
IDENTIFY_TIMEOUT = 8       # seconds to identify someone after an approach

# ---------------------------------------------------------------------
# DOOR LOGIC
# ---------------------------------------------------------------------
UNLOCK_TIME = 15           # s the door stays unlocked if nobody opens it
RELOCK_DELAY = 3           # s after the door is closed again before relocking
DOOR_OPEN_WARNING = 60     # s the door can stay open before warning the family
ALARM_DURATION = 30        # s of siren before it stops by itself
NOTIFY_FAMILY_ACCESS = True  # send a message when a family member enters

# ---------------------------------------------------------------------
# PATIENT
# ---------------------------------------------------------------------
EVENT_COOLDOWN = 15        # s before the same alert can be sent again
PATIENT_ATTEMPTS_URGENT = 3      # attempts that make the alert URGENT
PATIENT_ATTEMPTS_WINDOW = 600    # ... within this many seconds (10 min)
CLIP_SECONDS = 10          # length of the video sent to the family
NIGHT_START = 22           # hour: alerts are marked NIGHT after this
NIGHT_END = 6              # hour: ... and before this

# ---------------------------------------------------------------------
# MEDICATION REMINDERS
# ---------------------------------------------------------------------
MED_TIMES = ["08:00", "14:00", "20:00"]   # reminder times (HH:MM)
MED_WINDOW_MIN = 30        # minutes to open the box before "NOT taken" alert
MED_TEST_WINDOW_S = 60     # window used by the /medtest demo command
