"""Persistent SQLite idempotency registry keyed by OKKI mail_id."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable


@dataclass(frozen=True)
class ProcessingDecision:
    to_process: tuple[str, ...]
    to_resume: tuple[str, ...]
    already_completed: tuple[str, ...]


def initialize_processing_registry(con: sqlite3.Connection) -> None:
    con.execute(
        """CREATE TABLE IF NOT EXISTS mail_processing_registry(
        mail_id TEXT PRIMARY KEY,
        status TEXT NOT NULL CHECK(status IN (
            'indexed','captured','classified','researched','mutating','completed','failed'
        )),
        first_run_id TEXT NOT NULL,
        completed_run_id TEXT,
        first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        completed_at TEXT,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    con.commit()


def filter_mail_ids_for_run(
    con: sqlite3.Connection,
    mail_ids: Iterable[str],
    *,
    current_run_id: str,
) -> ProcessingDecision:
    """Partition frozen IDs without reprocessing completed mail.

    Completed IDs are skipped. Non-terminal IDs are resumed from their persisted
    stage. Unseen IDs enter normal processing. Input order is preserved.
    """

    del current_run_id  # Reserved for per-run discovery auditing by the caller.
    ordered = tuple(dict.fromkeys(str(mail_id).strip() for mail_id in mail_ids if str(mail_id).strip()))
    if not ordered:
        return ProcessingDecision((), (), ())

    placeholders = ",".join("?" for _ in ordered)
    rows = con.execute(
        f"SELECT mail_id,status FROM mail_processing_registry WHERE mail_id IN ({placeholders})",
        ordered,
    ).fetchall()
    statuses = {str(mail_id): str(status) for mail_id, status in rows}
    return ProcessingDecision(
        to_process=tuple(mail_id for mail_id in ordered if mail_id not in statuses),
        to_resume=tuple(mail_id for mail_id in ordered if statuses.get(mail_id) not in (None, "completed")),
        already_completed=tuple(mail_id for mail_id in ordered if statuses.get(mail_id) == "completed"),
    )


def mark_mail_completed(con: sqlite3.Connection, mail_id: str, run_id: str) -> bool:
    """Atomically mark a mail completed; return False when it was already complete."""

    cleaned_mail_id = mail_id.strip()
    cleaned_run_id = run_id.strip()
    if not cleaned_mail_id or not cleaned_run_id:
        raise ValueError("mail_id and run_id are required")

    now = datetime.now(timezone.utc).isoformat()
    with con:
        existing = con.execute(
            "SELECT status FROM mail_processing_registry WHERE mail_id=?",
            (cleaned_mail_id,),
        ).fetchone()
        if existing is not None and existing[0] == "completed":
            return False
        if existing is None:
            con.execute(
                """INSERT INTO mail_processing_registry(
                mail_id,status,first_run_id,completed_run_id,first_seen_at,completed_at,updated_at
                ) VALUES(?,?,?,?,?,?,?)""",
                (cleaned_mail_id, "completed", cleaned_run_id, cleaned_run_id, now, now, now),
            )
        else:
            con.execute(
                """UPDATE mail_processing_registry SET status='completed',completed_run_id=?,
                completed_at=?,updated_at=? WHERE mail_id=?""",
                (cleaned_run_id, now, now, cleaned_mail_id),
            )
    return True
