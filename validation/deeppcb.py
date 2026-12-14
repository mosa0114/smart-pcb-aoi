"""DeepPCB dataset access: test split loading and annotation parsing."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import numpy as np

CLASS_NAMES = {1: "open", 2: "short", 3: "mousebite", 4: "spur", 5: "spurious_copper", 6: "pinhole"}


@dataclass
class Sample:
    sample_id: str
    ref: np.ndarray          # template (defect-free) grayscale image
    test: np.ndarray         # defective test grayscale image
    gt_boxes: List[Tuple[int, int, int, int]]   # x, y, w, h
    gt_classes: List[int]


def load_split_list(split_file: str) -> List[Tuple[str, str]]:
    """Parse a DeepPCB split file (image path, annotation path) pairs."""
    pairs: List[Tuple[str, str]] = []
    with open(split_file) as fh:
        for line in fh:
            parts = line.split()
            if len(parts) != 2:
                continue
            pairs.append((parts[0], parts[1]))
    return pairs


def load_sample(dataset_root: str, image_rel: str, ann_rel: str) -> Optional[Sample]:
    """Load one image pair plus its annotation.

    The repo stores images as <id>_test.jpg / <id>_temp.jpg while the split
    files reference <id>.jpg; both layouts are resolved here.
    """
    img_path = os.path.join(dataset_root, "PCBData", image_rel)
    if not os.path.exists(img_path):
        alt = image_rel.replace(".jpg", "_test.jpg")
        img_path = os.path.join(dataset_root, "PCBData", alt)
        if not os.path.exists(img_path):
            return None
    base = os.path.basename(image_rel)[:-4]
    group_dir = os.path.dirname(img_path)
    temp_path = os.path.join(group_dir, f"{base}_temp.jpg")
    if not os.path.exists(temp_path):
        temp_path = img_path.replace("_test.jpg", "_temp.jpg")
    ref = cv2.imread(temp_path, cv2.IMREAD_GRAYSCALE)
    test = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
    if ref is None or test is None:
        return None

    ann_path = os.path.join(dataset_root, "PCBData", ann_rel)
    gt_boxes: List[Tuple[int, int, int, int]] = []
    gt_classes: List[int] = []
    if os.path.exists(ann_path):
        with open(ann_path) as fh:
            for line in fh:
                parts = line.replace(",", " ").split()
                if len(parts) != 5:
                    continue
                x1, y1, x2, y2, t = map(int, parts[:5])
                gt_boxes.append((x1, y1, x2 - x1, y2 - y1))
                gt_classes.append(t)
    return Sample(
        sample_id=base,
        ref=ref,
        test=test,
        gt_boxes=gt_boxes,
        gt_classes=gt_classes,
    )


def iter_split_samples(dataset_root: str, split_name: str = "test", limit: Optional[int] = None):
    split = os.path.join(dataset_root, "PCBData", f"{split_name}.txt")
    for i, (img_rel, ann_rel) in enumerate(load_split_list(split)):
        if limit is not None and i >= limit:
            break
        sample = load_sample(dataset_root, img_rel, ann_rel)
        if sample is not None:
            yield sample


def iter_test_samples(dataset_root: str, limit: Optional[int] = None):
    yield from iter_split_samples(dataset_root, "test", limit)


def iter_train_samples(dataset_root: str, limit: Optional[int] = None):
    yield from iter_split_samples(dataset_root, "trainval", limit)
