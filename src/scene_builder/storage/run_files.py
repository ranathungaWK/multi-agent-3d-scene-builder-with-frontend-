"""Reads the progress of a run without changing it, also while the run is still working."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from ..contracts.run_state import RunState


def read_state(folder: Path) -> RunState | None:
    """The newest saved state. A run that is saving at this moment is tried again for a short time."""
    path = (folder / "journal.sqlite").resolve()
    if not path.is_file():
        return None
    for attempt in range(5):
        try:
            db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=2)
            try:
                row = db.execute("SELECT state FROM steps ORDER BY rowid DESC LIMIT 1").fetchone()
            finally:
                db.close()
            return RunState.model_validate_json(row[0]) if row else None
        except sqlite3.OperationalError:
            time.sleep(0.05 * (attempt + 1))
    return None
