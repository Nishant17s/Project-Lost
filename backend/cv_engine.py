import os
import time
import cv2
import numpy as np
from ultralytics import YOLO
from PIL import Image

import supervision as sv  # Roboflow's open-source computer-vision toolkit

from adaptive_matcher import EnsembleMatcher
from performance_tracker import PerformanceTracker

# Detection model strategy: a preferred model with automatic failover.
# - MODEL_PREFERRED defaults to Ultralytics YOLOv11n (the current flagship;
#   weights auto-download on first use). Override via the YOLO_MODEL env var,
#   e.g. YOLO_MODEL=yolov10n.pt to try Tsinghua's NMS-free YOLOv10.
# - MODEL_FALLBACK is the committed yolov8n.pt, used whenever the preferred
#   model cannot be loaded (offline/download failure) or errors mid-inference.
MODEL_PREFERRED = os.environ.get("YOLO_MODEL", "yolo11n.pt")
MODEL_FALLBACK = "yolov8n.pt"


class CVEngine:
    def __init__(self):
        self.model_name, self.model = self._init_models()

        print("Initialising Adaptive Ensemble Matcher (ResNet50 multi-scale)...")
        self.ensemble_matcher = EnsembleMatcher()
        print("Adaptive Ensemble Matcher ready.")

    def _init_models(self):
        """Load the preferred detection model, falling back to the committed
        YOLOv8n if it cannot be loaded (e.g. offline or download failure)."""
        for candidate in (MODEL_PREFERRED, MODEL_FALLBACK):
            try:
                print(f"Loading detection model '{candidate}'...")
                model = YOLO(candidate)
                print(f"Detection model '{candidate}' loaded.")
                return candidate, model
            except Exception as e:
                print(f"Could not load detection model '{candidate}': {e}")
        raise RuntimeError(
            "No YOLO detection model could be loaded. Install torch/ultralytics "
            "and ensure network access for the first download."
        )

    def _infer(self, frame):
        """Run detection with the active model; if it fails, retry with the
        old committed model so the stream keeps working on a model error."""
        try:
            return self.model(frame)
        except Exception as e:
            print(f"Detection model '{self.model_name}' failed: {e}")
            if self.model_name != MODEL_FALLBACK:
                print(f"Falling back to committed model '{MODEL_FALLBACK}'...")
                self.model = YOLO(MODEL_FALLBACK)
                self.model_name = MODEL_FALLBACK
                return self.model(frame)
            raise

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

        # Keep a lightweight name list for backward compatibility
        self.registered_items = []  # List of {name, path}
        self.tracked_objects = {}   # Map of name -> {last_seen, status, etc.}

    # ------------------------------------------------------------------
    # Feature extraction (thin wrapper – delegates to ensemble matcher)
    # ------------------------------------------------------------------

    def extract_features(self, image):
        """Return a 6144-D multi-scale feature vector for *image*."""
        return self.ensemble_matcher.extractor.extract(image)

    # ------------------------------------------------------------------
    # Registration / removal
    # ------------------------------------------------------------------

    def register_object(self, image_path, name):
        image = Image.open(image_path)
        self.ensemble_matcher.register_item(name, image)
        self.registered_items.append({"name": name, "path": image_path})
        print(f"Registered '{name}' with multi-scale ensemble features.")

    def remove_object(self, name):
        """Remove a registered object by name."""
        self.ensemble_matcher.remove_item(name)
        self.registered_items = [
            item for item in self.registered_items if item["name"] != name
        ]
        if name in self.tracked_objects:
            del self.tracked_objects[name]
        print(f"Removed '{name}' from CV Engine.")

    def get_location_context(self, item_box, all_detections):
        """
        Determine the location of an item based on other detections.
        item_box: [x1, y1, x2, y2]
        all_detections: list of dicts with 'box' and 'label'
        """
        ix1, iy1, ix2, iy2 = item_box
        item_center = ((ix1 + ix2) / 2, (iy1 + iy2) / 2)
        
        possible_locations = []
        
        for det in all_detections:
            if det["box"] == item_box:
                continue
                
            dx1, dy1, dx2, dy2 = det["box"]
            label = det["label"].split(" ")[0] # Remove confidence/score
            
            # Check if item center is inside the other object's box
            if dx1 < item_center[0] < dx2 and dy1 < item_center[1] < dy2:
                possible_locations.append(f"on/in {label}")
                
        if possible_locations:
            return ", ".join(possible_locations)
        return "visible"

    def process_frame(self, frame):
        # 1. YOLO inference (with automatic model fallback) -> Supervision
        results = self._infer(frame)
        detections_sv = sv.Detections.from_ultralytics(results)

        # 2. ByteTrack multi-object tracking -> stable tracker_id per object
        if len(detections_sv) > 0:
            detections_sv = self.tracker.update_with_detections(detections_sv)

        raw_detections = []  # For location context (aligned with tracked rows)
        for i in range(len(detections_sv)):
            x1, y1, x2, y2 = map(int, detections_sv.xyxy[i].tolist())
            track_id = detections_sv.tracker_id[i]
            raw_detections.append({
                "box": [x1, y1, x2, y2],
                "label": self.model.names[int(detections_sv.class_id[i])],
                "conf": float(detections_sv.confidence[i]),
                "tracker_id": int(track_id) if track_id is not None else None,
            })

        # 3. Adaptive ensemble matching for registered items
        detections = []
        labels = []
        for raw in raw_detections:
            x1, y1, x2, y2 = raw["box"]
            label = raw["label"]
            conf = raw["conf"]
            track_id = raw["tracker_id"]

            # Extract crop
            crop = frame[y1:y2, x1:x2]
            if crop.size == 0:
                labels.append("invalid")
                continue

            # Determine spatial location context for location-prior lookup
            location = self.get_location_context(raw["box"], raw_detections)

            # Adaptive ensemble matching (replaces fixed-threshold cosine match)
            t0 = time.time()
            matched_name, best_score = self.ensemble_matcher.match(
                crop, detected_location=location
            )
            latency_ms = (time.time() - t0) * 1000.0

            if matched_name:
                print(
                    f"Ensemble matched detected '{label}' → '{matched_name}' "
                    f"score={best_score:.4f} latency={latency_ms:.1f}ms"
                )

            final_label = (
                f"{matched_name} ({best_score:.2f})" if matched_name
                else f"{label} {conf:.2f}"
            )
            if track_id is not None:
                final_label = f"#{track_id} {final_label}"

            detections.append({
                "box": [x1, y1, x2, y2],
                "label": final_label,
                "confidence": conf,
                "matched": matched_name is not None,
                "location": location if matched_name else "unknown",
                "name": matched_name if matched_name else label,
                "tracker_id": track_id,
            })
            labels.append(final_label)

        # 4. Supervision annotators draw boxes + labels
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
        # current_detections is a list of dicts with 'matched' (bool) and 'label'
        
        # 1. Update last_seen for currently detected registered items
        current_time = time.time()
        
        present_items = set()
        for det in current_detections:
            if det["matched"]:
                name = det["name"]
                present_items.add(name)
                
                # Update tracking info
                if name not in self.tracked_objects:
                    self.tracked_objects[name] = {
                        "first_seen": current_time, 
                        "last_seen": current_time, 
                        "status": "VISIBLE",
                        "last_location": det["location"]
                    }
                else:
                    self.tracked_objects[name]["last_seen"] = current_time
                    self.tracked_objects[name]["status"] = "VISIBLE"
                    self.tracked_objects[name]["last_location"] = det["location"]
        
        # 2. Check for items that were visible but are now missing
        alerts = []
        for name, info in self.tracked_objects.items():
            if name not in present_items:
                # It's missing
                time_since_seen = current_time - info["last_seen"]
                
                if info["status"] == "VISIBLE" and time_since_seen > 2.0:  # Missing for > 2 seconds
                    # Trigger alert
                    info["status"] = "LOST"
                    alerts.append(
                        f"ALERT: {name} is missing! "
                        f"Last seen {time_since_seen:.1f}s ago at "
                        f"{info.get('last_location', 'unknown')}."
                    )
                    print(f"ALERT: {name} is missing!")
                    
        return alerts

    # ------------------------------------------------------------------
    # Feedback interface (lets the API surface confirm/reject matches)
    # ------------------------------------------------------------------

    def feedback_correct_match(self, item_name: str):
        """Called when a user confirms a detection was correct."""
        self.ensemble_matcher.feedback_true_positive(item_name)
        self.performance_tracker.record_true_positive(item_name)

    def feedback_wrong_match(self, item_name: str):
        """Called when a user rejects a detection as incorrect."""
        self.ensemble_matcher.feedback_false_positive(item_name)
        self.performance_tracker.record_false_positive(item_name)

    def feedback_missed_item(self, item_name: str):
        """Called when a user reports an item was present but not detected."""
        self.ensemble_matcher.feedback_false_negative(item_name)
        self.performance_tracker.record_false_negative(item_name)

    def get_performance_summary(self) -> dict:
        """Return global and per-item performance metrics."""
        return {
            "global": self.performance_tracker.global_summary(),
            "per_item": self.performance_tracker.all_items_summary(),
        }
