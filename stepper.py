"""
stepper.py - 28BYJ-48 stepper motor + ULN2003 driver (camera rotation)
=======================================================================
Reusable class: the test script uses it now, main.py will use it later.

Wiring (Pi switched OFF):
    ULN2003 IN1 -> Pin 29 (GPIO5)
    ULN2003 IN2 -> Pin 31 (GPIO6)
    ULN2003 IN3 -> Pin 33 (GPIO13)
    ULN2003 IN4 -> Pin 35 (GPIO19)
    ULN2003  +  -> Pin 4  (5V)
    ULN2003  -  -> Pin 39 (GND)
    Motor white connector -> plugged into the driver board
    Keep the small black JUMPER on the board (it is the power switch)
"""

import time

# half-step sequence: smoother and more precise than full steps
SEQUENCE = [
    (1, 0, 0, 0),
    (1, 1, 0, 0),
    (0, 1, 0, 0),
    (0, 1, 1, 0),
    (0, 0, 1, 0),
    (0, 0, 1, 1),
    (0, 0, 0, 1),
    (1, 0, 0, 1),
]
STEPS_PER_REV = 4096          # half-steps for one full turn (360 deg)


class Stepper:
    def __init__(self, pins=(5, 6, 13, 19), delay=0.002,
                 min_angle=-180, max_angle=180):
        from gpiozero import OutputDevice
        self.coils = [OutputDevice(p) for p in pins]
        self.delay = delay              # seconds between steps (0.0015 = faster)
        self.index = 0                  # position in SEQUENCE
        self.steps = 0                  # current position in steps (0 = start)
        self.min_angle = min_angle      # limits so the camera cable never twists
        self.max_angle = max_angle

    @property
    def angle(self):
        return self.steps * 360.0 / STEPS_PER_REV

    def _apply(self):
        for coil, value in zip(self.coils, SEQUENCE[self.index]):
            coil.value = value

    def step(self, n):
        """Move n half-steps (positive = clockwise, negative = counter-clockwise)."""
        direction = 1 if n > 0 else -1
        for _ in range(abs(n)):
            self.index = (self.index + direction) % len(SEQUENCE)
            self.steps += direction
            self._apply()
            time.sleep(self.delay)

    def rotate(self, degrees):
        """Rotate by a relative angle, inside the min/max limits."""
        target = max(self.min_angle, min(self.max_angle, self.angle + degrees))
        self.goto(target)

    def goto(self, angle):
        """Go to an absolute angle (0 = start position)."""
        angle = max(self.min_angle, min(self.max_angle, angle))
        target_steps = round(angle * STEPS_PER_REV / 360.0)
        self.step(target_steps - self.steps)
        self.release()

    def release(self):
        """Turn all coils off: the motor and driver stop heating."""
        for coil in self.coils:
            coil.off()

    def close(self):
        self.release()
        for coil in self.coils:
            coil.close()


class CameraMount:
    """
    Camera on the stepper, moved in a background thread so the video never freezes.
    main.py only says WHERE to go with set_target(angle); the thread does the steps.
    Angles: 0 = start position, positive = towards the right of the image.
    """

    def __init__(self, pins=(5, 6, 13, 19), delay=0.002,
                 min_angle=-90, max_angle=90, reverse=False):
        import threading
        self.motor = Stepper(pins, delay, min_angle, max_angle)
        self.sign = -1 if reverse else 1
        self.min_angle, self.max_angle = min_angle, max_angle
        self.target_steps = 0
        self.moving = False
        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()
        print("[CAMERA MOUNT] stepper ready, camera at 0 deg")

    @property
    def angle(self):
        return self.sign * self.motor.angle

    def set_target(self, angle):
        angle = max(self.min_angle, min(self.max_angle, angle))
        self.target_steps = round(self.sign * angle * STEPS_PER_REV / 360.0)

    def stop(self):
        """Stop where it is now."""
        self.target_steps = self.motor.steps

    def idle(self):
        return self.motor.steps == self.target_steps and not self.moving

    def _loop(self):
        while self._running:
            diff = self.target_steps - self.motor.steps
            if diff:
                self.moving = True
                self.motor.step(1 if diff > 0 else -1)
            else:
                if self.moving:
                    self.motor.release()        # no heating when stopped
                    self.moving = False
                time.sleep(0.01)

    def close(self):
        self.set_target(0)                      # back to the start position
        t0 = time.time()
        while not self.idle() and time.time() - t0 < 8:
            time.sleep(0.05)
        self._running = False
        time.sleep(0.05)
        self.motor.close()
