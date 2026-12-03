"""Core computer-vision engine: detection, tracking, adaptive matching.

Design notes
------------
- Heavy models (YOLO + ResNet50 matcher) load lazily on first use so the API
  can start (and be tested) quickly, or run without them when
  LOSTITEM_DISABLE_ML=1 (a stub matcher is used instead).
- Items are registered under an engine key (``{owner_id}:{name}``) so two
  users can both have a "wallet" without colliding. Detection results carry
  the display name and owner id.
- Learned matcher state (confidence, threshold, location priors) is
  persisted to the database so it survives restarts.
"""

import logging
import os
import time

import numpy as np
from PIL import Image

from config import settings

logger = logging.getLogger("lostitem.cv")

import supervision as sv  # Roboflow's open-source computer-vision toolkit

from performance_tracker import PerformanceTracker
from database import load_matcher_state, save_matcher_state

MODEL_FALLBACK = "yolov8n.pt"


class _StubMatcher:
    """Deterministic stub used when ML is disabled (tests / dev without GPU).

    Registers items and matches any crop whose average colour is close to the
    reference. Just enough behaviour for API-level tests.
    """

    def __init__(self):
        self._refs = {}
        self._thresholds = {}

    def register_item(self, key, image):
        arr = np.asarray(image.convert("RGB").resize((32, 32)), dtype=np.float32)
        self._refs[key] = arr.mean(axis=(0, 1))

    def remove_item(self, key):
        self._refs.pop(key, None)

    def match(self, crop_image, detected_location="unknown"):
        if not self._refs:
            return None, 0.0
        try:
            if isinstance(crop_image, np.ndarray):
                arr = (
                    np.asarray(crop_image, dtype=np.float32).reshape(-1, 3)
                    .mean(axis=0)[::-1]
                )  # BGR -> RGB
            else:
                arr = np.asarray(
                    crop_image.convert("RGB").resize((32, 32)), dtype=np.float32
                ).mean(axis=(0, 1))
        except Exception:
            return None, 0.0
        best, best_score = None, 0.0
        for key, ref in self._refs.items():
            dist = float(np.linalg.norm(arr - ref))  # 0..~441
            score = max(0.0, 1.0 - dist / 200.0)
            if score > 0.5 and score > best_score:
                best, best_score = key, score
        return best, best_score

    def feedback_true_positive(self, key):
        pass

    def feedback_false_positive(self, key):
        pass

    def feedback_false_negative(self, key):
        pass

    def restore_confidence(self, key, value):
        pass

    def restore_location_priors(self, key, priors):
        pass

    def get_confidence(self, key):
        return 0.0

    def get_threshold(self, key):
        return 0.5

    def get_location_priors(self, key):
        return {}

    @property
    def registered_item_names(self):
        return list(self._refs.keys())


