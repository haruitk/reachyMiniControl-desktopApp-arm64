"""Try one small antenna movement and report encoder feedback."""
import math
import time

from reachy_mini import ReachyMini

print("Connecting to Reachy Mini Lite...", flush=True)
with ReachyMini(connection_mode="localhost_only", media_backend="no_media") as mini:
    start = mini.get_present_antenna_joint_positions()
    if len(start) != 2 or not all(math.isfinite(a) for a in start):
        raise RuntimeError("Could not read both antennas.")
    step = math.radians(12)
    target = [a - step if a > 0 else a + step for a in start]
    print("Moving antennas by 12 degrees...", flush=True)
    mini.enable_motors(ids=["right_antenna", "left_antenna"])
    time.sleep(0.3)
    try:
        mini.goto_target(antennas=target, body_yaw=None, duration=1.2)
        time.sleep(0.5)
        observed = mini.get_present_antenna_joint_positions()
        changes = [abs(math.degrees(b-a)) for a, b in zip(start, observed)]
        print(f"Measured movement: right {changes[0]:.1f}°, left {changes[1]:.1f}°", flush=True)
    finally:
        mini.goto_target(antennas=start, body_yaw=None, duration=1.2)
