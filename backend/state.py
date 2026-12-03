"""Process-wide singletons (engine, stream manager, camera config)."""

import threading

from config import settings

# Populated by main.create_app() at startup.
cv_engine = None
stream_manager = None

_camera_lock = threading.Lock()
_camera_source = 0  # default: first webcam; strings are RTSP/HTTP URLs


def get_camera_source():
    with _camera_lock:
        return _camera_source


def set_camera_source(source):
    global _camera_source
    with _camera_lock:
        _camera_source = source
