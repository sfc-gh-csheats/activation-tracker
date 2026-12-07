"""Start, finalize or fail an owner-scoped Daily Insights snapshot (AT_INSIGHT_SNAPSHOT).

  python3 save_snapshot.py -c <conn> start  --run-id <uuid> [--mode refresh]
  python3 save_snapshot.py -c <conn> finish --run-id <uuid> --payload payload.json --status ready|partial
  python3 save_snapshot.py -c <conn> fail   --run-id <uuid> --status failed|blocked --error "<sanitized reason>"

`finish` validates the team_daily_insights_v2 structure against the CURRENT owner scope (AT_ACCOUNT) and the
live owner AT_NEXT_STEP ids, updates only the matching 'running' row, then reads the payload back and compares
scope. It is a structural check only; evidence checks remain the agent's job (team-integration.md).
"""
import argparse
import json
import sys
from datetime import datetime

from at_common import T, j, q, read_json, run_sql

SNAP = T + "AT_INSIGHT_SNAPSHOT"
WIDTH = {"health": 6, "adoption": 5, "engagement": 6, "exceptions": 4}
HEALTH = {"Attention", "Watch", "Healthy", "New", "Paused", "Unavailable"}
ACTION_LISTS = ("send_notes", "overdue", "recommendations", "completed", "discarded")


def validate(p, owner, scope, step_ids):
    errs = []
    if p.get("schema") != "team_daily_insights_v2":
        errs.append("schema must be team_daily_insights_v2")
    if p.get("owner") != owner:
        errs.append("owner must equal CURRENT_USER()")
    for key in ("generated_at", "valid_until"):
        try:
            if datetime.fromisoformat(p[key]).utcoffset() is None:
                errs.append(f"{key} needs an explicit offset")
        except (KeyError, TypeError, ValueError):
            errs.append(f"{key} missing or not ISO")
    if sorted(p.get("scope", [])) != sorted(scope):
        errs.append("scope must equal the owner's current AT_ACCOUNT ids")
    if len(p.get("metrics", [])) != 4:
        errs.append("exactly four metrics")
    for key in ("receipt", "coverage", "source_note"):
        if not isinstance(p.get(key), str) or not p[key].strip():
            errs.append(f"{key} must be a non-empty string")
    for key in ("news", "news_status"):
        if key in p:
            errs.append(f"{key} must not be persisted")
    for key, width in WIDTH.items():
        rows = p.get(key, [] if key == "exceptions" else None)
        if rows is None:
            errs.append(f"{key} missing")
            continue
        for row in rows:
            if row.get("account_id") not in scope or len(row.get("cells", [])) != width:
                errs.append(f"{key} row {row.get('account_id')} has wrong account or {len(row.get('cells', []))} cells (need {width})")
        ids = [r.get("account_id") for r in rows]
        if key in ("health", "engagement") and sorted(ids) != sorted(scope):
            errs.append(f"{key} needs exactly one row per scope account")
        if key == "adoption" and set(scope) - set(ids):
            errs.append("adoption needs at least one row per scope account")
    for row in p.get("health", []):
        if row.get("status") not in HEALTH:
            errs.append(f"health status {row.get('status')} not allowed")
        if "values" not in row:
            errs.append(f"health {row.get('account_id')} missing values")
    acts = p.get("actions", {})
    seen = set()
    for name in ACTION_LISTS:
        for item in acts.get(name, []):
            ident = (item.get("account_id"), item.get("id"))
            if ident in seen:
                errs.append(f"action {ident} appears twice")
            seen.add(ident)
            if name != "recommendations" and item.get("id") not in step_ids:
                errs.append(f"{name} id {item.get('id')} is not a current owner AT_NEXT_STEP")
    if len(acts.get("recommendations", [])) > 5:
        errs.append("at most five recommendations")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("action", choices=["start", "finish", "fail"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--mode", default="refresh", choices=["refresh"])
    ap.add_argument("--payload")
    ap.add_argument("--status")
    ap.add_argument("--error")
    a = ap.parse_args()
    rid = q(a.run_id)
    if a.action == "start":
        run_sql(a.connection, [f"""MERGE INTO {SNAP} t USING (SELECT CURRENT_USER() o, {rid} r, {q(a.mode)} m) s
 ON t.tracker_owner=s.o AND t.run_id=s.r
 WHEN NOT MATCHED THEN INSERT (tracker_owner,run_id,mode,status,started_at) VALUES (s.o,s.r,s.m,'running',CURRENT_TIMESTAMP())"""])
    elif a.action == "fail":
        if a.status not in ("failed", "blocked"):
            sys.exit("--status must be failed or blocked")
        run_sql(a.connection, [f"""UPDATE {SNAP} SET status={q(a.status)}, payload=NULL, finished_at=CURRENT_TIMESTAMP(), error={q((a.error or '')[:500])}
 WHERE tracker_owner=CURRENT_USER() AND run_id={rid} AND status='running'"""])
    else:
        if a.status not in ("ready", "partial"):
            sys.exit("--status must be ready or partial")
        payload = read_json(a.payload)
        ctx = run_sql(a.connection, [
            "SELECT CURRENT_USER() o",
            f"SELECT account_id FROM {T}AT_ACCOUNT WHERE tracker_owner=CURRENT_USER()",
            f"SELECT step_id FROM {T}AT_NEXT_STEP WHERE tracker_owner=CURRENT_USER()",
            f"SELECT COUNT(*) n FROM {SNAP} WHERE tracker_owner=CURRENT_USER() AND run_id={rid} AND status='running'"])
        owner = ctx[0][0]["O"]
        scope = [r["ACCOUNT_ID"] for r in ctx[1]]
        errs = validate(payload, owner, scope, {r["STEP_ID"] for r in ctx[2]})
        if int(ctx[3][0]["N"]) != 1:
            errs.append("expected exactly one 'running' row for this run_id")
        if errs:
            print(json.dumps({"saved": False, "errors": errs}, indent=1))
            sys.exit(1)
        run_sql(a.connection, [f"""UPDATE {SNAP} SET status={q(a.status)}, payload={j(payload)}, finished_at=CURRENT_TIMESTAMP(), error=NULL
 WHERE tracker_owner=CURRENT_USER() AND run_id={rid} AND status='running'"""])
    back = run_sql(a.connection, [f"SELECT status, payload:scope scope FROM {SNAP} WHERE tracker_owner=CURRENT_USER() AND run_id={rid}"])[0]
    result = {"action": a.action, "run_id": a.run_id, "rows": len(back), "status": back[0]["STATUS"] if back else None}
    if a.action == "finish":
        stored = json.loads(back[0]["SCOPE"]) if back and back[0]["SCOPE"] else []
        result["scope_matches"] = sorted(stored) == sorted(payload["scope"])
    print(json.dumps(result, indent=1))
    sys.exit(0 if back and result.get("scope_matches", True) else 1)


if __name__ == "__main__":
    main()
