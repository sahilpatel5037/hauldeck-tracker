"""Resource and writable-data paths.

Frozen (.exe) builds unpack resources to a temp folder and install under
Program Files (read-only), so config/jobs must live in %APPDATA%.
Source runs keep data beside the code, as before.
"""
import os
import sys

APP_NAME = "HaulDeck Tracker"


def resource_path(name):
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def data_dir():
    if getattr(sys, "frozen", False):
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
        path = os.path.join(root, APP_NAME)
    else:
        path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.makedirs(path, exist_ok=True)
    return path
