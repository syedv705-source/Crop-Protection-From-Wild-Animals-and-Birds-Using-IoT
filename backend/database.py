"""SQLite persistence layer for alerts, sensor telemetry, SMS logs, and device state."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def parse_utc_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class Database:
    """Thread-safe SQLite helper creating short-lived connections per operation."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    source TEXT NOT NULL,
                    animal_type TEXT NOT NULL,
                    confidence REAL DEFAULT 0.0,
                    location TEXT NOT NULL,
                    distance_cm REAL,
                    deterrent_triggered TEXT NOT NULL,
                    sms_status TEXT NOT NULL,
                    image_filename TEXT,
                    acknowledged INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS sensor_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    node_id TEXT NOT NULL,
                    pir_motion INTEGER NOT NULL,
                    distance_cm REAL,
                    battery_voltage REAL,
                    solar_charging INTEGER DEFAULT 1,
                    signal_strength INTEGER
                );

                CREATE TABLE IF NOT EXISTS sms_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    message TEXT NOT NULL,
                    status TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS device_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    system_armed INTEGER NOT NULL DEFAULT 1,
                    horn_active INTEGER NOT NULL DEFAULT 0,
                    electric_fence_active INTEGER NOT NULL DEFAULT 0,
                    electric_fence_activated_at TEXT,
                    deterrent_light_active INTEGER NOT NULL DEFAULT 0,
                    lcd_line1 TEXT NOT NULL DEFAULT 'System Active',
                    lcd_line2 TEXT NOT NULL DEFAULT 'Monitoring Field',
                    last_pi_heartbeat TEXT,
                    last_esp32_heartbeat TEXT,
                    updated_at TEXT NOT NULL
                );
                """
            )
            # Migrate existing DBs safely if electric_fence_activated_at is missing
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(device_state)").fetchall()
            }
            if "electric_fence_activated_at" not in cols:
                conn.execute("ALTER TABLE device_state ADD COLUMN electric_fence_activated_at TEXT")

            now = utc_now_iso()
            conn.execute(
                """
                INSERT OR IGNORE INTO device_state (
                    id, system_armed, horn_active, electric_fence_active,
                    deterrent_light_active, lcd_line1, lcd_line2, updated_at
                ) VALUES (1, 1, 0, 0, 0, 'System Active', 'Monitoring Field', ?)
                """,
                (now,),
            )

    def get_device_state(self) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM device_state WHERE id = 1").fetchone()
            return dict(row) if row else {}

    def update_device_state(self, **fields: Any) -> dict[str, Any]:
        allowed = {
            "system_armed",
            "horn_active",
            "electric_fence_active",
            "electric_fence_activated_at",
            "deterrent_light_active",
            "lcd_line1",
            "lcd_line2",
            "last_pi_heartbeat",
            "last_esp32_heartbeat",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        updates["updated_at"] = utc_now_iso()

        assignments = ", ".join(f"{col} = ?" for col in updates)
        values = list(updates.values())
        with self._connect() as conn:
            conn.execute(f"UPDATE device_state SET {assignments} WHERE id = 1", values)
        return self.get_device_state()

    def get_latest_alert(self) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 1").fetchone()
            return dict(row) if row else None

    def create_alert(
        self,
        *,
        source: str,
        animal_type: str,
        confidence: float,
        location: str,
        distance_cm: float | None,
        deterrent_triggered: str,
        sms_status: str,
        image_filename: str | None = None,
    ) -> dict[str, Any]:
        ts = utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO alerts (
                    timestamp, source, animal_type, confidence, location,
                    distance_cm, deterrent_triggered, sms_status, image_filename, acknowledged
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    ts,
                    source,
                    animal_type,
                    confidence,
                    location,
                    distance_cm,
                    deterrent_triggered,
                    sms_status,
                    image_filename,
                ),
            )
            row = conn.execute("SELECT * FROM alerts WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def acknowledge_alert(self, alert_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("UPDATE alerts SET acknowledged = 1 WHERE id = ?", (alert_id,))
            return cur.rowcount > 0

    def acknowledge_all_alerts(self) -> int:
        with self._connect() as conn:
            cur = conn.execute("UPDATE alerts SET acknowledged = 1 WHERE acknowledged = 0")
            return cur.rowcount

    def list_alerts(self, limit: int = 25) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def log_sensor_reading(
        self,
        *,
        node_id: str,
        pir_motion: bool,
        distance_cm: float | None,
        battery_voltage: float | None,
        solar_charging: bool,
        signal_strength: int | None,
    ) -> dict[str, Any]:
        ts = utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO sensor_logs (
                    timestamp, node_id, pir_motion, distance_cm,
                    battery_voltage, solar_charging, signal_strength
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    node_id,
                    int(pir_motion),
                    distance_cm,
                    battery_voltage,
                    int(solar_charging),
                    signal_strength,
                ),
            )
            row = conn.execute(
                "SELECT * FROM sensor_logs WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)

    def list_sensor_logs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sensor_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def log_sms(self, *, recipient: str, channel: str, message: str, status: str) -> dict[str, Any]:
        ts = utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO sms_logs (timestamp, recipient, channel, message, status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (ts, recipient, channel, message, status),
            )
            row = conn.execute("SELECT * FROM sms_logs WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def list_sms_logs(self, limit: int = 15) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sms_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            total_alerts = conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
            unacknowledged = conn.execute(
                "SELECT COUNT(*) FROM alerts WHERE acknowledged = 0"
            ).fetchone()[0]
            fence_triggers = conn.execute(
                "SELECT COUNT(*) FROM alerts WHERE deterrent_triggered LIKE '%electric_fence%'"
            ).fetchone()[0]
            sms_sent = conn.execute(
                "SELECT COUNT(*) FROM sms_logs WHERE status = 'SENT'"
            ).fetchone()[0]
            sms_simulated = conn.execute(
                "SELECT COUNT(*) FROM sms_logs WHERE status LIKE 'SIMULATED%'"
            ).fetchone()[0]
            breakdown_rows = conn.execute(
                """
                SELECT LOWER(animal_type) AS label, COUNT(*) AS count
                FROM alerts
                GROUP BY LOWER(animal_type)
                ORDER BY count DESC
                LIMIT 6
                """
            ).fetchall()
            return {
                "total_alerts": total_alerts,
                "unacknowledged_alerts": unacknowledged,
                "fence_triggers": fence_triggers,
                "sms_sent": sms_sent,
                "sms_simulated": sms_simulated,
                "animal_breakdown": [dict(r) for r in breakdown_rows],
            }
