"""Stage 8 - mapping defects from image pixels to board coordinates.

For a pixel centre (u, v) with the board origin at (u0, v0) in the
lower-left corner and scale S (pixels per millimetre), the vertical sign
flips because image rows grow downwards:

    X = (u - u0) / S        Y = (v0 - v) / S        A = A_px / S^2
"""

from __future__ import annotations

from dataclasses import dataclass


from .settings import StationSettings


@dataclass
class BoardPoint:
    x_mm: float
    y_mm: float


def pixel_to_board(u: float, v: float, settings: StationSettings) -> BoardPoint:
    s = settings.scale_px_per_mm
    return BoardPoint(
        x_mm=(u - settings.origin_u_px) / s,
        y_mm=(settings.origin_v_px - v) / s,
    )


def area_px_to_mm2(area_px: float, settings: StationSettings) -> float:
    s = settings.scale_px_per_mm
    return area_px / (s * s)


def board_to_pixel(x_mm: float, y_mm: float, settings: StationSettings) -> tuple:
    s = settings.scale_px_per_mm
    return (
        settings.origin_u_px + x_mm * s,
        settings.origin_v_px - y_mm * s,
    )


def format_position(pt: BoardPoint) -> str:
    return f"({pt.x_mm:.2f}, {pt.y_mm:.2f}) mm"
