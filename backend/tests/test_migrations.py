"""Alembic checks: a single head, a clean upgrade, a reversible 0003 step that keeps existing rows, and no drift between the
models and the migrated schema (every model table and column exists after `upgrade head`)."""
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from app.database import Base
import app.models  # noqa: F401

BACKEND = Path(__file__).resolve().parent.parent


def alembic(db_file, *args):
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{db_file}")
    r = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    return r.stdout + r.stderr


def columns(db_file, table):
    con = sqlite3.connect(db_file)
    try:
        return {r[1] for r in con.execute(f"pragma table_info({table})")}
    finally:
        con.close()


def test_single_head_and_clean_upgrade(tmp_path):
    f = tmp_path / "m.db"
    assert alembic(f, "heads").count("(head)") == 1
    alembic(f, "upgrade", "head")
    assert "0003_m4 (head)" in alembic(f, "current")


def test_models_and_migrated_schema_agree(tmp_path):
    f = tmp_path / "m.db"
    alembic(f, "upgrade", "head")
    con = sqlite3.connect(f)
    tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    con.close()
    for t in Base.metadata.sorted_tables:
        assert t.name in tables, t.name
        missing = {c.name for c in t.columns} - columns(f, t.name)
        assert not missing, (t.name, missing)


def test_0003_is_reversible_and_keeps_existing_recommendations(tmp_path):
    f = tmp_path / "m.db"
    alembic(f, "upgrade", "0002_m2")
    con = sqlite3.connect(f)
    con.execute("insert into recommendations(issue,evidence,implication,suggested_action,severity,detected_at,status,is_demo) "
                "values('legacy','e','i','a','Low','2026-01-01 00:00:00','Open',0)")
    con.commit(); con.close()
    alembic(f, "upgrade", "head")
    assert {"fingerprint", "rule_code", "evidence_json", "reviewed_by_user_id", "review_note"} <= columns(f, "recommendations")
    con = sqlite3.connect(f)
    assert con.execute("select issue,status,fingerprint from recommendations").fetchall() == [("legacy", "Open", None)]
    assert con.execute("select count(*) from decision_scans").fetchone() == (0,)
    con.close()
    alembic(f, "downgrade", "0002_m2")
    assert "fingerprint" not in columns(f, "recommendations") and not columns(f, "decision_scans")
    con = sqlite3.connect(f)
    assert con.execute("select issue from recommendations").fetchall() == [("legacy",)]       # downgrade keeps the row
    con.close()
    alembic(f, "upgrade", "head")
    assert "0003_m4 (head)" in alembic(f, "current")
