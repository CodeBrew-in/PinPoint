"""How busy and how healthy the server is, for the admin dashboard.

Every request is counted in memory (requests, 4xx, 5xx, total milliseconds, per day). A background thread adds the
counts to the `daily_stats` table every minute and once more at shutdown, so the numbers survive restarts.
The free host sleeps when idle, so at most the last minute can be lost.
"""
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.stats import DailyStat

log = logging.getLogger("pinpoint.metrics")

FLUSH_SECONDS = 60

_lock = threading.Lock()
_pending: dict[date, list[int]] = {}  # day -> [requests, 4xx, 5xx, milliseconds] not yet written to the database


def enabled() -> bool:
    return os.getenv("METRICS_ENABLED", "true").strip().lower() != "false"


def record(status_code: int, milliseconds: float) -> None:
    today = datetime.utcnow().date()
    with _lock:
        row = _pending.setdefault(today, [0, 0, 0, 0])
        row[0] += 1
        if 400 <= status_code < 500:
            row[1] += 1
        elif status_code >= 500:
            row[2] += 1
        row[3] += int(milliseconds)


def reset() -> None:
    """Forget what has not been written yet (used by the tests)."""
    with _lock:
        _pending.clear()


def flush(db: Session) -> int:
    """Add the pending counts to the database. Returns how many days were written."""
    with _lock:
        taken = dict(_pending)
        _pending.clear()
    try:
        for day, (requests, e4, e5, ms) in taken.items():
            stmt = insert(DailyStat).values(day=day, requests=requests, errors_4xx=e4, errors_5xx=e5, total_ms=ms)
            stmt = stmt.on_conflict_do_update(
                index_elements=[DailyStat.day],
                set_={
                    "requests": DailyStat.requests + stmt.excluded.requests,
                    "errors_4xx": DailyStat.errors_4xx + stmt.excluded.errors_4xx,
                    "errors_5xx": DailyStat.errors_5xx + stmt.excluded.errors_5xx,
                    "total_ms": DailyStat.total_ms + stmt.excluded.total_ms,
                },
            )
            db.execute(stmt)
        db.commit()
    except Exception:
        db.rollback()
        with _lock:  # put the counts back so the next flush tries again
            for day, row in taken.items():
                mine = _pending.setdefault(day, [0, 0, 0, 0])
                for i in range(4):
                    mine[i] += row[i]
        raise
    return len(taken)


def history(db: Session, days: int = 30) -> list[dict]:
    """One entry per day (oldest first): stored counts plus the part not flushed yet."""
    since = datetime.utcnow().date() - timedelta(days=days - 1)
    stored = {r.day: [r.requests, r.errors_4xx, r.errors_5xx, r.total_ms] for r in db.query(DailyStat).filter(DailyStat.day >= since)}
    with _lock:
        for day, row in _pending.items():
            if day >= since:
                mine = stored.setdefault(day, [0, 0, 0, 0])
                for i in range(4):
                    mine[i] += row[i]
    out = []
    for offset in range(days):
        day = since + timedelta(days=offset)
        requests, e4, e5, ms = stored.get(day, [0, 0, 0, 0])
        out.append(
            {
                "day": day.isoformat(),
                "requests": requests,
                "errors_4xx": e4,
                "errors_5xx": e5,
                "average_ms": round(ms / requests) if requests else 0,
            }
        )
    return out


def _flush_forever(stop: threading.Event) -> None:
    from app.db.database import SessionLocal

    while not stop.wait(FLUSH_SECONDS):
        db = SessionLocal()
        try:
            flush(db)
        except Exception:
            log.exception("Could not write the request statistics")
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_app):
    """Start the flusher with the server and write what is left when it stops."""
    stop = threading.Event()
    thread = None
    if enabled():
        thread = threading.Thread(target=_flush_forever, args=(stop,), daemon=True, name="metrics-flush")
        thread.start()
    try:
        yield
    finally:
        stop.set()
        if enabled():
            from app.db.database import SessionLocal

            db = SessionLocal()
            try:
                flush(db)
            except Exception:
                log.exception("Could not write the request statistics at shutdown")
            finally:
                db.close()
