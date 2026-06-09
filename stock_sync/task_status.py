from __future__ import annotations

from enum import StrEnum


class TaskStatus(StrEnum):
    """Task lifecycle states for sync_run and sync_task_state.

    Mirror the CHECK constraint values in db/schema.sql; keep both in sync.
    """

    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    WAITING_DATA = "waiting_data"
    SKIPPED = "skipped"
