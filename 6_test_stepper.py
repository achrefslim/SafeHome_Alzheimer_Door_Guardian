"""
STEP 6 - Stepper motor test (28BYJ-48 + ULN2003)
=================================================
Needs stepper.py in the same folder.

Menu (type in the Thonny Shell):
  1 = turn +90 deg (clockwise)
  2 = turn -90 deg (counter-clockwise)
  3 = one full turn (360 deg) and back
  4 = camera scan: left 60 / right 60 / centre (3 times)
  5 = go back to 0 (centre)
  6 = type an angle yourself
  7 = speed test (slow / normal / fast)
  q = quit (motor goes back to 0 first)

Watch the 4 small LEDs (A B C D) on the driver: they blink while it turns.
"""

import time
from stepper import Stepper


def main():
    # no limits for the test (full turns allowed)
    motor = Stepper(min_angle=-720, max_angle=720)
    print("Stepper test ready. Current angle: 0 deg")
    try:
        while True:
            print(f"\nAngle now: {motor.angle:+.1f} deg")
            print("1=+90  2=-90  3=full turn  4=scan  5=centre  6=angle  7=speed  q=quit")
            c = input("Choice: ").strip().lower()

            if c == "1":
                motor.rotate(90)
            elif c == "2":
                motor.rotate(-90)
            elif c == "3":
                print("Full turn clockwise...")
                motor.rotate(360)
                time.sleep(0.5)
                print("...and back")
                motor.rotate(-360)
            elif c == "4":
                print("Camera scan (like watching a room)...")
                for _ in range(3):
                    motor.goto(-60)
                    time.sleep(0.5)
                    motor.goto(60)
                    time.sleep(0.5)
                motor.goto(0)
            elif c == "5":
                motor.goto(0)
            elif c == "6":
                try:
                    a = float(input("Absolute angle (-720 to 720): "))
                    motor.goto(a)
                except ValueError:
                    print("Type a number")
            elif c == "7":
                for name, d in (("slow", 0.004), ("normal", 0.002), ("fast", 0.0012)):
                    print(f"  {name} (delay {d} s)")
                    motor.delay = d
                    motor.rotate(90)
                    motor.rotate(-90)
                motor.delay = 0.002
                print("If 'fast' only vibrated without turning, keep 'normal'.")
            elif c == "q":
                break
    except KeyboardInterrupt:
        pass
    finally:
        print("Going back to 0...")
        motor.goto(0)
        motor.close()
        print("Bye!")


if __name__ == "__main__":
    main()
