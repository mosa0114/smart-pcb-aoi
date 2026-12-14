"""Defect register assembly and export helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .classify import Detection
from .decision import SEVERITY


@dataclass
class RegisterRow:
    id: int
    defect: str
    severity: str
    copper: str
    count: str
    x_mm: float
    y_mm: float
    area_mm2: float
    iou: Optional[float] = None
    evidence: List[str] = field(default_factory=list)


def order_register(detections: List[Detection]) -> List[Detection]:
    """Register ordering: Critical -> Warning -> Minor, X ascending within a class."""
    rank = {"Critical": 0, "Warning": 1, "Minor": 2}
    return sorted(
        detections,
        key=lambda d: (rank[SEVERITY[d.label]], d.x_mm),
    )


def build_register(detections: List[Detection], matched_iou: Optional[dict] = None) -> List[RegisterRow]:
    matched_iou = matched_iou or {}
    rows: List[RegisterRow] = []
    for i, det in enumerate(order_register(detections), start=1):
        rows.append(
            RegisterRow(
                id=i,
                defect=det.label,
                severity=SEVERITY[det.label],
                copper=det.copper,
                count=det.count_change,
                x_mm=round(det.x_mm, 2),
                y_mm=round(det.y_mm, 2),
                area_mm2=round(det.area_mm2, 3),
                iou=matched_iou.get(i),
                evidence=list(det.evidence),
            )
        )
    return rows
