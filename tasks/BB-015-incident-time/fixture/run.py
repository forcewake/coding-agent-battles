"""Run the report against a fresh SQLite database for each input."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


def run_case(query, case):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE services (service_id INTEGER PRIMARY KEY);
            CREATE TABLE outages (
                service_id INTEGER NOT NULL, starts_at INTEGER NOT NULL, ends_at INTEGER
            );
            CREATE TABLE maintenance (
                service_id INTEGER NOT NULL, starts_at INTEGER NOT NULL, ends_at INTEGER
            );
        """)
        db.executemany("INSERT INTO services VALUES (?)", [(i,) for i in case["services"]])
        db.executemany("INSERT INTO outages VALUES (?, ?, ?)", case["outages"])
        db.executemany("INSERT INTO maintenance VALUES (?, ?, ?)", case["maintenance"])
        db.execute("PRAGMA query_only = ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 64_000)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 64)
        db.set_progress_handler(lambda: 1, 10_000_000)

        start, end = case["period"]
        rows = db.execute(query, {"period_start": start, "period_end": end})
        names = tuple(col[0] for col in rows.description or ())
        if names != ("service_id", "downtime_seconds"):
            raise ValueError(f"Unexpected report columns: {names!r}")
        # One extra row is enough to reveal a duplicate without streaming forever.
        result = rows.fetchmany(len(case["services"]) + 1)
        if any(type(value) is not int for row in result for value in row):
            raise ValueError("Both report columns must contain integers")
        return result


if __name__ == "__main__":
    sql = Path(__file__).with_name("report.sql").read_text(encoding="utf-8")
    json.dump([run_case(sql, case) for case in json.load(sys.stdin)], sys.stdout)
