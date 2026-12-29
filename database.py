"""SQLite stores only aggregate results, not visitor identifiers."""
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = Path(__file__).parent / "data" / "experiments.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS experiments (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, source TEXT NOT NULL,
    created_at TEXT NOT NULL, hypothesis TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS group_metrics (
    experiment_id INTEGER NOT NULL REFERENCES experiments(id),
    group_name TEXT NOT NULL, users INTEGER NOT NULL, conversions INTEGER NOT NULL,
    PRIMARY KEY(experiment_id, group_name)
);
CREATE TABLE IF NOT EXISTS results (
    experiment_id INTEGER PRIMARY KEY REFERENCES experiments(id),
    p_value REAL NOT NULL, uplift REAL NOT NULL, decision TEXT NOT NULL,
    payload TEXT NOT NULL
);
"""

def connect(path=DB_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn

def save_experiment(name, source, hypothesis, payload, path=DB_PATH):
    r = payload["result"]
    conn = connect(path)
    try:
        with conn:
            cur = conn.execute("INSERT INTO experiments(name,source,created_at,hypothesis) VALUES(?,?,?,?)",
                (name, source, datetime.now(timezone.utc).isoformat(), hypothesis))
            eid = cur.lastrowid
            conn.executemany("INSERT INTO group_metrics VALUES(?,?,?,?)", [
                (eid, "control", r["n_a"], r["conversions_a"]),
                (eid, "treatment", r["n_b"], r["conversions_b"])])
            conn.execute("INSERT INTO results VALUES(?,?,?,?,?)",
                         (eid, r["p_value"], r["uplift"], payload["decision"],
                          json.dumps(payload, allow_nan=False)))
        return eid
    finally:
        conn.close()

def history(path=DB_PATH):
    conn = connect(path)
    try:
        return conn.execute("""
            SELECT e.id, e.name, e.source, e.created_at, r.p_value, r.uplift,
                   r.decision, SUM(g.users) AS users
            FROM experiments e JOIN results r ON e.id=r.experiment_id
            JOIN group_metrics g ON e.id=g.experiment_id
            GROUP BY e.id ORDER BY e.id DESC
        """).fetchall()
    finally:
        conn.close()

def get_experiment(eid, path=DB_PATH):
    conn = connect(path)
    try:
        row = conn.execute("SELECT payload FROM results WHERE experiment_id=?", (eid,)).fetchone()
        return json.loads(row[0]) if row else None
    finally:
        conn.close()
