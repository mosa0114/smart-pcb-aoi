# Phase 10 - Decision Logic and Mandatory Sign-Off

## Six defect classes and severity

| Class | Direction | Effect on connectivity | Severity |
|---|---|---|---|
| Open circuit | Loss | Breaks a conductor (1 -> 2) | Critical |
| Short circuit | Gain | Joins two conductors (2 -> 1) | Critical |
| Mouse bite | Loss | Unchanged (1 -> 1), bites into the edge | Warning |
| Spur | Gain | Unchanged (1 -> 1), extends beyond the edge | Warning |
| Pinhole | Loss | Gap fully surrounded by copper (1 -> 1) | Minor |
| Spurious copper | Gain | Spot fully surrounded by insulation (0 -> 1) | Minor |

When the component count is unchanged, the ring test separates the boundary
pairs: a loss fully enclosed by copper is a pinhole, a loss open to the boundary
is a mouse bite; a gain fully surrounded by insulation is spurious copper, a
gain attached to one conductor is a spur. Window topology counts (case-study
rule) resolve opens (1 -> 2) and shorts (2 -> 1), including bridges between two
legs of the same net, which the tight counting window still shows as 2 -> 1.
A neck-opening test treats copper necks of <= 3 px as severed so that machined
cuts leaving a scan thread still classify as opens.

## Board-level decision rule

Configured per station in `decision.*` (never hard-coded):

- `rule: fail_if_severity` with `fail_severity: Critical` - default; FAIL if at
  least one defect of the configured severity is present.
- `rule: fail_if_count` with `fail_class_count: {"short_circuit": 2, ...}` -
  FAIL if any class reaches its count limit.

The reference standard is displayed as a **changeable label** (demo:
`IPC-A-600 Class 2`), never as a hard-coded acceptance determination.

## Mandatory disclaimer

Every output (dashboard banner, defect register, CSV/JSON, per-board PDF report)
carries this statement:

> This decision is the output of a pre-configured automatic rule. Final
> acceptance/rejection requires sign-off by a qualified inspector applying the
> full board specification and documented acceptance criteria.

The per-board PDF additionally prints a signature block (inspector / date /
signature).

## What the tool does not decide

- **Root cause.** Whether a defect came from an uneven board height, an
  incorrect Z setting, tool wear, vibration or poor clamping requires physical
  inspection of the board and the cutting tool.
- **Acceptance.** A PASS/FAIL label on screen is not an acceptance
  determination; the applicable board specification, documented acceptance
  criteria and calibrated measurements must be applied formally.
- **Electrical impact.** Detected opens/shorts must be confirmed with a
  continuity test before any automated decision is adopted as a reference
  (Phase 12 field-trial plan).
