from __future__ import annotations

import csv
import io
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from lead_triage.models import LeadAnalysis, LeadIncoming, LeadRecord


class LeadRepository:
    """SQLite WAL repository for incoming leads and structured LLM triage results."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS leads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    contact TEXT NOT NULL,
                    source TEXT NOT NULL,
                    message TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    estimated_budget TEXT,
                    analysis_json TEXT NOT NULL,
                    notified_telegram INTEGER NOT NULL DEFAULT 0,
                    forwarded_crm INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )

    def create(
        self,
        lead: LeadIncoming,
        analysis: LeadAnalysis,
        *,
        notified_telegram: bool = False,
        forwarded_crm: bool = False,
    ) -> LeadRecord:
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO leads (
                    name, contact, source, message,
                    category, priority, estimated_budget, analysis_json,
                    notified_telegram, forwarded_crm, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lead.name,
                    lead.contact,
                    lead.source,
                    lead.message,
                    analysis.category,
                    analysis.priority,
                    analysis.estimated_budget,
                    analysis.model_dump_json(),
                    int(notified_telegram),
                    int(forwarded_crm),
                    now.isoformat(),
                ),
            )
            lead_id = int(cursor.lastrowid)

        return LeadRecord(
            id=lead_id,
            name=lead.name,
            contact=lead.contact,
            source=lead.source,
            message=lead.message,
            analysis=analysis,
            notified_telegram=notified_telegram,
            forwarded_crm=forwarded_crm,
            created_at=now,
        )

    def list_leads(
        self,
        *,
        priority: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 50,
    ) -> List[LeadRecord]:
        clauses: List[str] = []
        params: List[object] = []
        if priority:
            clauses.append("priority = ?")
            params.append(priority)
        if category:
            clauses.append("category = ?")
            params.append(category)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM leads {where} ORDER BY id DESC LIMIT ?"
        params.append(max(1, min(limit, 500)))

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        return [self._row_to_record(r) for r in rows]

    def stats(self) -> Dict[str, object]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
            by_priority = {
                r["priority"]: r["cnt"]
                for r in conn.execute("SELECT priority, COUNT(*) AS cnt FROM leads GROUP BY priority").fetchall()
            }
            by_category = {
                r["category"]: r["cnt"]
                for r in conn.execute("SELECT category, COUNT(*) AS cnt FROM leads GROUP BY category").fetchall()
            }
        return {
            "total": int(total),
            "by_priority": by_priority,
            "by_category": by_category,
        }

    def export_csv(self) -> str:
        records = self.list_leads(limit=500)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "id",
                "created_at",
                "name",
                "contact",
                "source",
                "category",
                "priority",
                "estimated_budget",
                "summary",
                "next_action",
            ]
        )
        for rec in records:
            writer.writerow(
                [
                    rec.id,
                    rec.created_at.isoformat(),
                    rec.name,
                    rec.contact,
                    rec.source,
                    rec.analysis.category,
                    rec.analysis.priority,
                    rec.analysis.estimated_budget or "",
                    rec.analysis.summary,
                    rec.analysis.next_action,
                ]
            )
        return buf.getvalue()

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> LeadRecord:
        return LeadRecord(
            id=int(row["id"]),
            name=row["name"],
            contact=row["contact"],
            source=row["source"],
            message=row["message"],
            analysis=LeadAnalysis.model_validate_json(row["analysis_json"]),
            notified_telegram=bool(row["notified_telegram"]),
            forwarded_crm=bool(row["forwarded_crm"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )
