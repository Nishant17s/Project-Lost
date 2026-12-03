"""
Adaptive Multi-Feature Ensemble Learning System for Personal Item Identification.

This module implements:
- AdaptiveFeatureExtractor: multi-scale feature extraction at 3 resolutions
- AdaptiveThresholdLearner: per-item Bayesian threshold optimisation
- TemporalConfidenceScorer: time-decayed confidence per item
- EnsembleMatcher: combines the above into a single match() call
"""

import math
import time
from collections import defaultdict

import numpy as np
import torch
import torchvision.models as tv_models
import torchvision.transforms as transforms
from PIL import Image
import cv2
from scipy.spatial.distance import cosine


# ---------------------------------------------------------------------------
# AdaptiveFeatureExtractor
# ---------------------------------------------------------------------------

class AdaptiveFeatureExtractor:
    """Extract features at multiple image scales and concatenate into an
    ensemble vector for scale-invariant matching.

    Scales: [256, 192, 128] (width == height before feeding to ResNet50).
    Each scale produces a 2048-D global-average-pool vector from ResNet50's
    layer4 output, giving a 3 * 2048 = 6144-D final vector.
    """

    SCALES = [256, 192, 128]
    SCALE_WEIGHTS = [0.5, 0.3, 0.2]  # Larger scale carries more weight

    def __init__(self):
        # Build ResNet50 backbone up to (and including) layer4 + adaptive pool
        base = tv_models.resnet50(weights=tv_models.ResNet50_Weights.DEFAULT)
        self.backbone = torch.nn.Sequential(
            base.conv1,
            base.bn1,
            base.relu,
            base.maxpool,
            base.layer1,
            base.layer2,
            base.layer3,
            base.layer4,
            base.avgpool,  # -> (batch, 2048, 1, 1)
        )
        self.backbone.eval()

        # One normalisation transform per scale (only Resize differs)
        self._normalize = transforms.Normalize(
            mean=[0.485, 0.456, 0.406],
            std=[0.229, 0.224, 0.225],
        )
        self._to_tensor = transforms.ToTensor()

    def _preprocess(self, pil_image: Image.Image, size: int) -> torch.Tensor:
        img = pil_image.convert("RGB").resize((size, size), Image.BILINEAR)
        tensor = self._to_tensor(img)          # [3, H, W]  float32 in [0,1]
        tensor = self._normalize(tensor)
        return tensor.unsqueeze(0)             # [1, 3, H, W]

    def extract(self, image) -> np.ndarray:
        """Return a 6144-D numpy feature vector for *image*.

        *image* may be a numpy BGR array (OpenCV) or a PIL Image.
        """
        if isinstance(image, np.ndarray):
            image = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))

        scale_vectors = []
        with torch.no_grad():
            for scale in self.SCALES:
                inp = self._preprocess(image, scale)
                feat = self.backbone(inp)           # [1, 2048, 1, 1]
                scale_vectors.append(feat.squeeze().numpy())  # (2048,)

        # Concatenate all scales: shape (6144,)
        return np.concatenate(scale_vectors, axis=0)

    def extract_per_scale(self, image) -> dict:
        """Return a dict mapping scale -> 2048-D numpy vector."""
        if isinstance(image, np.ndarray):
            image = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))

        result = {}
        with torch.no_grad():
            for scale in self.SCALES:
                inp = self._preprocess(image, scale)
                feat = self.backbone(inp)
                result[scale] = feat.squeeze().numpy()
        return result


# ---------------------------------------------------------------------------
# AdaptiveThresholdLearner
# ---------------------------------------------------------------------------

