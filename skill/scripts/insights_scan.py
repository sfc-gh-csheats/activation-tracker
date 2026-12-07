"""Run every Daily Insights query in scan.sql for the owner's whole AT_ACCOUNT scope in two bulk sessions.

  python3 insights_scan.py -c <conn> -o scan.json [--as-of-date YYYY-MM-DD] [--as-of-ts ISO-with-offset]

Defaults use this machine's local date/time (the user's timezone). Pass 1 runs freshness, health,
revenue_fallback, warehouse_signals, user_changes, engagement_inventory and engagement_recent. The product
cutoff (product_end) is then the latest observed product date + 1, capped at as_of_date (provisional; no
ingestion watermark). Pass 2 runs adoption, weekly_ai, coco_users, agent_users and si_users.
sales_book and engagement_detail are not run (scope is the tracker; detail needs a chosen activity_id).
Writes one JSON file: {as_of_date, as_of_ts, product_end, scope, results: {name: rows}}. Read-only.
"""
import argparse
import json
import re
from datetime import date, datetime, timedelta

from at_common import SKILL_DIR, run_sql

SCOPE = ("SELECT account_id, account_name FROM TEMP.CSHEATS_SALES_MONITORING.AT_ACCOUNT "
         "WHERE tracker_owner=CURRENT_USER()")
PASS1 = ["freshness", "health", "revenue_fallback", "warehouse_signals", "user_changes",
         "engagement_inventory", "engagement_recent"]
PASS2 = ["adoption", "weekly_ai", "coco_users", "agent_users", "si_users"]


def templates():
    text = (SKILL_DIR / "insights" / "queries" / "scan.sql").read_text()
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1].strip().rstrip(";") for i in range(1, len(parts), 2)}


def render(sql, **values):
    for key, value in values.items():
        sql = sql.replace("{{" + key + "}}", value)
    if "{{" in sql:
        raise ValueError("Unresolved placeholder in " + sql[:80])
    return sql


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--as-of-date")
    ap.add_argument("--as-of-ts")
    a = ap.parse_args()
    now = datetime.now().astimezone()
    as_of_date = date.fromisoformat(a.as_of_date or now.date().isoformat()).isoformat()
    as_of_ts = datetime.fromisoformat(a.as_of_ts or now.isoformat(timespec="seconds")).isoformat()
    tpl = templates()
    base = dict(scope_sql=SCOPE, as_of_date=as_of_date, as_of_ts=as_of_ts)
    first = run_sql(a.connection, [render(tpl[n], **base) for n in PASS1] + [SCOPE])
    results = dict(zip(PASS1, first))
    scope = first[-1]
    observed = [r["LAST_OBSERVED_DATE"] for r in results["freshness"]
                if r.get("SOURCE") == "PRODUCT_REVENUE" and r.get("LAST_OBSERVED_DATE")]
    latest = max(date.fromisoformat(str(d)[:10]) for d in observed) if observed else None
    product_end = min(latest + timedelta(days=1), date.fromisoformat(as_of_date)) if latest else date.fromisoformat(as_of_date)
    second = run_sql(a.connection, [render(tpl[n], **base, product_end=product_end.isoformat()) for n in PASS2])
    results.update(zip(PASS2, second))
    out = {"as_of_date": as_of_date, "as_of_ts": as_of_ts, "product_end": product_end.isoformat(),
           "product_end_basis": "latest observed product date + 1 (provisional)" if latest else "no product rows; as_of_date",
           "scope": scope, "results": results}
    json.dump(out, open(a.out, "w"), indent=1, default=str)
    print(json.dumps({"scope_accounts": len(scope), "product_end": out["product_end"],
                      "rows": {k: len(v) for k, v in results.items()}}, indent=1))


if __name__ == "__main__":
    main()
