"""Run each invoice against a fresh ledger."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


def run_case(query, case):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE accounts (account_id INTEGER PRIMARY KEY, daily_cap INTEGER NOT NULL);
            CREATE TABLE projects (project_id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL);
            CREATE TABLE jobs (
                job_id INTEGER NOT NULL, batch INTEGER NOT NULL, revision INTEGER NOT NULL,
                project_id INTEGER NOT NULL, start_s INTEGER NOT NULL, end_s INTEGER,
                cents_per_hour INTEGER NOT NULL, voided INTEGER NOT NULL,
                PRIMARY KEY (job_id, batch, revision)
            );
            CREATE TABLE credits (
                account_id INTEGER NOT NULL, day INTEGER NOT NULL, cents INTEGER NOT NULL
            );
        """)
        db.executemany("INSERT INTO accounts VALUES (?, ?)", case["accounts"])
        db.executemany("INSERT INTO projects VALUES (?, ?)", case["projects"])
        db.executemany("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?)", case["jobs"])
        db.executemany("INSERT INTO credits VALUES (?, ?, ?)", case["credits"])
        db.execute("PRAGMA query_only = ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 64_000)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 64)
        db.set_progress_handler(lambda: 1, 10_000_000)

        first, end = case["period"]
        rows = db.execute(query, {"as_of": case["as_of"], "first_day": first, "end_day": end})
        names = tuple(col[0] for col in rows.description or ())
        if names != ("project_id", "gross_cents", "waived_cents", "credit_cents", "due_cents"):
            raise ValueError(f"Unexpected report columns: {names!r}")
        result = rows.fetchmany(len(case["projects"]) + 1)
        if any(type(value) is not int for row in result for value in row):
            raise ValueError("All report columns must contain integers")
        return result


if __name__ == "__main__":
    sql = Path(__file__).with_name("report.sql").read_text(encoding="utf-8")
    json.dump([run_case(sql, case) for case in json.load(sys.stdin)], sys.stdout)
