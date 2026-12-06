"""Atomic per-workflow USD budget ceiling store with PostgreSQL & SQLite parity.

Implements the `workflow_budgets` table:
    workflow_id TEXT PRIMARY KEY
    cap_usd DOUBLE PRECISION NOT NULL
    reserved_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0
    spent_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0
    updated_at TIMESTAMP

Before every upstream LLM call, callers reserve the estimated USD cost using an
atomic conditional UPDATE:
    UPDATE workflow_budgets
       SET reserved_usd = reserved_usd + %s, updated_at = NOW()
     WHERE workflow_id = %s
       AND (spent_usd + reserved_usd + %s) <= cap_usd
    RETURNING workflow_id, cap_usd, reserved_usd, spent_usd

If 0 rows are updated, BudgetCeilingExceededError is raised and the API gateway
returns HTTP 402 Payment Required, aborting runaway loops before any upstream
token spend occurs. After the call completes, actual token cost is reconciled
atomically (`reserved_usd -= estimated`, `spent_usd += actual`).
"""

from __future__ import annotations

import os
import sqlite3
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional


class BudgetCeilingExceededError(RuntimeError):
    """Raised when reserving estimated cost would breach a workflow's cap_usd."""

    def __init__(
        self,
        workflow_id: str,
        requested_usd: float,
        cap_usd: float,
        spent_usd: float,
        reserved_usd: float,
    ) -> None:
        self.workflow_id = workflow_id
        self.requested_usd = round(requested_usd, 7)
        self.cap_usd = round(cap_usd, 7)
        self.spent_usd = round(spent_usd, 7)
        self.reserved_usd = round(reserved_usd, 7)
        self.remaining_usd = round(max(0.0, cap_usd - spent_usd - reserved_usd), 7)
        super().__init__(
            f"HTTP 402 Budget ceiling exceeded for workflow '{workflow_id}': "
            f"requested ${self.requested_usd:.6f} exceeds remaining "
            f"${self.remaining_usd:.6f} (cap=${self.cap_usd:.6f}, "
            f"spent=${self.spent_usd:.6f}, reserved=${self.reserved_usd:.6f})."
        )

    def to_detail(self) -> Dict[str, Any]:
        return {
            "error": "budget_ceiling_exceeded",
            "status_code": 402,
            "workflow_id": self.workflow_id,
            "requested_usd": self.requested_usd,
            "cap_usd": self.cap_usd,
            "spent_usd": self.spent_usd,
            "reserved_usd": self.reserved_usd,
            "remaining_usd": self.remaining_usd,
            "message": str(self),
        }


@dataclass
class WorkflowBudgetSnapshot:
    workflow_id: str
    cap_usd: float
    reserved_usd: float
    spent_usd: float
    remaining_usd: float
    updated_at: str
    backend: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