class CVEngine:
    def __init__(self):
        self._model = None
        self._model_name = None
        self._matcher = None
        self._yolo = None

        # Supervision (Roboflow): multi-object tracking + box/label annotators
        self.tracker = sv.ByteTrack(
            track_activation_threshold=0.25,
            lost_track_buffer=60,
            minimum_matching_threshold=0.8,
            frame_rate=30,
        )
        self.box_annotator = sv.BoxAnnotator(
            thickness=2, color_lookup=sv.ColorLookup.INDEX
        )
        self.label_annotator = sv.LabelAnnotator(
            text_scale=0.5, text_thickness=1, color_lookup=sv.ColorLookup.INDEX
        )

        self.performance_tracker = PerformanceTracker()

        # key -> {name, owner_id, path}
        self.registered_items = {}
        # display name -> tracking state (last_seen, status, ...)
        self.tracked_objects = {}
        logger.info(
            "CV engine initialised (ML %s).", "disabled" if settings.disable_ml else "lazy-loaded"
        )

    # ------------------------------------------------------------------
    # Lazy model access
    # ------------------------------------------------------------------

    @property
    def matcher(self):
        if self._matcher is None:
            if settings.disable_ml:
                self._matcher = _StubMatcher()
            else:
                from adaptive_matcher import EnsembleMatcher

                logger.info("Loading ensemble matcher (ResNet50 multi-scale)...")
                self._matcher = EnsembleMatcher()
        return self._matcher

    @property
    def model(self):
        if self._model is None:
            self._model, self._model_name = self._init_models()
        return self._model

    def _init_models(self):
        """Load the preferred detection model, falling back to the committed
        YOLOv8n if it cannot be loaded (e.g. offline or download failure)."""
        from ultralytics import YOLO

        for candidate in (settings.yolo_model, MODEL_FALLBACK):
            try:
                logger.info("Loading detection model '%s'...", candidate)
                model = YOLO(candidate)
                logger.info("Detection model '%s' loaded.", candidate)
                return model, candidate
            except Exception as exc:
                logger.warning("Could not load detection model '%s': %s", candidate, exc)
        raise RuntimeError(
            "No YOLO detection model could be loaded. Install torch/ultralytics "
            "and ensure network access for the first download."
        )

    def _infer(self, frame):
        """Run detection with the active model; on failure, retry with the
        committed fallback so the stream keeps working."""
        try:
            return self.model(frame)
        except Exception as exc:
            logger.error("Detection model '%s' failed: %s", self._model_name, exc)
            if self._model_name != MODEL_FALLBACK:
                from ultralytics import YOLO

                logger.info("Falling back to committed model '%s'...", MODEL_FALLBACK)
                self._model, self._model_name = YOLO(MODEL_FALLBACK), MODEL_FALLBACK
                return self._model(frame)
            raise

    # ------------------------------------------------------------------
    # Feature extraction (thin wrapper – delegates to ensemble matcher)
    # ------------------------------------------------------------------

    def extract_features(self, image):
        """Return the ensemble feature representation for *image*."""
        if settings.disable_ml:
            raise RuntimeError("Feature extraction requires ML mode")
        return self.matcher.extractor.extract(image)

    # ------------------------------------------------------------------
    # Registration / removal
    # ------------------------------------------------------------------

    @staticmethod
    def item_key(owner_id, name):
        return f"{owner_id}:{name}" if owner_id is not None else name

    def register_object(self, image_path, name, owner_id=None, restore_state=True):
        """Register an item's reference image under an owner-scoped key."""
        key = self.item_key(owner_id, name)
        image = Image.open(image_path)
        self.matcher.register_item(key, image)
        self.registered_items[key] = {
            "name": name,
            "owner_id": owner_id,
            "path": image_path,
        }
        if restore_state:
            state = load_matcher_state(key)
            if state:
                confidence, threshold, priors = state
                self.matcher.restore_confidence(key, confidence)
                self.matcher.restore_location_priors(key, priors)
        logger.info("Registered '%s' (key=%s).", name, key)
        return key

    def remove_object(self, key):
        """Remove a registered object by engine key."""
        self.matcher.remove_item(key)
        self.registered_items.pop(key, None)
        info = self.tracked_objects.pop(self._display_name(key), None)
        logger.info("Removed key=%s from CV engine.", key)

    def _display_name(self, key):
        info = self.registered_items.get(key)
        return info["name"] if info else key

    def _owner_id(self, key):
        info = self.registered_items.get(key)
        return info["owner_id"] if info else None

    def get_tracking_info(self, key):
        """Return the in-memory tracking state for an engine key, if any."""
        return self.tracked_objects.get(self._display_name(key))

    # ------------------------------------------------------------------
    # Detection
    # ------------------------------------------------------------------

    def get_location_context(self, item_box, all_detections):
        """Determine the location of an item based on other detections."""
        ix1, iy1, ix2, iy2 = item_box
        item_center = ((ix1 + ix2) / 2, (iy1 + iy2) / 2)

        possible_locations = []
        for det in all_detections:
            if det["box"] == item_box:
                continue
            dx1, dy1, dx2, dy2 = det["box"]
            label = det["label"].split(" ")[0]
            if dx1 < item_center[0] < dx2 and dy1 < item_center[1] < dy2:
                possible_locations.append(f"on/in {label}")

        if possible_locations:
            return ", ".join(possible_locations)
        return "visible"

    def process_frame(self, frame):
        """Run detection + tracking + adaptive matching on one frame.

        Returns (detections, annotated_frame) where detections is a list of
        dicts with box/label/confidence/matched/location/name/owner_id/key.
        """
        # 1. YOLO inference (with automatic model fallback)
        results = self._infer(frame)
        detections_sv = sv.Detections.from_ultralytics(results)

        # 2. ByteTrack multi-object tracking
        if len(detections_sv) > 0:
            detections_sv = self.tracker.update_with_detections(detections_sv)

        raw_detections = []
        for i in range(len(detections_sv)):
            x1, y1, x2, y2 = map(int, detections_sv.xyxy[i].tolist())
            track_id = detections_sv.tracker_id[i]
            raw_detections.append(
                {
                    "box": [x1, y1, x2, y2],
                    "label": self.model.names[int(detections_sv.class_id[i])],
                    "conf": float(detections_sv.confidence[i]),
                    "tracker_id": int(track_id) if track_id is not None else None,
                }
            )

        # 3. Adaptive matching of registered items
        detections = []
        labels = []
        for raw in raw_detections:
            x1, y1, x2, y2 = raw["box"]
            label, conf, track_id = raw["label"], raw["conf"], raw["tracker_id"]

            crop = frame[y1:y2, x1:x2]
            if crop.size == 0:
                labels.append("invalid")
                continue

            location = self.get_location_context(raw["box"], raw_detections)

            t0 = time.time()
            matched_key, best_score = self.matcher.match(
                crop, detected_location=location
            )
            latency_ms = (time.time() - t0) * 1000.0

            if matched_key:
                logger.debug(
                    "Matched detected '%s' -> key=%s score=%.4f latency=%.1fms",
                    label, matched_key, best_score, latency_ms,
                )

            matched = matched_key is not None
            if matched:
                name = self._display_name(matched_key)
                owner_id = self._owner_id(matched_key)
                final_label = f"{name} ({best_score:.2f})"
                det_location = location
            else:
                name = label
                owner_id = None
                final_label = f"{label} {conf:.2f}"
                det_location = "unknown"

            if track_id is not None:
                final_label = f"#{track_id} {final_label}"

            detections.append(
                {
                    "box": [x1, y1, x2, y2],
                    "label": final_label,
                    "confidence": conf,
                    "matched": matched,
                    "location": det_location,
                    "name": name,
                    "owner_id": owner_id,
                    "key": matched_key,
                    "tracker_id": track_id,
                }
            )
            labels.append(final_label)

        # 4. Draw boxes + labels
        annotated_frame = frame
        if len(detections_sv) > 0:
            annotated_frame = self.box_annotator.annotate(
                frame.copy(), detections=detections_sv
            )
            annotated_frame = self.label_annotator.annotate(
                annotated_frame, detections=detections_sv, labels=labels
            )

        return detections, annotated_frame

    def check_lost_items(self, current_detections):
        """Update visibility state and emit LOST alerts for missing items."""
        current_time = time.time()

        present = set()
        for det in current_detections:
            if det["matched"]:
                present.add(det["name"])
                info = self.tracked_objects.setdefault(
                    det["name"],
                    {
                        "first_seen": current_time,
                        "last_seen": current_time,
                        "status": "VISIBLE",
                        "last_location": det["location"],
                    },
                )
                info["last_seen"] = current_time
                info["status"] = "VISIBLE"
                info["last_location"] = det["location"]

        alerts = []
        for name, info in self.tracked_objects.items():
            if name not in present:
                time_since_seen = current_time - info["last_seen"]
                if info["status"] == "VISIBLE" and time_since_seen > 2.0:
                    info["status"] = "LOST"
                    alerts.append(
                        {
                            "item": name,
                            "message": (
                                f"ALERT: {name} is missing! "
                                f"Last seen {time_since_seen:.1f}s ago at "
                                f"{info.get('last_location', 'unknown')}."
                            ),
                        }
                    )
                    logger.warning("ALERT: %s is missing!", name)
        return alerts

    # ------------------------------------------------------------------
    # Feedback interface (lets the API confirm/reject matches)
    # ------------------------------------------------------------------

    def _persist_state(self, key):
        try:
            save_matcher_state(
                key,
                self.matcher.get_confidence(key),
                self.matcher.get_threshold(key),
                self.matcher.get_location_priors(key),
            )
        except Exception as exc:
            logger.warning("Could not persist matcher state for %s: %s", key, exc)

    def feedback_correct_match(self, key):
        self.matcher.feedback_true_positive(key)
        self.performance_tracker.record_true_positive(self._display_name(key))
        self._persist_state(key)

    def feedback_wrong_match(self, key):
        self.matcher.feedback_false_positive(key)
        self.performance_tracker.record_false_positive(self._display_name(key))
        self._persist_state(key)

    def feedback_missed_item(self, key):
        self.matcher.feedback_false_negative(key)
        self.performance_tracker.record_false_negative(self._display_name(key))
        self._persist_state(key)

    def get_performance_summary(self) -> dict:
        """Return global and per-item performance metrics."""
        return {
            "global": self.performance_tracker.global_summary(),
            "per_item": self.performance_tracker.all_items_summary(),
        }
