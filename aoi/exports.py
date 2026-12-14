"""Register and per-inspection exports (CSV, JSON, visual PDF with sign-off block)."""

from __future__ import annotations

import csv
import io
import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape as _xml_escape

_PDF_AVAILABLE = True
try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Image as RLImage,
        KeepTogether,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )
except Exception:  # pragma: no cover
    _PDF_AVAILABLE = False


def register_to_csv(rows: List[Any]) -> str:
    """Serialize a defect register (RegisterRow list or list of dicts) to CSV."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "id", "defect", "severity", "copper", "count_ref_to_test",
        "x_mm", "y_mm", "area_mm2", "iou_vs_annotation",
    ])
    for r in rows:
        if isinstance(r, dict):
            w.writerow([
                r.get("id", ""), r.get("defect", ""), r.get("severity", ""),
                r.get("copper", ""), r.get("count", ""),
                r.get("x_mm", ""), r.get("y_mm", ""), r.get("area_mm2", ""),
                "" if r.get("iou") is None else r.get("iou"),
            ])
        else:
            w.writerow([
                r.id, r.defect, r.severity, r.copper, r.count,
                r.x_mm, r.y_mm, r.area_mm2, "" if r.iou is None else r.iou,
            ])
    return buf.getvalue()


def register_to_json(rows: List[Any]) -> str:
    """Serialize a defect register to formatted JSON."""
    out = []
    for r in rows:
        if isinstance(r, dict):
            out.append(r)
        else:
            out.append({
                "id": r.id, "defect": r.defect, "severity": r.severity,
                "copper": r.copper, "count": r.count,
                "x_mm": r.x_mm, "y_mm": r.y_mm, "area_mm2": r.area_mm2,
                "iou": r.iou, "evidence": list(r.evidence),
            })
    return json.dumps(out, indent=2)


def _scaled_rl_image_from_bytes(raw: bytes, max_w_mm: float, max_h_mm: float):
    import cv2
    import numpy as np

    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return None
    ih, iw = img.shape[:2]
    if iw <= 0 or ih <= 0:
        return None
    # Re-encode cleanly to PNG/JPEG in memory so ReportLab never trips on exotic subformats
    ok, enc = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    if not ok:
        return None
    scale = min((max_w_mm * mm) / iw, (max_h_mm * mm) / ih)
    return RLImage(io.BytesIO(enc.tobytes()), width=iw * scale, height=ih * scale)


def _scaled_rl_image(path: str, max_w_mm: float, max_h_mm: float):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        return _scaled_rl_image_from_bytes(fh.read(), max_w_mm, max_h_mm)


def _image_grid(
    items: List[Tuple[Any, str]],
    small_style: Any,
    col_w_mm: float = 88.0,
) -> Optional[Any]:
    if not items:
        return None
    grid_rows: List[List[Any]] = []
    for i in range(0, len(items), 2):
        pair = items[i:i + 2]
        img_row: List[Any] = []
        cap_row: List[Any] = []
        for im, lbl in pair:
            img_row.append(im if im is not None else "")
            cap_row.append(Paragraph(_xml_escape(lbl), small_style))
        while len(img_row) < 2:
            img_row.append("")
            cap_row.append("")
        grid_rows.append(img_row)
        grid_rows.append(cap_row)
    gt = Table(grid_rows, colWidths=[col_w_mm * mm, col_w_mm * mm])
    gt.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return gt


def inspection_pdf_bytes_from_payload(
    payload: Dict[str, Any],
    stages_dir: Optional[str] = None,
    embedded_images: Optional[Dict[str, bytes]] = None,
) -> bytes:
    """Build a visual per-board inspection PDF in memory (stateless, zero disk writes).

    ``embedded_images`` may contain raw PNG/JPEG bytes keyed by:
      - ``reference``: uploaded Original KiCad / Golden Reference board
      - ``inspection``: uploaded Result / Manufactured board
      - ``stage_0``, ``stage_3``, ``stage_5``, ``stage_9``: pipeline stage frames
      - ``zoom_gallery``: Figure 9 microscopic defect zoom gallery
    When ``stages_dir`` is provided, stage and zoom images fall back to files on disk.
    """
    if not _PDF_AVAILABLE:
        raise RuntimeError("reportlab is required for the inspection PDF export")

    imgs = embedded_images or {}
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "aoi_title", parent=styles["Title"], fontSize=17, leading=21,
        textColor=colors.HexColor("#0f172a"), alignment=0, spaceAfter=2,
    )
    h2 = ParagraphStyle(
        "aoi_h2", parent=styles["Heading2"], fontSize=11.5,
        spaceBefore=9, spaceAfter=4, textColor=colors.HexColor("#0f172a"),
    )
    body = ParagraphStyle("aoi_body", parent=styles["BodyText"], fontSize=8.8, leading=12)
    small = ParagraphStyle(
        "aoi_small", parent=styles["BodyText"], fontSize=7.5, leading=10,
        textColor=colors.HexColor("#475569"),
    )
    cell_style = ParagraphStyle(
        "aoi_cell", parent=styles["BodyText"], fontSize=7.2, leading=9.2,
        textColor=colors.HexColor("#1e293b"),
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=14 * mm, rightMargin=14 * mm,
        topMargin=13 * mm, bottomMargin=13 * mm,
    )
    story: List[Any] = []

    run_id = _xml_escape(str(payload.get("run_id", "n/a")))
    sample_id = _xml_escape(str(payload.get("sample_id", "n/a")))
    dec = payload.get("decision") or {}
    align_info = payload.get("alignment") or {}
    pre_info = payload.get("prealign") or {}
    counts = dec.get("counts") or {}
    disp = str(dec.get("disposition", "REVIEW"))
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    mode_lbl = "Stateless Live Mode (0 DB writes)" if payload.get("stateless") else "Recorded Station Run"

    story.append(Paragraph("Smart PCB AOI — Optical Inspection Report", title_style))
    story.append(Paragraph(
        f"Run ID: <b>{run_id}</b> &nbsp;|&nbsp; Sample: <b>{sample_id}</b> &nbsp;|&nbsp; "
        f"Mode: <b>{_xml_escape(mode_lbl)}</b> &nbsp;|&nbsp; Generated: {ts}",
        small,
    ))
    story.append(Spacer(1, 3 * mm))

    disp_color = "#b91c1c" if disp == "FAIL" else ("#b45309" if disp == "REVIEW" else "#166534")
    disp_bg = "#fef2f2" if disp == "FAIL" else ("#fffbeb" if disp == "REVIEW" else "#f0fdf4")
    banner = Table(
        [[
            Paragraph(
                f"<font color='{disp_color}'><b>ADVISORY DISPOSITION: {_xml_escape(disp)}</b></font><br/>"
                f"<font size='8' color='#334155'>Reference: <b>{_xml_escape(str(dec.get('ipc_class', 'IPC-A-600 Class 2')))}</b>"
                f" &nbsp;|&nbsp; Critical: <b>{counts.get('Critical', 0)}</b>"
                f" &nbsp;|&nbsp; Warning: <b>{counts.get('Warning', 0)}</b>"
                f" &nbsp;|&nbsp; Minor: <b>{counts.get('Minor', 0)}</b></font>",
                body,
            )
        ]],
        colWidths=[182 * mm],
    )
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(disp_bg)),
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor(disp_color)),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(banner)
    story.append(Spacer(1, 2.5 * mm))

    # Telemetry summary strip
    pre_method = _xml_escape(str(pre_info.get("method") or align_info.get("method") or "n/a"))
    rmse_val = align_info.get("rmse_px", "n/a")
    pol_val = _xml_escape(str(pre_info.get("detected_polarity") or "auto"))
    total_ms = payload.get("total_ms", "n/a")
    meta_tbl = Table(
        [
            ["Alignment", "Registration RMSE", "Copper Polarity", "Latency"],
            [
                f"{pre_method} (accepted={align_info.get('accepted', False)})",
                f"{rmse_val} px (gate: 2.5 px)",
                pol_val,
                f"{total_ms} ms",
            ],
        ],
        colWidths=[58 * mm, 46 * mm, 38 * mm, 40 * mm],
    )
    meta_tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(meta_tbl)
    story.append(Spacer(1, 2 * mm))

    for reason in dec.get("reasons", []):
        story.append(Paragraph(f"• {_xml_escape(str(reason))}", body))
    notice = str(dec.get("notice", ""))
    if notice:
        story.append(Spacer(1, 1.5 * mm))
        story.append(Paragraph(f"<i>{_xml_escape(notice)}</i>", small))

    # Helper to load image bytes from embedded dict or stages_dir fallback
    def _load_im(key: str, filename: Optional[str], max_w: float, max_h: float):
        if key in imgs and imgs[key]:
            return _scaled_rl_image_from_bytes(imgs[key], max_w, max_h)
        if stages_dir and filename:
            return _scaled_rl_image(os.path.join(stages_dir, filename), max_w, max_h)
        return None

    # Section 1: Uploaded Input Boards (Original KiCad / Reference vs Result Board)
    input_items: List[Tuple[Any, str]] = []
    ref_im = _load_im("reference", None, 86, 68)
    if ref_im is not None:
        input_items.append((ref_im, "Original KiCad / Golden Reference Board"))
    tst_im = _load_im("inspection", None, 86, 68)
    if tst_im is not None:
        input_items.append((tst_im, "Manufactured / Result Board (Uploaded)"))
    if input_items:
        story.append(Paragraph("Input Board Images (Reference vs Result)", h2))
        gt_in = _image_grid(input_items, small, col_w_mm=90.0)
        if gt_in is not None:
            story.append(gt_in)

    # Section 2: Key Audit & Detection Stages (Stage 5 Diff + Stage 9 Detections, plus 0/3 if present)
    stage_specs = [
        ("stage_5", "stage_5.png", "Stage 5 — Directional Difference (Red=Missing, Cyan=Extra)"),
        ("stage_9", "stage_9.png", "Stage 9 — Aligned Board with Numbered Defect Zones"),
    ]
    if not input_items:
        stage_specs = [
            ("stage_0", "stage_0.png", "Stage 0 — Golden Reference"),
            ("stage_3", "stage_3.png", "Stage 3 — Subpixel Registration"),
        ] + stage_specs
    stage_items: List[Tuple[Any, str]] = []
    for k, fn, lbl in stage_specs:
        im = _load_im(k, fn, 86, 74)
        if im is not None:
            stage_items.append((im, lbl))
    if stage_items:
        story.append(Paragraph("Inspection Visual Analysis (Difference & Detections)", h2))
        gt_st = _image_grid(stage_items, small, col_w_mm=90.0)
        if gt_st is not None:
            story.append(gt_st)

    # Section 3: Figure 9 Microscopic Zoom Gallery (keep heading attached to image)
    zoom_im = _load_im("zoom_gallery", "zoom_gallery.png", 180, 120)
    if zoom_im is not None:
        story.append(KeepTogether([
            Paragraph("Microscopic Zoom Gallery (Figure 9 — Detected Defect Classes)", h2),
            zoom_im,
        ]))

    # Section 4: Defect Register Table with Classification Evidence
    reg = payload.get("register") or []
    story.append(Paragraph(f"Detected Defect Register ({len(reg)} defect(s))", h2))
    if reg:
        rows: List[List[Any]] = [[
            "ID", "Class", "Severity", "Copper", "N ref→test",
            "X (mm)", "Y (mm)", "Area (mm²)", "Classification Evidence",
        ]]
        sev_styles: List[Tuple[Any, ...]] = []
        for idx, r in enumerate(reg, start=1):
            ev_list = r.get("evidence") or []
            ev_txt = "; ".join(str(x) for x in ev_list[:2]) if ev_list else "-"
            sev = str(r.get("severity", ""))
            rows.append([
                str(r.get("id", idx)),
                str(r.get("defect", "")),
                sev,
                str(r.get("copper", "")),
                str(r.get("count", "")),
                f"{float(r.get('x_mm', 0.0)):.2f}",
                f"{float(r.get('y_mm', 0.0)):.2f}",
                f"{float(r.get('area_mm2', 0.0)):.3f}",
                Paragraph(_xml_escape(ev_txt), cell_style),
            ])
            if sev == "Critical":
                sev_styles.append(("TEXTCOLOR", (2, idx), (2, idx), colors.HexColor("#b91c1c")))
                sev_styles.append(("FONTNAME", (2, idx), (2, idx), "Helvetica-Bold"))
            elif sev == "Warning":
                sev_styles.append(("TEXTCOLOR", (2, idx), (2, idx), colors.HexColor("#b45309")))
                sev_styles.append(("FONTNAME", (2, idx), (2, idx), "Helvetica-Bold"))

        t = Table(
            rows,
            colWidths=[8 * mm, 24 * mm, 15 * mm, 12 * mm, 16 * mm, 14 * mm, 14 * mm, 17 * mm, 62 * mm],
            repeatRows=1,
        )
        t.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.3),
            ("ALIGN", (0, 0), (7, -1), "CENTER"),
            ("ALIGN", (8, 1), (8, -1), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            *sev_styles,
        ]))
        story.append(t)
    else:
        msg = (
            "Registration did not pass the RMSE gate — board flagged for REVIEW / recapture."
            if disp == "REVIEW"
            else "No defects reported above the configured minimum area — board reads PASS."
        )
        story.append(Paragraph(msg, body))

    # Section 5: Mandatory Human Sign-Off
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph("Mandatory Human Sign-Off", h2))
    story.append(Paragraph(
        "This software is a decision-support tool, not an independent acceptance authority. "
        "Final acceptance, rework, or rejection requires a qualified inspector to review every "
        "defect and verify electrical continuity and physical specifications.", body,
    ))
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph(
        "Inspector: ______________________   Disposition: [ ] ACCEPT  [ ] REWORK  [ ] REJECT", body,
    ))
    story.append(Spacer(1, 3.5 * mm))
    story.append(Paragraph(
        "Date: ______________   Signature: _______________________________", body,
    ))

    doc.build(story)
    return buf.getvalue()


def inspection_pdf_from_payload(
    payload: Dict[str, Any],
    stages_dir: Optional[str] = None,
    out_path: str = "inspection_report.pdf",
    embedded_images: Optional[Dict[str, bytes]] = None,
) -> str:
    """Build a per-board inspection PDF and write it to ``out_path``."""
    pdf_bytes = inspection_pdf_bytes_from_payload(
        payload, stages_dir=stages_dir, embedded_images=embedded_images
    )
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as fh:
        fh.write(pdf_bytes)
    return out_path


def inspection_pdf(
    result,
    run_id: str = "inspection",
    sample_id: str = "board",
    stages_dir: Optional[str] = None,
    out_path: str = "inspection_report.pdf",
) -> str:
    """Convenience wrapper accepting an InspectionResult object directly."""
    from .register import build_register, order_register

    ordered = order_register(result.detections)
    rows = build_register(result.detections)
    for i, det in enumerate(ordered, start=1):
        rows[i - 1].evidence = det.evidence
    payload = {
        "run_id": run_id,
        "sample_id": sample_id,
        "total_ms": round(result.total_ms, 1),
        "alignment": {
            "method": result.alignment.method,
            "rmse_px": round(result.alignment.rmse_px, 3) if result.alignment.rmse_px is not None else None,
            "accepted": result.alignment.accepted,
        },
        "decision": {
            "disposition": result.decision.disposition,
            "counts": {
                "Critical": result.decision.critical_count,
                "Warning": result.decision.warning_count,
                "Minor": result.decision.minor_count,
            },
            "reasons": result.decision.reasons,
            "ipc_class": result.decision.ipc_class,
            "notice": result.decision.notice,
        },
        "register": [
            {
                "id": r.id, "defect": r.defect, "severity": r.severity,
                "copper": r.copper, "count": r.count,
                "x_mm": r.x_mm, "y_mm": r.y_mm, "area_mm2": r.area_mm2,
                "iou": r.iou, "evidence": list(r.evidence),
            }
            for r in rows
        ],
    }
    return inspection_pdf_from_payload(payload, stages_dir=stages_dir, out_path=out_path)
