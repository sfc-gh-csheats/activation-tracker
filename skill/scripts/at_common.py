"""Shared helpers for the bundled Team tracker scripts (pure stdlib + the `snow` CLI).

Every statement uses CURRENT_USER() as TRACKER_OWNER; no script accepts an owner argument.
Pass the user's Snowhouse connection name with --connection (see `snow connection list`)."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR))
T = "TEMP.CSHEATS_SALES_MONITORING."
ROLE_SETUP = "USE ROLE SALES_ENGINEER;\nUSE WAREHOUSE SNOWADHOC;\n"


def q(value):
    """SQL string literal. `&` is replaced because `snow sql -f` treats it as a variable marker."""
    if value is None:
        return "NULL"
    text = str(value).replace("&", "and").replace("\\", "\\\\").replace("'", "''")
    return "'" + text + "'"


def j(obj):
    return "PARSE_JSON(" + q(json.dumps(obj, ensure_ascii=True)) + ")"


def run_sql(connection, statements, fmt="json"):
    """Run a list of statements in ONE session; return one result (list of rows) per statement."""
    body = ROLE_SETUP + "\n".join(s.strip().rstrip(";") + ";" for s in statements) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False) as handle:
        handle.write(body)
        path = handle.name
    try:
        proc = subprocess.run(["snow", "sql", "-c", connection, "-f", path, "--format", fmt],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True)
    finally:
        os.unlink(path)
    if proc.returncode != 0:
        raise RuntimeError("snow sql failed: " + (proc.stderr or proc.stdout)[-2000:])
    if fmt != "json":
        return proc.stdout
    data = json.loads(proc.stdout)
    if data and isinstance(data[0], dict):
        data = [data]
    return data[2:]  # drop the two USE statements


def read_json(path):
    return json.load(open(path))
