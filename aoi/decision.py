"""Stage 9 - severity assignment and board disposition.

Severity follows the project's disposition catalogue for milled boards:

    Critical : open circuit, short circuit  - electrical function at risk
    Warning  : mouse bite, spur             - spacing/annular ring erosion
    Minor    : spurious copper, pinhole     - cosmetic / residual risk

The PASS/FAIL recommendation is configurable. This software is a decision
support tool: it never releases a board on its own. Every disposition
requires a qualified human sign-off against the applicable acceptance
specification (IPC-A-600 Class 2 in this project).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from .classify import Detection

SEVERITY = {
    "open": "Critical",
    "short": "Critical",
    "mousebite": "Warning",
    "spur": "Warning",
    "spurious_copper": "Minor",
    "pinhole": "Minor",
}

SIGNOFF_NOTICE = (
    "Decision support output. Not an acceptance authority: a qualified inspector "
    "must review every defect and sign off the final disposition against the "
    "applicable specification before the board is released or scrapped."
)


@dataclass
class BoardDecision:
    disposition: str                 # PASS | FAIL | REVIEW
    critical_count: int
    warning_count: int
    minor_count: int
    severity_by_label: Dict[str, str]
    reasons: List[str]
    ipc_class: str
    signoff_required: bool = True
    notice: str = SIGNOFF_NOTICE


def decide(detections: List[Detection], settings) -> BoardDecision:
    sev_counts = {"Critical": 0, "Warning": 0, "Minor": 0}
    for d in detections:
        sev_counts[SEVERITY[d.label]] += 1
    reasons: List[str] = []
    disposition = "PASS"
    if settings.fail_on_critical and sev_counts["Critical"] > 0:
        disposition = "FAIL"
        reasons.append(
            f"{sev_counts['Critical']} critical defect(s): electrical continuity or isolation is affected"
        )
    elif sev_counts["Warning"] >= settings.fail_on_warning_count:
        disposition = "FAIL"
        reasons.append(
            f"{sev_counts['Warning']} warning-class defects reach the configured station limit"
        )
    elif sev_counts["Warning"] > 0 or sev_counts["Minor"] > 0:
        disposition = "REVIEW"
        reasons.append("only warning/minor defects present - inspector disposition required")
    else:
        reasons.append("no defects above the catalogued minimum area")
    return BoardDecision(
        disposition=disposition,
        critical_count=sev_counts["Critical"],
        warning_count=sev_counts["Warning"],
        minor_count=sev_counts["Minor"],
        severity_by_label={d.label: SEVERITY[d.label] for d in detections},
        reasons=reasons,
        ipc_class=settings.ipc_class,
        signoff_required=settings.require_human_signoff,
    )
