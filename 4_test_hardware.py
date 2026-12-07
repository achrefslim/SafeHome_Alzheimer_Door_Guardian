"""
STEP 4 - Hardware test (run it BEFORE main.py, and before the demo)
====================================================================
Checks every sensor and actuator one by one, with the pins of config.py.

Menu (type in the Thonny Shell):
  1 = live sensor monitor (30 s): door, IR, pill box, button, MPU
  2 = LOCK   (servo to LOCK_ANGLE)
  3 = UNLOCK (servo to UNLOCK_ANGLE)
  4 = soft chime        5 = medication beeps
  6 = alarm for 3 s     q = quit
"""

import time

import config as C
from hardware import RealHardware


def monitor(hw, seconds=30):
    print(f"\nLive monitor for {seconds} s. Move the magnets, put your hand in front")
    print("of the IR sensor, press the button, shake the MPU...\n")
    last = None
    end = time.time() + seconds
    while time.time() < end:
        state = (
            "OPEN  " if hw.door_open() else "closed",
            "YES" if hw.ir_detected() else "-  ",
            hw.medbox_status(),
            "PRESSED" if hw.button_pressed() else "-",
            hw.mpu_status(),
        )
        if state != last:
            last = state
            print(f"[{time.strftime('%H:%M:%S')}] Door:{state[0]}  IR:{state[1]}  "
                  f"Pills:{state[2]:6s}  Button:{state[3]:7s}  MPU:{state[4]}")
        time.sleep(0.05)
    print("Monitor finished.")


def main():
    print("SafeHome Alzheimer - hardware test")
    print(f"Pins: servo={C.PIN_SERVO} door={C.PIN_DOOR} IR={C.PIN_IR} "
          f"buzzer={C.PIN_BUZZER} pills={C.PIN_MEDBOX} button={C.PIN_BUTTON}")
    hw = RealHardware()
    try:
        while True:
            print("\n1=monitor  2=lock  3=unlock  4=chime  5=med beeps  6=alarm 3s  q=quit")
            c = input("Choice: ").strip().lower()
            if c == "1":
                monitor(hw)
            elif c == "2":
                hw.set_lock(True)
                print(f"Servo -> LOCK ({C.LOCK_ANGLE} deg)")
                time.sleep(0.8)
            elif c == "3":
                hw.set_lock(False)
                print(f"Servo -> UNLOCK ({C.UNLOCK_ANGLE} deg)")
                time.sleep(0.8)
            elif c == "4":
                hw.chime()
                time.sleep(0.6)
            elif c == "5":
                hw.reminder()
                time.sleep(2)
            elif c == "6":
                hw.alarm_on()
                time.sleep(3)
                hw.alarm_off()
            elif c == "q":
                break
    except KeyboardInterrupt:
        pass
    finally:
        hw.close()
        print("Bye!")


if __name__ == "__main__":
    main()
