"""Shared camera streaming manager.

A single worker thread per camera source runs the blocking pipeline
(OpenCV read -> YOLO inference -> annotation -> JPEG encode) off the event
loop, and delivers frames to any number of WebSocket subscribers through
per-subscriber bounded queues (slow clients drop frames instead of piling
up memory). Sighting persistence is throttled so SQLite is not hit at
frame rate. Each subscriber only sees detections of its own items.
"""

import asyncio
import base64
import logging
import threading
import time

import cv2

from config import settings
from database import record_sighting

logger = logging.getLogger("lostitem.stream")


class _SourceWorker(threading.Thread):
    def __init__(self, source, cv_engine, broadcast):
        super().__init__(daemon=True, name=f"stream-{source}")
        self.source = source
        self.cv_engine = cv_engine
        self.broadcast = broadcast  # broadcast(msg) called from this thread
        self.stop_event = threading.Event()
        self._last_sighting_flush: dict[str, float] = {}

    def run(self):
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            logger.error("Failed to open camera source: %s", self.source)
            self.broadcast(self.source, {"type": "error", "message": "Failed to open camera"})
            return

        logger.info("Camera source %s opened.", self.source)
        frame_interval = 1.0 / max(1, settings.stream_target_fps)
        next_frame_at = 0.0

        try:
            while not self.stop_event.is_set():
                now = time.monotonic()
                if now < next_frame_at:
                    time.sleep(min(0.005, max(0.0, next_frame_at - now)))
                    continue
                next_frame_at = now + frame_interval

                ret, frame = cap.read()
                if not ret:
                    logger.warning("Failed to read frame from %s", self.source)
                    time.sleep(0.5)
                    continue

                try:
                    self._process(frame)
                except Exception:
                    logger.exception("Error processing frame")
        finally:
            cap.release()
            logger.info("Camera source %s released.", self.source)

    def _process(self, frame):
        height, width = frame.shape[:2]
        if width > settings.stream_max_width:
            scale = settings.stream_max_width / width
            frame = cv2.resize(frame, (settings.stream_max_width, int(height * scale)))

        detections, annotated = self.cv_engine.process_frame(frame)

        alerts = self.cv_engine.check_lost_items(detections)
        if alerts:
            self.broadcast(self.source, {"type": "alert", "data": alerts})

        # Throttled last-seen persistence (max once per 2s per item)
        now = time.time()
        for det in detections:
            if det["matched"]:
                name = det["name"]
                if now - self._last_sighting_flush.get(name, 0) > 2.0:
                    self._last_sighting_flush[name] = now
                    record_sighting(name, det["location"])

        encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), settings.stream_jpeg_quality]
        ok, buffer = cv2.imencode(".jpg", annotated, encode_param)
        if not ok:
            return

        self.broadcast(
            self.source,
            {
                "type": "frame",
                "data": detections,
                "image": base64.b64encode(buffer).decode("utf-8"),
            },
        )


class StreamManager:
    """Owns one worker thread per camera source and fans frames out to
    WebSocket subscribers."""

    def __init__(self, cv_engine):
        self.cv_engine = cv_engine
        self._lock = threading.Lock()
        self._sources: dict = {}  # source -> {"worker": w, "subs": {sub_id: (loop, queue, user_id)}}
        self._sub_counter = 0

    # -- subscription management (called from the event loop) ------------

    def subscribe(self, source, loop: asyncio.AbstractEventLoop, user_id: int):
        with self._lock:
            self._sub_counter += 1
            sub_id = self._sub_counter

            entry = self._sources.get(source)
            if entry is None:
                worker = _SourceWorker(source, self.cv_engine, self._broadcast)
                entry = {"worker": worker, "subs": {}}
                self._sources[source] = entry
                worker.start()

            queue: asyncio.Queue = asyncio.Queue(maxsize=5)
            entry["subs"][sub_id] = (loop, queue, user_id)
            return sub_id, queue

    def unsubscribe(self, source, sub_id):
        with self._lock:
            entry = self._sources.get(source)
            if not entry:
                return
            entry["subs"].pop(sub_id, None)
            if not entry["subs"]:
                entry["worker"].stop_event.set()
                del self._sources[source]

    def stop_all(self):
        with self._lock:
            for entry in self._sources.values():
                entry["worker"].stop_event.set()
            self._sources.clear()

    # -- fan-out (called from worker threads) -----------------------------

    def _broadcast(self, source, msg):
        with self._lock:
            subs = list(self._sources.get(source, {}).get("subs", {}).values())

        for loop, queue, user_id in subs:
            if loop is None or queue is None:
                continue
            payload = self._filter_for_user(msg, user_id)
            if payload is None:
                continue

            def _put(q=queue, m=payload):
                try:
                    q.put_nowait(m)
                except asyncio.QueueFull:
                    pass  # drop frame; client too slow

            try:
                loop.call_soon_threadsafe(_put)
            except RuntimeError:
                pass  # event loop closed; subscriber gone

    def _filter_for_user(self, msg, user_id):
        """A subscriber sees raw detections plus its own items' identities."""
        if msg.get("type") != "frame":
            if msg.get("type") == "alert":
                # only alerts for this user's items (or unowned/legacy ones)
                allowed = {
                    info["name"]
                    for info in self.cv_engine.registered_items.values()
                    if info["owner_id"] in (user_id, None)
                }
                alerts = [a for a in msg["data"] if a.get("item") in allowed]
                if not alerts:
                    return None
                return {"type": "alert", "data": alerts}
            return msg

        data = [
            det
            for det in msg.get("data", [])
            if not det.get("matched") or det.get("owner_id") in (user_id, None)
        ]
        # strip sensitive fields from raw detections
        for det in data:
            det.pop("key", None)
        return {"type": "frame", "data": data, "image": msg["image"]}
