from __future__ import annotations

import time


def elapsed_seconds(started: float) -> float:
    return round(time.perf_counter() - started, 3)


def elapsed_ms(started: float) -> int:
    return int(round((time.perf_counter() - started) * 1000))
