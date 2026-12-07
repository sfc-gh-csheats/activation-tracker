"""Warm the app's stored live reads (AT_LIVE_CACHE) for the running owner, server-side.

  python3 live_cache.py -c <conn> [--workers 6]

The v2 app saves the result of every live SALES.RAVEN / SNOW_CERTIFIED query it runs for a tracker. This re-runs
each saved query used in the last 14 days (as CURRENT_USER(), so the owner's own access applies) and replaces the
stored rows in place; nothing leaves Snowflake. Rows unused for 14 days are dropped. A query that now returns no
rows is stored as empty. Prints one JSON summary line. Never touches another owner's rows.
"""
import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from at_common import T, q, run_sql

TABLE = T + "AT_LIVE_CACHE"
KEEP_DAYS = 14


def literal(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return repr(v)
    return q(v)


def inline(sql, params):
    """Replace each ? placeholder outside quotes with its SQL literal (the app binds the same values)."""
    out, i, n = [], 0, 0
    quote = None
    while i < len(sql):
        ch = sql[i]
        if quote:
            out.append(ch)
            if ch == quote:
                if i + 1 < len(sql) and sql[i + 1] == quote:
                    out.append(sql[i + 1])
                    i += 1
                else:
                    quote = None
        elif ch in ("'", '"'):
            quote = ch
            out.append(ch)
        elif ch == "?":
            if n >= len(params):
                raise ValueError("more placeholders than parameters")
            out.append(literal(params[n]))
            n += 1
        else:
            out.append(ch)
        i += 1
    if n != len(params):
        raise ValueError("parameter count mismatch")
    return "".join(out)


def warm_one(conn, row):
    key, sql, params = row["CACHE_KEY"], row["SQL_TEXT"] or "", json.loads(row["P"] or "[]")
    if "&" in sql or ";" in sql.strip().rstrip(";") or "&" in json.dumps(params):
        return key, "skipped"
    body = inline(sql.strip().rstrip(";"), params)
    stmt = (f"UPDATE {TABLE} t SET result = OBJECT_INSERT(COALESCE(t.result, OBJECT_CONSTRUCT()), 'r', s.r, TRUE), row_count = s.n, "
            f"result_bytes = LENGTH(TO_JSON(s.r)), refreshed_at = CURRENT_TIMESTAMP(), refreshed_by = 'refresh' "
            f"FROM (SELECT COALESCE(ARRAY_AGG(o) WITHIN GROUP (ORDER BY sq), ARRAY_CONSTRUCT()) AS r, COUNT(*) AS n FROM "
            f"(SELECT OBJECT_CONSTRUCT_KEEP_NULL(*) AS o, SEQ8() AS sq FROM ({body}) x)) s "
            f"WHERE t.tracker_owner = CURRENT_USER() AND t.cache_key = {q(key)}")
    try:
        run_sql(conn, [stmt])
        return key, "ok"
    except Exception as e:  # one bad query never stops the rest
        return key, "error: " + str(e)[-200:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    try:
        rows = run_sql(a.connection, [
            f"DELETE FROM {TABLE} WHERE tracker_owner = CURRENT_USER() "
            f"AND COALESCE(last_used_at, refreshed_at) < DATEADD(day, -{KEEP_DAYS}, CURRENT_TIMESTAMP())",
            f"SELECT cache_key, sql_text, params::STRING AS p FROM {TABLE} WHERE tracker_owner = CURRENT_USER()"])[1]
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)[-300:]}))
        sys.exit(0)  # e.g. table not created yet: the app still reads live
    with ThreadPoolExecutor(max_workers=max(1, a.workers)) as ex:
        res = dict(ex.map(lambda r: warm_one(a.connection, r), rows))
    errors = {k[:12]: v for k, v in res.items() if v.startswith("error")}
    print(json.dumps({"ok": not errors, "queries": len(rows), "warmed": sum(v == "ok" for v in res.values()),
                      "skipped": sum(v == "skipped" for v in res.values()), "errors": errors}))
    # a failed warm only means the app reads that query live once; never fail the refresh for it
    sys.exit(0)


if __name__ == "__main__":
    main()