class AdaptiveThresholdLearner:
    """Per-item Bayesian threshold optimisation.

    Tracks true positives (TP), false positives (FP), and false negatives (FN)
    and recomputes the optimal threshold as the weighted-F1-score-based value
    every *update_interval* detections.

    Formula:
        precision = TP / (TP + FP + eps)
        recall    = TP / (TP + FN + eps)
        threshold = (precision + recall) / 2 * THRESHOLD_SCALING_FACTOR
    """

    DEFAULT_THRESHOLD = 0.4
    UPDATE_INTERVAL = 10       # Recompute every N detections
    # Conservative scaling so the learned threshold stays slightly below the
    # raw F1 midpoint, reducing false negatives at the cost of a few extra FPs.
    THRESHOLD_SCALING_FACTOR = 0.95
    MIN_THRESHOLD = 0.25       # Never drop below this (avoid degenerate matches)
    MAX_THRESHOLD = 0.80       # Never exceed this (avoid missing real matches)

    def __init__(self):
        # item_name -> stats dict
        self._stats: dict[str, dict] = defaultdict(lambda: {
            "tp": 0,
            "fp": 0,
            "fn": 0,
            "detection_count": 0,
            "threshold": self.DEFAULT_THRESHOLD,
        })

    def record_true_positive(self, item_name: str):
        s = self._stats[item_name]
        s["tp"] += 1
        s["detection_count"] += 1
        self._maybe_update(item_name)

    def record_false_positive(self, item_name: str):
        s = self._stats[item_name]
        s["fp"] += 1
        s["detection_count"] += 1
        self._maybe_update(item_name)

    def record_false_negative(self, item_name: str):
        s = self._stats[item_name]
        s["fn"] += 1
        self._maybe_update(item_name)

    def _maybe_update(self, item_name: str):
        s = self._stats[item_name]
        if s["detection_count"] % self.UPDATE_INTERVAL == 0:
            self._recompute(item_name)

    def _recompute(self, item_name: str):
        s = self._stats[item_name]
        eps = 1e-6
        precision = s["tp"] / (s["tp"] + s["fp"] + eps)
        recall = s["tp"] / (s["tp"] + s["fn"] + eps)
        new_threshold = (precision + recall) / 2.0 * self.THRESHOLD_SCALING_FACTOR
        # Clamp to a sensible range so we don't become degenerate
        new_threshold = max(self.MIN_THRESHOLD, min(self.MAX_THRESHOLD, new_threshold))
        s["threshold"] = new_threshold

    def get_threshold(self, item_name: str) -> float:
        return self._stats[item_name]["threshold"]

    def get_stats(self, item_name: str) -> dict:
        return dict(self._stats[item_name])


# ---------------------------------------------------------------------------
# TemporalConfidenceScorer
# ---------------------------------------------------------------------------

class TemporalConfidenceScorer:
    """Maintain a per-item confidence score that rises when the item is seen
    and decays when it is not.

    confidence rules
    ----------------
    - Detected in frame  : confidence = min(1.0, confidence + 0.08)
    - Missed in frame    : confidence = max(0.0, confidence - 0.04)

    location priors
    ---------------
    - If item detected 5+ times in location X: location_prior[X] = 0.8
    - Old location priors decay daily: prior *= 0.95 per day
    """

    DETECT_INCREMENT = 0.08
    MISS_DECREMENT   = 0.04
    LOCATION_THRESHOLD = 5          # Detections needed before strong prior
    LOCATION_STRONG_PRIOR = 0.8
    LOCATION_DECAY_PER_DAY = 0.95   # Applied once per day

    def __init__(self):
        self._confidence: dict[str, float] = defaultdict(float)
        self._location_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self._location_priors: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        self._last_decay: dict[str, float] = defaultdict(lambda: time.time())

    def on_detected(self, item_name: str, location: str = "unknown"):
        self._confidence[item_name] = min(
            1.0, self._confidence[item_name] + self.DETECT_INCREMENT
        )
        self._location_counts[item_name][location] += 1
        self._update_location_prior(item_name, location)
        self._apply_time_decay(item_name)

    def on_missed(self, item_name: str):
        self._confidence[item_name] = max(
            0.0, self._confidence[item_name] - self.MISS_DECREMENT
        )
        self._apply_time_decay(item_name)

    def _update_location_prior(self, item_name: str, location: str):
        count = self._location_counts[item_name][location]
        if count >= self.LOCATION_THRESHOLD:
            self._location_priors[item_name][location] = self.LOCATION_STRONG_PRIOR
        else:
            # Weak prior proportional to count
            self._location_priors[item_name][location] = (
                count / self.LOCATION_THRESHOLD * self.LOCATION_STRONG_PRIOR
            )

    def _apply_time_decay(self, item_name: str):
        now = time.time()
        days_elapsed = (now - self._last_decay[item_name]) / 86400.0
        if days_elapsed >= 1.0:
            days = int(days_elapsed)
            decay = self.LOCATION_DECAY_PER_DAY ** days
            priors = self._location_priors[item_name]
            for loc in list(priors.keys()):
                priors[loc] *= decay
                if priors[loc] < 0.01:
                    del priors[loc]
            self._last_decay[item_name] = now

    def get_confidence(self, item_name: str) -> float:
        return self._confidence[item_name]

    def get_location_prior(self, item_name: str, location: str) -> float:
        return self._location_priors[item_name].get(location, 0.0)

    def get_all_location_priors(self, item_name: str) -> dict:
        """Return a plain-dict copy of all location priors for an item."""
        return dict(self._location_priors[item_name])

    def set_confidence(self, item_name: str, value: float):
        """Restore persisted confidence from DB."""
        self._confidence[item_name] = max(0.0, min(1.0, value))

    def set_location_priors(self, item_name: str, priors: dict):
        """Restore persisted location priors from DB."""
        self._location_priors[item_name] = defaultdict(float, priors)


