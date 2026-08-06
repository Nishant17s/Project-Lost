"""
Performance tracker for the Adaptive Multi-Feature Ensemble Learning system.

Tracks precision, recall, and F1-score per item and globally, providing
metrics that can be used to validate patent claims about accuracy improvement.
"""

import time
from collections import defaultdict
from typing import Optional


class PerformanceTracker:
    """Track detection performance metrics per item and globally.

    Metrics tracked
    ---------------
    - True Positives  (TP): correctly matched detections
    - False Positives (FP): detections matched to wrong item
    - False Negatives (FN): registered items not detected when present
    - Precision, Recall, F1-score
    """

    def __init__(self):
        # item_name -> metric counters
        self._counters: dict[str, dict] = defaultdict(lambda: {
            "tp": 0,
            "fp": 0,
            "fn": 0,
            "detection_latency_ms": [],
        })
        self._session_start = time.time()

    # ------------------------------------------------------------------
    # Event recording
    # ------------------------------------------------------------------

    def record_true_positive(self, item_name: str, latency_ms: Optional[float] = None):
        """Record a confirmed correct match."""
        c = self._counters[item_name]
        c["tp"] += 1
        if latency_ms is not None:
            c["detection_latency_ms"].append(latency_ms)

    def record_false_positive(self, item_name: str, latency_ms: Optional[float] = None):
        """Record a match that was incorrect (user-rejected)."""
        c = self._counters[item_name]
        c["fp"] += 1
        if latency_ms is not None:
            c["detection_latency_ms"].append(latency_ms)

    def record_false_negative(self, item_name: str):
        """Record a case where the item was present but not detected."""
        self._counters[item_name]["fn"] += 1

    # ------------------------------------------------------------------
    # Per-item metrics
    # ------------------------------------------------------------------

    def precision(self, item_name: str) -> float:
        c = self._counters[item_name]
        denom = c["tp"] + c["fp"]
        return c["tp"] / denom if denom > 0 else 0.0

    def recall(self, item_name: str) -> float:
        c = self._counters[item_name]
        denom = c["tp"] + c["fn"]
        return c["tp"] / denom if denom > 0 else 0.0

    def f1_score(self, item_name: str) -> float:
        p = self.precision(item_name)
        r = self.recall(item_name)
        denom = p + r
        return 2 * p * r / denom if denom > 0 else 0.0

    def avg_latency_ms(self, item_name: str) -> float:
        lats = self._counters[item_name]["detection_latency_ms"]
        return sum(lats) / len(lats) if lats else 0.0

    def item_summary(self, item_name: str) -> dict:
        c = self._counters[item_name]
        return {
            "item": item_name,
            "tp": c["tp"],
            "fp": c["fp"],
            "fn": c["fn"],
            "precision": round(self.precision(item_name), 4),
            "recall":    round(self.recall(item_name), 4),
            "f1_score":  round(self.f1_score(item_name), 4),
            "avg_latency_ms": round(self.avg_latency_ms(item_name), 2),
        }

    # ------------------------------------------------------------------
    # Global / aggregate metrics
    # ------------------------------------------------------------------

    def global_summary(self) -> dict:
        """Macro-averaged metrics across all tracked items."""
        items = list(self._counters.keys())
        if not items:
            return {
                "items_tracked": 0,
                "macro_precision": 0.0,
                "macro_recall": 0.0,
                "macro_f1": 0.0,
                "total_tp": 0,
                "total_fp": 0,
                "total_fn": 0,
                "session_duration_s": round(time.time() - self._session_start, 1),
            }

        total_tp = sum(self._counters[i]["tp"] for i in items)
        total_fp = sum(self._counters[i]["fp"] for i in items)
        total_fn = sum(self._counters[i]["fn"] for i in items)

        macro_precision = sum(self.precision(i) for i in items) / len(items)
        macro_recall    = sum(self.recall(i)    for i in items) / len(items)
        denom = macro_precision + macro_recall
        macro_f1 = (
            2 * macro_precision * macro_recall / denom if denom > 0 else 0.0
        )

        return {
            "items_tracked":    len(items),
            "macro_precision":  round(macro_precision, 4),
            "macro_recall":     round(macro_recall, 4),
            "macro_f1":         round(macro_f1, 4),
            "total_tp":         total_tp,
            "total_fp":         total_fp,
            "total_fn":         total_fn,
            "session_duration_s": round(time.time() - self._session_start, 1),
        }

    def all_items_summary(self) -> list:
        """Return per-item summary for all tracked items."""
        return [self.item_summary(name) for name in self._counters]

    # ------------------------------------------------------------------
    # Reset
    # ------------------------------------------------------------------

    def reset(self, item_name: Optional[str] = None):
        """Reset counters for *item_name* or all items if None."""
        if item_name:
            if item_name in self._counters:
                del self._counters[item_name]
        else:
            self._counters.clear()
            self._session_start = time.time()
