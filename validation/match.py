"""Validation helpers (Phase 12): IoU matching between predicted and
ground-truth boxes.

Matching rules (documented, configurable):
  * the case-study ablation table uses IoU >= 0.50 on reporting boxes,
    class-agnostic for Detection F1 and class-aware for Six-class F1;
  * the original DeepPCB benchmark uses same-class matching at IoU > 0.33 -
    any comparison between studies must use the same rule (spec, Phase 12).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Tuple


def iou(a: Sequence[float], b: Sequence[float]) -> float:
    """Intersection-over-union of two boxes (x1, y1, x2, y2)."""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    union = ((ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter)
    return inter / union if union > 0 else 0.0


def expand_box(box: Tuple[int, int, int, int], margin: int) -> Tuple[int, int, int, int]:
    x1, y1, x2, y2 = box
    return (max(0, x1 - margin), max(0, y1 - margin), x2 + margin, y2 + margin)


@dataclass
class DetectionMetrics:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    mean_iou: float = 0.0
    ious: List[float] = field(default_factory=list)

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if (self.tp + self.fp) else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if (self.tp + self.fn) else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0

    def as_dict(self) -> Dict:
        return {"tp": self.tp, "fp": self.fp, "fn": self.fn,
                "precision": round(self.precision, 4),
                "recall": round(self.recall, 4),
                "f1": round(self.f1, 4),
                "mean_iou": round(self.mean_iou, 4)}


def match_boxes(preds: List[dict], gts: List[dict], iou_threshold: float = 0.50,
                class_aware: bool = True,
                report_margin_px: int = 0) -> DetectionMetrics:
    """Greedy IoU matching by descending IoU.

    preds: dicts with {"bbox", "defect_class"} (register rows or candidates)
    gts:   dicts with {"bbox", "defect_class"}
    When ``report_margin_px`` > 0 the predicted boxes are expanded by that
    margin before IoU (the platform's reporting-box convention).
    """
    pairs: List[Tuple[float, int, int]] = []
    for pi, p in enumerate(preds):
        pb = expand_box(p["bbox"], report_margin_px) if report_margin_px else p["bbox"]
        for gi, g in enumerate(gts):
            v = iou(pb, g["bbox"])
            if v >= iou_threshold and (not class_aware or
                                       p["defect_class"] == g["defect_class"]):
                pairs.append((v, pi, gi))
    pairs.sort(reverse=True)
    used_p, used_g = set(), set()
    ious: List[float] = []
    for v, pi, gi in pairs:
        if pi in used_p or gi in used_g:
            continue
        used_p.add(pi)
        used_g.add(gi)
        ious.append(v)
    m = DetectionMetrics(tp=len(used_p), fp=len(preds) - len(used_p),
                         fn=len(gts) - len(used_g))
    m.ious = ious
    m.mean_iou = sum(ious) / len(ious) if ious else 0.0
    return m