POSTGRES_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS workflow_budgets (
    workflow_id TEXT PRIMARY KEY,
    cap_usd DOUBLE PRECISION NOT NULL,
    reserved_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    spent_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
)
"""

SQLITE_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS workflow_budgets (
    workflow_id TEXT PRIMARY KEY,
    cap_usd DOUBLE PRECISION NOT NULL,
    reserved_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    spent_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    updated_at TIMESTAMP NOT NULL
)
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class WorkflowBudgetStore:
    """Atomic budget store supporting PostgreSQL (psycopg) or SQLite parity fallback."""

    def __init__(
        self,
        database_url: Optional[str] = None,
        sqlite_path: Optional[str] = None,
    ) -> None:
        self.database_url = (
            database_url
            if database_url is not None
            else os.getenv("DATABASE_URL", "").strip()
        )
        self._lock = threading.RLock()

        if self.database_url.startswith(("postgres://", "postgresql://")):
            self.backend = "postgresql"
            self._pg_init()
        else:
            self.backend = "sqlite"
            default_sqlite = sqlite_path or os.getenv("FINOPS_BUDGET_DB_PATH") or ":memory:"
            self.sqlite_path = default_sqlite
            self._conn = sqlite3.connect(
                self.sqlite_path,
                check_same_thread=False,
                isolation_level=None,
                timeout=30.0,
            )
            self._conn.row_factory = sqlite3.Row
            with self._lock:
                self._conn.execute("PRAGMA busy_timeout = 5000")
                if self.sqlite_path != ":memory:":
                    self._conn.execute("PRAGMA journal_mode = WAL")
                self._conn.execute(SQLITE_CREATE_TABLE_SQL)

    # ------------------------------------------------------------------
    # PostgreSQL backend (psycopg 3)
    # ------------------------------------------------------------------
    def _pg_connect(self) -> Any:
        import psycopg  # type: ignore

        return psycopg.connect(self.database_url)

    def _pg_init(self) -> None:
        with self._pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute(POSTGRES_CREATE_TABLE_SQL)
            conn.commit()

    def _pg_ensure(self, workflow_id: str, cap_usd: float) -> WorkflowBudgetSnapshot:
        with self._pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO workflow_budgets (workflow_id, cap_usd, reserved_usd, spent_usd, updated_at)
                    VALUES (%s, %s, 0.0, 0.0, NOW())
                    ON CONFLICT (workflow_id) DO NOTHING
                    """,
                    (workflow_id, float(cap_usd)),
                )
                cur.execute(
                    """
                    SELECT workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                    FROM workflow_budgets
                    WHERE workflow_id = %s
                    """,
                    (workflow_id,),
                )
                row = cur.fetchone()
            conn.commit()
        return self._row_to_snapshot(row)

    def _pg_reserve(
        self, workflow_id: str, estimated_usd: float, cap_usd: Optional[float]
    ) -> WorkflowBudgetSnapshot:
        est = max(0.0, float(estimated_usd))
        with self._pg_connect() as conn:
            with conn.cursor() as cur:
                if cap_usd is not None:
                    cur.execute(
                        """
                        INSERT INTO workflow_budgets (workflow_id, cap_usd, reserved_usd, spent_usd, updated_at)
                        VALUES (%s, %s, 0.0, 0.0, NOW())
                        ON CONFLICT (workflow_id) DO NOTHING
                        """,
                        (workflow_id, float(cap_usd)),
                    )
                cur.execute(
                    """
                    UPDATE workflow_budgets
                    SET reserved_usd = reserved_usd + %s,
                        updated_at = NOW()
                    WHERE workflow_id = %s
                      AND (spent_usd + reserved_usd + %s) <= cap_usd + 1e-12
                    RETURNING workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                    """,
                    (est, workflow_id, est),
                )
                updated = cur.fetchone()
                if updated is None:
                    cur.execute(
                        """
                        SELECT workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                        FROM workflow_budgets
                        WHERE workflow_id = %s
                        """,
                        (workflow_id,),
                    )
                    existing = cur.fetchone()
                    conn.rollback()
                    if existing is None:
                        raise BudgetCeilingExceededError(workflow_id, est, 0.0, 0.0, 0.0)
                    raise BudgetCeilingExceededError(
                        workflow_id=workflow_id,
                        requested_usd=est,
                        cap_usd=float(existing[1]),
                        spent_usd=float(existing[3]),
                        reserved_usd=float(existing[2]),
                    )
            conn.commit()
        return self._row_to_snapshot(updated)

    def _pg_reconcile(
        self, workflow_id: str, estimated_usd: float, actual_usd: float
    ) -> WorkflowBudgetSnapshot:
        est = max(0.0, float(estimated_usd))
        act = max(0.0, float(actual_usd))
        with self._pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE workflow_budgets
                    SET reserved_usd = GREATEST(0.0, reserved_usd - %s),
                        spent_usd = spent_usd + %s,
                        updated_at = NOW()
                    WHERE workflow_id = %s
                    RETURNING workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                    """,
                    (est, act, workflow_id),
                )
                row = cur.fetchone()
            conn.commit()
        if row is None:
            raise KeyError(f"Unknown workflow_id in workflow_budgets: {workflow_id}")
        return self._row_to_snapshot(row)

    def _pg_get(self, workflow_id: str) -> Optional[WorkflowBudgetSnapshot]:
        with self._pg_connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                    FROM workflow_budgets
                    WHERE workflow_id = %s
                    """,
                    (workflow_id,),
                )
                row = cur.fetchone()
        return self._row_to_snapshot(row) if row is not None else None

    # ------------------------------------------------------------------
    # SQLite atomic parity backend (BEGIN IMMEDIATE)
    # ------------------------------------------------------------------
    def _sqlite_ensure(self, workflow_id: str, cap_usd: float) -> WorkflowBudgetSnapshot:
        now = _now_iso()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO workflow_budgets
                        (workflow_id, cap_usd, reserved_usd, spent_usd, updated_at)
                    VALUES (?, ?, 0.0, 0.0, ?)
                    """,
                    (workflow_id, float(cap_usd), now),
                )
                row = self._conn.execute(
                    """
                    SELECT workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                    FROM workflow_budgets
                    WHERE workflow_id = ?
                    """,
                    (workflow_id,),
                ).fetchone()
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        return self._row_to_snapshot(row)

    def _sqlite_reserve(
        self, workflow_id: str, estimated_usd: float, cap_usd: Optional[float]
    ) -> WorkflowBudgetSnapshot:
        est = max(0.0, float(estimated_usd))
        now = _now_iso()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                if cap_usd is not None:
                    self._conn.execute(
                        """
                        INSERT OR IGNORE INTO workflow_budgets
                            (workflow_id, cap_usd, reserved_usd, spent_usd, updated_at)
                        VALUES (?, ?, 0.0, 0.0, ?)
                        """,
                        (workflow_id, float(cap_usd), now),
                    )
                cur = self._conn.execute(
                    """
                    UPDATE workflow_budgets
                    SET reserved_usd = reserved_usd + ?,
                        updated_at = ?
                    WHERE workflow_id = ?
                      AND (spent_usd + reserved_usd + ?) <= cap_usd + 1e-12
                    """,
                    (est, now, workflow_id, est),
                )
                if cur.rowcount == 0:
                    existing = self._conn.execute(
                        """
                        SELECT workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                        FROM workflow_budgets
                        WHERE workflow_id = ?
                        """,
                        (workflow_id,),
                    ).fetchone()
                    self._conn.execute("ROLLBACK")
                    if existing is None:
                        raise BudgetCeilingExceededError(workflow_id, est, 0.0, 0.0, 0.0)
                    raise BudgetCeilingExceededError(
                        workflow_id=workflow_id,
                        requested_usd=est,
                        cap_usd=float(existing["cap_usd"]),
                        spent_usd=float(existing["spent_usd"]),
                        reserved_usd=float(existing["reserved_usd"]),
                    )
                row = self._conn.execute(
                    """
                    SELECT workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                    FROM workflow_budgets
                    WHERE workflow_id = ?
                    """,
                    (workflow_id,),
                ).fetchone()
                self._conn.execute("COMMIT")
            except BudgetCeilingExceededError:
                raise
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        return self._row_to_snapshot(row)

    def _sqlite_reconcile(
        self, workflow_id: str, estimated_usd: float, actual_usd: float
    ) -> WorkflowBudgetSnapshot:
        est = max(0.0, float(estimated_usd))
        act = max(0.0, float(actual_usd))
        now = _now_iso()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self._conn.execute(
                    """
                    UPDATE workflow_budgets
                    SET reserved_usd = MAX(0.0, reserved_usd - ?),
                        spent_usd = spent_usd + ?,
                        updated_at = ?
                    WHERE workflow_id = ?
                    """,
                    (est, act, now, workflow_id),
                )
                if cur.rowcount == 0:
                    self._conn.execute("ROLLBACK")
                    raise KeyError(f"Unknown workflow_id in workflow_budgets: {workflow_id}")
                row = self._conn.execute(
                    """
                    SELECT workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                    FROM workflow_budgets
                    WHERE workflow_id = ?
                    """,
                    (workflow_id,),
                ).fetchone()
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        return self._row_to_snapshot(row)

    def _sqlite_get(self, workflow_id: str) -> Optional[WorkflowBudgetSnapshot]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                FROM workflow_budgets
                WHERE workflow_id = ?
                """,
                (workflow_id,),
            ).fetchone()
        return self._row_to_snapshot(row) if row is not None else None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def _row_to_snapshot(self, row: Any) -> WorkflowBudgetSnapshot:
        wf_id = str(row[0])
        cap = float(row[1])
        reserved = float(row[2])
        spent = float(row[3])
        updated = str(row[4])
        return WorkflowBudgetSnapshot(
            workflow_id=wf_id,
            cap_usd=round(cap, 7),
            reserved_usd=round(reserved, 7),
            spent_usd=round(spent, 7),
            remaining_usd=round(max(0.0, cap - spent - reserved), 7),
            updated_at=updated,
            backend=self.backend,
        )

    def ensure_workflow(self, workflow_id: str, cap_usd: float) -> WorkflowBudgetSnapshot:
        if self.backend == "postgresql":
            return self._pg_ensure(workflow_id, cap_usd)
        return self._sqlite_ensure(workflow_id, cap_usd)

    def reserve(
        self,
        workflow_id: str,
        estimated_usd: float,
        cap_usd: Optional[float] = None,
    ) -> WorkflowBudgetSnapshot:
        """Atomically reserve estimated USD cost before invoking an upstream model."""
        if self.backend == "postgresql":
            return self._pg_reserve(workflow_id, estimated_usd, cap_usd)
        return self._sqlite_reserve(workflow_id, estimated_usd, cap_usd)

    def reconcile(
        self,
        workflow_id: str,
        estimated_usd: float,
        actual_usd: float,
    ) -> WorkflowBudgetSnapshot:
        """Atomically convert reserved cost to actual token spend after a model call."""
        if self.backend == "postgresql":
            return self._pg_reconcile(workflow_id, estimated_usd, actual_usd)
        return self._sqlite_reconcile(workflow_id, estimated_usd, actual_usd)

    def release(self, workflow_id: str, estimated_usd: float) -> WorkflowBudgetSnapshot:
        """Release a prior reservation when an upstream call fails without token spend."""
        return self.reconcile(workflow_id, estimated_usd=estimated_usd, actual_usd=0.0)

    def get_budget(self, workflow_id: str) -> Optional[WorkflowBudgetSnapshot]:
        if self.backend == "postgresql":
            return self._pg_get(workflow_id)
        return self._sqlite_get(workflow_id)

    def reset_workflow(self, workflow_id: str, cap_usd: float) -> WorkflowBudgetSnapshot:
        """Upsert/reset a workflow row (useful for controlled tests and demos)."""
        now = _now_iso()
        if self.backend == "postgresql":
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO workflow_budgets (workflow_id, cap_usd, reserved_usd, spent_usd, updated_at)
                        VALUES (%s, %s, 0.0, 0.0, NOW())
                        ON CONFLICT (workflow_id) DO UPDATE
                        SET cap_usd = EXCLUDED.cap_usd,
                            reserved_usd = 0.0,
                            spent_usd = 0.0,
                            updated_at = NOW()
                        RETURNING workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                        """,
                        (workflow_id, float(cap_usd)),
                    )
                    row = cur.fetchone()
                conn.commit()
            return self._row_to_snapshot(row)

        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    """
                    INSERT INTO workflow_budgets (workflow_id, cap_usd, reserved_usd, spent_usd, updated_at)
                    VALUES (?, ?, 0.0, 0.0, ?)
                    ON CONFLICT(workflow_id) DO UPDATE SET
                        cap_usd = excluded.cap_usd,
                        reserved_usd = 0.0,
                        spent_usd = 0.0,
                        updated_at = excluded.updated_at
                    """,
                    (workflow_id, float(cap_usd), now),
                )
                row = self._conn.execute(
                    """
                    SELECT workflow_id, cap_usd, reserved_usd, spent_usd, updated_at
                    FROM workflow_budgets
                    WHERE workflow_id = ?
                    """,
                    (workflow_id,),
                ).fetchone()
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        return self._row_to_snapshot(row)