# ---------------------------------------------------------------------------
# EnsembleMatcher
# ---------------------------------------------------------------------------

class EnsembleMatcher:
    """Combine AdaptiveFeatureExtractor, AdaptiveThresholdLearner, and
    TemporalConfidenceScorer to perform robust, adaptive item matching.

    Usage
    -----
    matcher = EnsembleMatcher()
    matcher.register_item("wallet", pil_or_bgr_image)
    matched_name, score = matcher.match(crop_image, detected_location="on table")
    """

    # Score boosts applied on top of raw cosine similarity
    TEMPORAL_BOOST_FACTOR = 0.1   # confidence_score * this → temporal boost
    LOCATION_BOOST_FACTOR = 0.08  # location_prior * this → location boost

    def __init__(self):
        self.extractor = AdaptiveFeatureExtractor()
        self.threshold_learner = AdaptiveThresholdLearner()
        self.confidence_scorer = TemporalConfidenceScorer()
        # item_name -> {features_per_scale: dict, ensemble_features: ndarray}
        self._items: dict[str, dict] = {}

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register_item(self, name: str, image):
        """Register *image* under *name*."""
        per_scale = self.extractor.extract_per_scale(image)
        ensemble  = self.extractor.extract(image)
        self._items[name] = {
            "features_per_scale": per_scale,
            "ensemble_features":  ensemble,
        }

    def remove_item(self, name: str):
        self._items.pop(name, None)

    # ------------------------------------------------------------------
    # Matching
    # ------------------------------------------------------------------

    def match(self, crop_image, detected_location: str = "unknown"):
        """Find the best matching registered item for *crop_image*.

        Returns
        -------
        (matched_name, final_score) where matched_name is None if no item
        exceeds its adaptive threshold.
        """
        if not self._items:
            return None, 0.0

        crop_per_scale = self.extractor.extract_per_scale(crop_image)

        best_name = None
        best_score = 0.0

        for name, item_data in self._items.items():
            # --- Multi-scale similarity ---
            scale_sims = []
            for scale, weight in zip(
                AdaptiveFeatureExtractor.SCALES,
                AdaptiveFeatureExtractor.SCALE_WEIGHTS,
            ):
                reg_feat  = item_data["features_per_scale"][scale]
                crop_feat = crop_per_scale[scale]
                sim = float(1.0 - cosine(crop_feat, reg_feat))
                scale_sims.append((sim, weight))

            # Weighted ensemble similarity
            total_weight = sum(w for _, w in scale_sims)
            ensemble_sim = sum(s * w for s, w in scale_sims) / total_weight

            # --- Temporal confidence boost ---
            confidence = self.confidence_scorer.get_confidence(name)
            temporal_boost = confidence * self.TEMPORAL_BOOST_FACTOR

            # --- Location prior boost ---
            location_prior = self.confidence_scorer.get_location_prior(
                name, detected_location
            )
            location_boost = location_prior * self.LOCATION_BOOST_FACTOR

            final_score = ensemble_sim + temporal_boost + location_boost

            # --- Adaptive threshold ---
            threshold = self.threshold_learner.get_threshold(name)

            if final_score > threshold and final_score > best_score:
                best_score = final_score
                best_name  = name

        # Update temporal confidence for all items
        for name in self._items:
            if name == best_name:
                self.confidence_scorer.on_detected(name, detected_location)
            else:
                self.confidence_scorer.on_missed(name)

        return best_name, best_score

    # ------------------------------------------------------------------
    # Feedback helpers (for adaptive threshold learning)
    # ------------------------------------------------------------------

    def feedback_true_positive(self, item_name: str):
        self.threshold_learner.record_true_positive(item_name)

    def feedback_false_positive(self, item_name: str):
        self.threshold_learner.record_false_positive(item_name)

    def feedback_false_negative(self, item_name: str):
        self.threshold_learner.record_false_negative(item_name)

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------

    def get_confidence(self, item_name: str) -> float:
        return self.confidence_scorer.get_confidence(item_name)

    def get_threshold(self, item_name: str) -> float:
        return self.threshold_learner.get_threshold(item_name)

    def restore_confidence(self, item_name: str, value: float):
        self.confidence_scorer.set_confidence(item_name, value)

    def restore_location_priors(self, item_name: str, priors: dict):
        self.confidence_scorer.set_location_priors(item_name, priors)

    def get_location_priors(self, item_name: str) -> dict:
        return self.confidence_scorer.get_all_location_priors(item_name)

    @property
    def registered_item_names(self):
        return list(self._items.keys())
