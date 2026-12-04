"""Locate the existing ARM64 SDK and writable robot data."""
import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
SDK_ROOT = Path(os.environ.get('REACHY_MINI_HOME') or APP_DIR)
