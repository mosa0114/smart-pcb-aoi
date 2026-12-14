"""Greedy IoU matching between detections and ground-truth boxes."""

from __future__ import annotations

from typing import List, Optional, Tuple


def iou(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def greedy_match(
    det_boxes: List[Tuple[int, int, int, int]],
    gt_boxes: List[Tuple[int, int, int, int]],
    iou_threshold: float = 0.5,
    require_same_class: bool = False,
    det_classes: Optional[List[int]] = None,
    gt_classes: Optional[List[int]] = None,
) -> Tuple[List[Tuple[int, int, float]], List[int], List[int]]:
    """Greedy best-IoU matching.

    Returns (matches, unmatched_det, unmatched_gt) where matches are
    (det_idx, gt_idx, iou) sorted by descending IoU. With
    require_same_class a match additionally needs identical class ids.
    """
    pairs: List[Tuple[float, int, int]] = []
    for di, db in enumerate(det_boxes):
        for gi, gb in enumerate(gt_boxes):
            if require_same_class:
                if det_classes is None or gt_classes is None:
                    raise ValueError("class lists required for class-aware matching")
                if det_classes[di] != gt_classes[gi]:
                    continue
            v = iou(db, gb)
            if v >= iou_threshold:
                pairs.append((v, di, gi))
    pairs.sort(reverse=True)
    used_d, used_g, matches = set(), set(), []
    for v, di, gi in pairs:
        if di in used_d or gi in used_g:
            continue
        used_d.add(di)
        used_g.add(gi)
        matches.append((di, gi, float(v)))
    unmatched_det = [i for i in range(len(det_boxes)) if i not in used_d]
    unmatched_gt = [i for i in range(len(gt_boxes)) if i not in used_g]
    return matches, unmatched_det, unmatched_gt
