"""Read joint positions from a running Lite daemon without commanding movement."""
from reachy_mini import ReachyMini

with ReachyMini(connection_mode="localhost_only", media_backend="no_media") as mini:
    body, antennas = mini.get_current_joint_positions()
    print("Connected to Reachy Mini Lite.")
    print("Joint positions:", body)
    print("Antenna positions:", antennas)
