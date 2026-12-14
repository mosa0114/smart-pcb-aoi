"""SQLite storage (Phase 11: database).

Stores reference/inspection records, their defects and the calibration
settings per hardware station.  SQLite keeps the reference implementation
self-contained; the schema maps 1:1 onto PostgreSQL for production use.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from typing import List, Optional

_SCHEMA = """
CREATE TABLE IF NOT EXISTS stations (
    station_id   TEXT PRIMARY KEY,
    design_name  TEXT,
    settings_json TEXT NOT NULL,
    updated_utc  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inspections (
    inspection_id TEXT PRIMARY KEY,
    timestamp_utc TEXT NOT NULL,
    station_id    TEXT NOT NULL,
    design_name   TEXT,
    ref_path      TEXT,
    test_path     TEXT,
    decision      TEXT,
    standard_label TEXT,
    rule_summary  TEXT,
    rejected      INTEGER DEFAULT 0,
    reject_reason TEXT,
    total_ms      REAL,
    timings_json  TEXT,
    alignment_json TEXT,
    counts_json   TEXT,
    settings_json TEXT,
    stages_dir    TEXT
);
CREATE TABLE IF NOT EXISTS defects (
    inspection_id TEXT NOT NULL,
    defect_id     INTEGER NOT NULL,
    defect_class  TEXT NOT NULL,
    severity      TEXT NOT NULL,
    direction     TEXT NOT NULL,
    connectivity  TEXT,
    u_px          REAL,
    v_px          REAL,
    x_mm          REAL,
    y_mm          REAL,
    area_mm2      REAL,
    iou           REAL,
    bbox_json     TEXT,
    PRIMARY KEY (inspection_id, defect_id),
    FOREIGN KEY (inspection_id) REFERENCES inspections(inspection_id)
);
"""


class AOIDatabase:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        # FastAPI executes sync endpoints in a worker thread pool; share one
        # connection guarded by a lock.
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    # ------------------------------------------------------------ stations --
    def upsert_station(self, station_id: str, design_name: str,
                       settings_json: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO stations(station_id, design_name, settings_json, updated_utc) "
                "VALUES (?,?,?,?) ON CONFLICT(station_id) DO UPDATE SET "
                "design_name=excluded.design_name, settings_json=excluded.settings_json, "
                "updated_utc=excluded.updated_utc",
                (station_id, design_name, settings_json,
                 datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")))
            self._conn.commit()

    def get_station_settings(self, station_id: str) -> Optional[str]:
        with self._lock:
            row = self._conn.execute(
                "SELECT settings_json FROM stations WHERE station_id=?",
                (station_id,)).fetchone()
        return row["settings_json"] if row else None

    def list_stations(self) -> List[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT station_id, design_name, updated_utc FROM stations").fetchall()
        return [dict(r) for r in rows]

    # --------------------------------------------------------- inspections --
    def insert_inspection(self, rec: dict) -> None:
        with self._lock:
            self._conn.execute(
            "INSERT INTO inspections(inspection_id, timestamp_utc, station_id, "
            "design_name, ref_path, test_path, decision, standard_label, rule_summary, "
            "rejected, reject_reason, total_ms, timings_json, alignment_json, "
            "counts_json, settings_json, stages_dir) "
            "VALUES (:inspection_id,:timestamp_utc,:station_id,:design_name,:ref_path,"
            ":test_path,:decision,:standard_label,:rule_summary,:rejected,:reject_reason,"
            ":total_ms,:timings_json,:alignment_json,:counts_json,:settings_json,:stages_dir)",
            {
                "inspection_id": rec["inspection_id"],
                "timestamp_utc": rec["timestamp_utc"],
                "station_id": rec["station_id"],
                "design_name": rec.get("design_name", ""),
                "ref_path": rec.get("ref_path", ""),
                "test_path": rec.get("test_path", ""),
                "decision": rec.get("decision"),
                "standard_label": rec.get("standard_label"),
                "rule_summary": rec.get("rule_summary"),
                "rejected": 1 if rec.get("rejected") else 0,
                "reject_reason": rec.get("reject_reason", ""),
                "total_ms": rec.get("total_ms", 0.0),
                "timings_json": json.dumps(rec.get("timings_ms", {})),
                "alignment_json": json.dumps(rec.get("alignment", {})),
                "counts_json": json.dumps(rec.get("counts", {})),
                "settings_json": json.dumps(rec.get("settings_snapshot", {})),
                "stages_dir": rec.get("stages_dir", ""),
            })
        for d in rec.get("register", []):
            self._conn.execute(
                "INSERT INTO defects(inspection_id, defect_id, defect_class, severity, "
                "direction, connectivity, u_px, v_px, x_mm, y_mm, area_mm2, iou, bbox_json) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (rec["inspection_id"], d["id"], d["defect_class"], d["severity"],
                 d["direction"], d.get("connectivity"), d.get("u_px"), d.get("v_px"),
                 d.get("x_mm"), d.get("y_mm"), d.get("area_mm2"), d.get("iou"),
                 json.dumps(d.get("bbox"))))
            self._conn.commit()

    def list_inspections(self, limit: int = 100) -> List[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT inspection_id, timestamp_utc, station_id, design_name, decision, "
                "standard_label, rejected, total_ms, counts_json FROM inspections "
                "ORDER BY timestamp_utc DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["counts"] = json.loads(d.pop("counts_json") or "{}")
            d["rejected"] = bool(d["rejected"])
            out.append(d)
        return out

    def get_inspection(self, inspection_id: str) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM inspections WHERE inspection_id=?",
                (inspection_id,)).fetchone()
            if not row:
                return None
            rec = dict(row)
            rec["timings_ms"] = json.loads(rec.pop("timings_json") or "{}")
            rec["alignment"] = json.loads(rec.pop("alignment_json") or "{}")
            rec["counts"] = json.loads(rec.pop("counts_json") or "{}")
            rec["settings"] = json.loads(rec.pop("settings_json") or "{}")
            rec["rejected"] = bool(rec["rejected"])
            defects = self._conn.execute(
                "SELECT * FROM defects WHERE inspection_id=? ORDER BY defect_id",
                (inspection_id,)).fetchall()
        reg = []
        for d in defects:
            e = dict(d)
            e["bbox"] = json.loads(e.pop("bbox_json") or "[]")
            reg.append(e)
        rec["register"] = reg
        return rec
