"""Apply a batch of tracker projections in one session, then read every target back.

  python3 apply_projections.py -c <conn> plan.json [--dry-run]

plan.json = {"ops": [ {...}, ... ]}. Supported ops (all owner-scoped via CURRENT_USER()):
  meeting       account_id, meeting_id, meeting_date, notes_rich (meeting_gong_v1), [title, duration_minutes, attendees]
                (updates the row, or inserts it when the meeting is not in AT_MEETING yet). Never touches meetings
                people added in the app (meeting_id 'manual:...'), and keeps every my_next_steps tick a person made.
  data_source   account_id, source_name, status, notes_add, [direction, ingestion_pattern, profile]
  use_case      account_id, use_case_id, [use_case_name, short_description, delivery_state, discovery_origin,
                validation_state, handover, first_identified_on, last_evidence_on, product_area, go_live_date]
                (rows people added in the app, id 'manual-...', keep their update_source)
                (handover is merged into the stored one with safe_merge_handover; a new row needs use_case_name)
  journey       account_id, step_order, status, decision, evidence (list of "(Evidence: YYYY-MM-DD) ..." lines),
                owner, remaining  (never downgrades Done; replaces the single Owner:/Remaining: lines; a step a
                person ticked/unticked in the app (update_source='manual') keeps its status, only notes/decision change)
  journey_note  account_id, step_order, line   (append one historical line, no status change)
  note          RETIRED: the v2 app has no notes surface (Roadmap reads AT_USE_CASE.handover). Ignored with a warning.
  next_step     account_id, step_id, recommendation, rationale, status, action_kind, owner_name, owner_party,
                source_meeting_id, evidence, [due_date, timing_text, completion_evidence, promises_content, priority]
                (never reopens done/cancelled; completion_evidence is appended)
  contact       account_id, name, role, [is_primary, notes]  (never overwrites contacts people edited in the app)
  arch_decision account_id, decision, decided_on, source_meeting_id
  architecture  account_id, diagram_dot, summary, [force]  (backs up the current DOT into diagram_dot_prev; skips a
                diagram a person edited in the app (update_source='manual') unless force=true, i.e. the owner asked)
  activity      account_id, date                   (last_activity_date never regresses)
  stage         account_id, stage, entered_date, [stage_status]  (AT_ACCOUNT stage fields + AT_STAGE_HISTORY close/insert;
                forward-only; stage_status is only written when given)
Any op may carry `sources: ["email:<id>", ...]` naming the emails that justify it. With --syntheses, every gong_email
synthesis in that file gets its source.email.projection_review receipts filled from this run's read-back (in place),
ready for `write_ledger.py --status applied`.
Priority must be an integer (1 high, 2 medium, 3 low).
Prints a JSON receipt: per-op affected rows and read-back values. Exit code 1 if any op affected 0 rows.
"""
import argparse
import json
import sys

from at_common import T, j, q, read_json, run_sql
from synthesis_validation import safe_merge_handover

OWNER = "CURRENT_USER()"


def merged_handovers(conn, ops):
    ids = sorted({o["use_case_id"] for o in ops if o["op"] == "use_case" and o.get("handover")})
    if not ids:
        return {}
    rows = run_sql(conn, [f"SELECT use_case_id, handover FROM {T}AT_USE_CASE WHERE tracker_owner={OWNER} "
                          f"AND use_case_id IN ({','.join(q(i) for i in ids)})"])[0]
    return {r["USE_CASE_ID"]: json.loads(r["HANDOVER"]) if r["HANDOVER"] else {} for r in rows}


def existing_meetings(conn, ops):
    ids = sorted({o["meeting_id"] for o in ops if o["op"] == "meeting"})
    if not ids:
        return {}
    rows = run_sql(conn, [f"SELECT account_id, meeting_id, notes_rich FROM {T}AT_MEETING WHERE tracker_owner={OWNER} "
                          f"AND meeting_id IN ({','.join(q(i) for i in ids)})"])[0]
    # keyed by (account, meeting): merged duplicate SFDC ids can carry the same meeting_id
    return {(r["ACCOUNT_ID"], r["MEETING_ID"]): json.loads(r["NOTES_RICH"]) if r["NOTES_RICH"] else {} for r in rows}


def keep_ticks(new, old):
    """Carry over done=true from items a person ticked in the app (matched by action_id, else by text)."""
    done = {(i.get("action_id") or i.get("text")) for i in (old or {}).get("my_next_steps", []) or []
            if isinstance(i, dict) and i.get("done")}
    if "my_next_steps" not in new:
        return new
    return {**new, "my_next_steps": [dict(i, done=True) if (i.get("action_id") or i.get("text")) in done else i
                                     for i in new["my_next_steps"] or []]}


def priority(v):
    """AT_NEXT_STEP.PRIORITY is NUMBER: accept 1-3 or high/medium/low."""
    return {"high": 1, "medium": 2, "low": 3}.get(str(v).strip().lower(), None) or int(v)


def build(o, existing):
    a = q(o["account_id"])
    op = o["op"]
    if op == "meeting":
        if str(o["meeting_id"]).startswith("manual:"):
            raise ValueError("meeting ops must never target a meeting added in the app (manual:...)")
        nr = keep_ticks(o["notes_rich"], existing.get("meetings", {}).get((o["account_id"], o["meeting_id"])))
        return f"""MERGE INTO {T}AT_MEETING t USING (SELECT {OWNER} o, {a} a, {q(o['meeting_id'])} m) s
 ON t.tracker_owner=s.o AND t.account_id=s.a AND t.meeting_id=s.m
 WHEN MATCHED THEN UPDATE SET meeting_date={q(o['meeting_date'])}, notes_rich={j(nr)},
   notes_summary={q(nr.get('summary'))}, short_summary={q((nr.get('summary') or '')[:500])},
   title=COALESCE({q(o.get('title'))}, title), duration_minutes=COALESCE({o.get('duration_minutes') or 'NULL'}, duration_minutes),
   attendees=COALESCE({q(o.get('attendees'))}, attendees), source='gong', update_source='transcript',
   last_updated_at=CURRENT_TIMESTAMP(), last_updated_by='refresh'
 WHEN NOT MATCHED THEN INSERT (tracker_owner,meeting_id,account_id,meeting_date,title,attendees,short_summary,notes_summary,notes_rich,
   duration_minutes,source,update_source,last_updated_at,last_updated_by)
 VALUES (s.o,s.m,s.a,{q(o['meeting_date'])},{q(o.get('title'))},{q(o.get('attendees'))},{q((nr.get('summary') or '')[:500])},
   {q(nr.get('summary'))},{j(nr)},{o.get('duration_minutes') or 'NULL'},'gong','transcript',CURRENT_TIMESTAMP(),'refresh')"""
    if op == "data_source":
        prof = j(o["profile"]) if o.get("profile") else "NULL"
        return f"""MERGE INTO {T}AT_DATA_SOURCE t USING (SELECT {OWNER} o, {a} a, {q(o['source_name'])} n) s
 ON t.tracker_owner=s.o AND t.account_id=s.a AND t.source_name=s.n
 WHEN MATCHED THEN UPDATE SET status={q(o['status'])}, direction=COALESCE({q(o.get('direction'))}, direction),
   ingestion_pattern=COALESCE({q(o.get('ingestion_pattern'))}, ingestion_pattern),
   notes=COALESCE(notes || ' ', '') || {q(o['notes_add'])}, profile=COALESCE({prof}, profile),
   update_source='transcript', last_updated_at=CURRENT_TIMESTAMP()
 WHEN NOT MATCHED THEN INSERT (tracker_owner,account_id,source_name,direction,ingestion_pattern,status,notes,update_source,last_updated_at,profile)
   VALUES (s.o,s.a,s.n,{q(o.get('direction'))},{q(o.get('ingestion_pattern'))},{q(o['status'])},{q(o['notes_add'])},'transcript',CURRENT_TIMESTAMP(),{prof})"""
    if op == "use_case":
        ho = o.get("handover")
        merged = safe_merge_handover(existing.get("handovers", {}).get(o["use_case_id"], {}), ho) if ho else None
        hv = j(merged) if merged is not None else "NULL"
        f = lambda k: q(o.get(k))
        return f"""MERGE INTO {T}AT_USE_CASE t USING (SELECT {OWNER} o, {a} a, {q(o['use_case_id'])} id) s
 ON t.tracker_owner=s.o AND t.account_id=s.a AND t.use_case_id=s.id
 WHEN MATCHED THEN UPDATE SET short_description=COALESCE({f('short_description')}, short_description),
   delivery_state=COALESCE({f('delivery_state')}, delivery_state), validation_state=COALESCE({f('validation_state')}, validation_state),
   handover=COALESCE({hv}, handover), go_live_date=COALESCE({f('go_live_date')}::DATE, go_live_date),
   first_identified_on=LEAST(COALESCE(first_identified_on, {f('first_identified_on')}::DATE), COALESCE({f('first_identified_on')}::DATE, first_identified_on)),
   last_evidence_on=GREATEST(COALESCE(last_evidence_on, {f('last_evidence_on')}::DATE), COALESCE({f('last_evidence_on')}::DATE, last_evidence_on)),
   update_source=IFF(t.update_source='manual' OR t.use_case_id LIKE 'manual-%', t.update_source, 'transcript'),
    last_updated_at=CURRENT_TIMESTAMP()
 WHEN NOT MATCHED AND {f('use_case_name')} IS NOT NULL THEN INSERT (tracker_owner,account_id,use_case_name,status,description,product_area,update_source,last_updated_at,
   use_case_id,delivery_state,discovery_origin,validation_state,short_description,handover,first_identified_on,last_evidence_on,go_live_date)
   VALUES (s.o,s.a,{f('use_case_name')},'Discovered',{f('short_description')},{f('product_area')},'transcript',CURRENT_TIMESTAMP(),
   s.id,{f('delivery_state')},{f('discovery_origin')},{f('validation_state')},{f('short_description')},{hv},{f('first_identified_on')},{f('last_evidence_on')},{f('go_live_date')}::DATE)"""
    if op == "journey":
        lines = "\n".join(o["evidence"])
        return f"""UPDATE {T}AT_CUSTOMER_JOURNEY_STEP SET status=CASE
  WHEN status='Not Planned' OR update_source='manual' THEN status
  WHEN DECODE({q(o['status'])},'Not Started',0,'In Progress',1,'Done',2,0) > DECODE(status,'Not Started',0,'In Progress',1,'Done',2,0)
  THEN {q(o['status'])} ELSE status END,
 decision={q(o['decision'])},
 notes=REGEXP_REPLACE(REGEXP_REPLACE(COALESCE(notes,''),'(^|\\n)Owner:[^\\n]*',''),'(^|\\n)Remaining:[^\\n]*','')
   || {q(chr(10) + lines + chr(10) + 'Owner: ' + o['owner'] + chr(10) + 'Remaining: ' + o['remaining'])},
 update_source=IFF(update_source='manual', update_source, 'transcript'), updated_at=CURRENT_TIMESTAMP()
 WHERE tracker_owner={OWNER} AND account_id={a} AND step_order={int(o['step_order'])}"""
    if op == "journey_note":
        return f"""UPDATE {T}AT_CUSTOMER_JOURNEY_STEP SET notes=COALESCE(notes,'') || {q(chr(10) + o['line'])}, updated_at=CURRENT_TIMESTAMP()
 WHERE tracker_owner={OWNER} AND account_id={a} AND step_order={int(o['step_order'])}"""
    if op == "next_step":
        sig = {"evidence": o["evidence"], "promises_content": bool(o.get("promises_content"))}
        ce = o.get("completion_evidence") or []
        if ce:
            sig["completion_evidence"] = ce
        return f"""MERGE INTO {T}AT_NEXT_STEP t USING (SELECT {OWNER} o, {q(o['step_id'])} id, {j(ce)} ce) s
 ON t.tracker_owner=s.o AND t.step_id=s.id AND t.account_id={a}
 WHEN MATCHED THEN UPDATE SET status=CASE WHEN t.status IN ('done','cancelled') THEN t.status ELSE {q(o['status'])} END,
   rationale=COALESCE({q(o.get('rationale'))}, rationale), due_date=COALESCE({q(o.get('due_date'))}::DATE, due_date),
   timing_text=COALESCE({q(o.get('timing_text'))}, timing_text),
   source_signals=CASE WHEN ARRAY_SIZE(s.ce)>0 THEN OBJECT_INSERT(COALESCE(t.source_signals, OBJECT_CONSTRUCT()), 'completion_evidence',
     ARRAY_CAT(COALESCE(t.source_signals:completion_evidence, ARRAY_CONSTRUCT()), s.ce), TRUE) ELSE t.source_signals END,
   updated_at=CURRENT_TIMESTAMP(), updated_by='refresh'
 WHEN NOT MATCHED THEN INSERT (tracker_owner,step_id,account_id,recommendation,rationale,priority,status,source_signals,created_at,updated_at,
   updated_by,owner_name,owner_party,due_date,timing_text,source_meeting_id,action_kind)
 VALUES (s.o,s.id,{a},{q(o['recommendation'])},{q(o.get('rationale'))},{priority(o.get('priority', 2))},{q(o['status'])},{j(sig)},CURRENT_TIMESTAMP(),
   CURRENT_TIMESTAMP(),'refresh',{q(o['owner_name'])},{q(o['owner_party'])},{q(o.get('due_date'))}::DATE,{q(o.get('timing_text'))},
   {q(o['source_meeting_id'])},{q(o['action_kind'])})"""
    if op == "contact":
        src = q("email" if any(str(x).startswith("email:") for x in o.get("sources") or []) else "transcript")
        return f"""MERGE INTO {T}AT_CONTACT t USING (SELECT {OWNER} o, {a} a, {q(o['name'])} n) s
 ON t.tracker_owner=s.o AND t.account_id=s.a AND t.name=s.n
 WHEN MATCHED AND COALESCE(t.update_source,'') <> 'manual' THEN UPDATE SET role=COALESCE({q(o.get('role'))}, role), notes=COALESCE(notes || ' ', '') || COALESCE({q(o.get('notes'))}, ''),
   update_source={src}, last_updated_at=CURRENT_TIMESTAMP()
 WHEN NOT MATCHED THEN INSERT (tracker_owner,account_id,name,role,is_primary,notes,update_source,last_updated_at)
 VALUES (s.o,s.a,s.n,{q(o.get('role'))},{'TRUE' if o.get('is_primary') else 'FALSE'},{q(o.get('notes'))},{src},CURRENT_TIMESTAMP())"""
    if op == "arch_decision":
        return f"""MERGE INTO {T}AT_ARCHITECTURE_DECISION t USING (SELECT {OWNER} o, ABS(HASH({OWNER}||'|'||{a}||'|'||{q(o['decision'])})) id) s
 ON t.tracker_owner=s.o AND t.decision_id=s.id
 WHEN NOT MATCHED THEN INSERT (tracker_owner,decision_id,account_id,decision,decided_on,source_meeting_id,update_source,last_updated_at)
 VALUES (s.o,s.id,{a},{q(o['decision'])},{q(o['decided_on'])},{q(o['source_meeting_id'])},'transcript',CURRENT_TIMESTAMP())"""
    if op == "architecture":
        return f"""UPDATE {T}AT_ARCHITECTURE SET diagram_dot_prev=diagram_dot, diagram_dot={q(o['diagram_dot'])},
 summary=COALESCE({q(o.get('summary'))}, summary), diagram_generated_at=CURRENT_TIMESTAMP(), last_updated_at=CURRENT_TIMESTAMP()
 WHERE tracker_owner={OWNER} AND account_id={a} AND diagram_dot IS DISTINCT FROM {q(o['diagram_dot'])}
   {'' if o.get('force') else "AND COALESCE(update_source,'') <> 'manual'"}"""
    if op == "activity":
        d = q(o["date"])
        return f"""UPDATE {T}AT_ACCOUNT SET last_activity_date=GREATEST(COALESCE(last_activity_date,{d}::DATE),{d}::DATE)
 WHERE tracker_owner={OWNER} AND account_id={a} AND {d}::DATE<=CURRENT_DATE()"""
    if op == "stage":
        o = {**o, "stage": STAGE_ALIASES.get(o["stage"], o["stage"])}
        if o["stage"] not in STAGES or o.get("stage_status", "On-Track") not in STAGE_STATUS:
            raise ValueError(f"stage must be one of {STAGES} and stage_status one of {STAGE_STATUS}")
        st, d = q(o["stage"]), q(o["entered_date"])
        ss = q(o["stage_status"]) if o.get("stage_status") else "stage_status"
        hid = f"ABS(HASH({OWNER}||'|'||{a}||'|'||{st}||'|'||{d}))"
        # FORWARD-ONLY: automation may never move an account backwards (people can, in the app).
        rank = lambda col: ("CASE " + col + " WHEN 'Kickoff' THEN 1 WHEN 'Discovery' THEN 1 WHEN 'Foundations' THEN 2 "
                            "WHEN 'Use-Case Build' THEN 3 WHEN 'Go-Live' THEN 4 WHEN 'Adoption/Expansion' THEN 5 ELSE 0 END")
        ok = (f"(SELECT COUNT(*) FROM {T}AT_ACCOUNT WHERE tracker_owner={OWNER} AND account_id={a} "
              f"AND {rank('current_stage')} <= {rank(st)})")
        changed = (f"(SELECT COUNT(*) FROM {T}AT_ACCOUNT WHERE tracker_owner={OWNER} AND account_id={a} "
                   f"AND current_stage IS DISTINCT FROM {st} AND {rank('current_stage')} < {rank(st)})")
        # history first (they read the OLD stage), then the account row; a no-op when the stage is unchanged
        return [f"""UPDATE {T}AT_STAGE_HISTORY SET exited_at={d}::TIMESTAMP
 WHERE tracker_owner={OWNER} AND account_id={a} AND exited_at IS NULL AND stage IS DISTINCT FROM {st} AND {changed}>0""",
                f"""INSERT INTO {T}AT_STAGE_HISTORY (tracker_owner,history_id,account_id,stage,entered_at)
 SELECT {OWNER},{hid},{a},{st},{d}::TIMESTAMP WHERE {changed}>0
   AND NOT EXISTS (SELECT 1 FROM {T}AT_STAGE_HISTORY h WHERE h.tracker_owner={OWNER} AND h.history_id={hid})""",
                f"""UPDATE {T}AT_ACCOUNT SET current_stage={st}, stage_status={ss},
   stage_entered_date=IFF(current_stage IS DISTINCT FROM {st}, {d}::DATE, stage_entered_date),
   last_updated_at=CURRENT_TIMESTAMP(), last_updated_by='refresh'
 WHERE tracker_owner={OWNER} AND account_id={a} AND {ok}>0"""]
    raise ValueError(f"Unknown op {op}")


READBACK = {
    "meeting": ("AT_MEETING", "meeting_id", "meeting_date::STRING"),
    "data_source": ("AT_DATA_SOURCE", "source_name", "status"),
    "use_case": ("AT_USE_CASE", "use_case_id", "delivery_state"),
    "journey": ("AT_CUSTOMER_JOURNEY_STEP", "step_order", "status"),
    "journey_note": ("AT_CUSTOMER_JOURNEY_STEP", "step_order", "status"),
    "next_step": ("AT_NEXT_STEP", "step_id", "status"),
    "contact": ("AT_CONTACT", "name", "role"),
    "architecture": ("AT_ARCHITECTURE", "account_id", "LENGTH(diagram_dot)::STRING"),
    "activity": ("AT_ACCOUNT", "account_id", "last_activity_date::STRING"),
    "stage": ("AT_ACCOUNT", "account_id", "current_stage || ' / ' || stage_status"),
}
KEY_FIELD = {"meeting": "meeting_id", "data_source": "source_name", "use_case": "use_case_id", "journey": "step_order",
             "journey_note": "step_order", "next_step": "step_id", "contact": "name",
             "architecture": "account_id", "activity": "account_id", "stage": "account_id"}
# which app surface each op changes, for email projection_review receipts (email-enrichment.md)
SURFACE = {"meeting": ["meetings"], "next_step": ["next_steps"], "use_case": ["overview", "roadmap"],
           "journey": ["journey"], "journey_note": ["journey"], "data_source": ["architecture"],
           "arch_decision": ["architecture"], "architecture": ["architecture"],
           "contact": ["overview"], "activity": ["portfolio"], "stage": ["overview", "portfolio"]}
PROGRESS_SURFACES = ("overview", "journey", "architecture", "roadmap")
STAGES = ("Kickoff", "Foundations", "Use-Case Build", "Go-Live", "Adoption/Expansion")
STAGE_ALIASES = {"Discovery": "Kickoff"}  # retired stage: treated as Kickoff
STAGE_STATUS = ("On-Track", "At-Risk", "Stalled")


def readback_sql(o):
    if o["op"] not in READBACK:
        return None
    table, key, value = READBACK[o["op"]]
    return (f"SELECT {value} AS v FROM {T}{table} WHERE tracker_owner={OWNER} AND account_id={q(o['account_id'])} "
            f"AND {key}::STRING={q(str(o[KEY_FIELD[o['op']]]))}")


def affected(result):
    row = result[0] if result else {}
    return sum(int(v) for k, v in row.items() if "rows" in k.lower() and "multi" not in k.lower() and str(v).isdigit())


def email_receipts(syntheses, ops, receipt, in_window):
    """Fill source.email.projection_review for every gong_email synthesis from this run's verified receipt.
    An op counts for an email when its `sources` list names that email's ledger meeting_id ('email:<id>')."""
    from email_validation import SURFACES
    for p in syntheses.values():
        s = p["source"]
        if s.get("source_type") != "gong_email":
            continue
        mid, cls = s["meeting_id"], s["email"].get("classification")
        review = {}
        for o, r in zip(ops, receipt):
            if mid in (o.get("sources") or []) and r["rows"] > 0:
                for surf in SURFACE.get(o["op"], []):
                    review.setdefault(surf, {"status": "verified_change", "reason": "Projected and read back this run.",
                                             "targets": []})["targets"].append(f"{o['op']}:{r['key']} -> {r['read_back']}")
        review["emails"] = {"status": "verified_change", "reason": "Ledger row with source.email for the Emails tab.",
                            "targets": [f"AT_TRANSCRIPT_EXTRACTION:{mid}|{s['fingerprint'][:12]}"]}
        for surf in SURFACES:
            if surf in review:
                continue
            if surf in PROGRESS_SURFACES and cls in ("substantive", "mixed") and not in_window.get(s["account_id"], False):
                review[surf] = {"status": "deferred_window", "reason": "Account outside the 365-day window; facts kept in synthesis.", "targets": []}
            elif surf in ("consumption", "waf"):
                review[surf] = {"status": "verified_no_change", "reason": "Emails never write telemetry or WAF.", "targets": []}
            elif surf == "meetings":
                review[surf] = {"status": "verified_no_change", "reason": "No AT_MEETING rows created from email.", "targets": []}
            else:
                review[surf] = {"status": "verified_no_change", "reason": "Reviewed; no new evidence for this surface.", "targets": []}
        s["email"]["projection_review"] = review


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("plan")
    ap.add_argument("--dry-run", action="store_true", help="print the SQL only")
    ap.add_argument("--syntheses", help="syntheses.json: email projection_review receipts are written into it in place")
    a = ap.parse_args()
    ops = read_json(a.plan)["ops"]
    retired = [o for o in ops if o["op"] == "note"]
    if retired:
        print(f"warning: ignored {len(retired)} retired 'note' op(s); the v2 app has no notes surface", file=sys.stderr)
        ops = [o for o in ops if o["op"] != "note"]
    existing = ({"handovers": {}, "meetings": {}} if a.dry_run else
                {"handovers": merged_handovers(a.connection, ops), "meetings": existing_meetings(a.connection, ops)})
    built = [build(o, existing) for o in ops]
    groups = [b if isinstance(b, list) else [b] for b in built]
    stmts = [s for g in groups for s in g]
    if a.dry_run:
        print(";\n\n".join(stmts) + ";")
        return
    flat = iter(run_sql(a.connection, stmts))
    results = []
    for o, g in zip(ops, groups):
        res = [next(flat) for _ in g]
        results.append(res[-1] if o["op"] == "stage" else res[0])
    checks = [s for s in (readback_sql(o) for o in ops) if s]
    reads = iter(run_sql(a.connection, checks)) if checks else iter([])
    receipt, failed = [], 0
    for o, res in zip(ops, results):
        n = affected(res)
        rows_back = next(reads) if o["op"] in READBACK else None
        back = rows_back[0]["V"] if rows_back else None
        # 0 rows is expected when nothing changed or a person's in-app edit was protected
        if n == 0 and o["op"] not in ("architecture", "arch_decision", "contact"):
            failed += 1
        receipt.append({"op": o["op"], "account_id": o["account_id"], "key": o.get(KEY_FIELD.get(o["op"], ""), o.get("decision")),
                        "rows": n, "read_back": back})
    if a.syntheses:
        syn = read_json(a.syntheses)
        accts = sorted({p["source"]["account_id"] for p in syn.values()})
        win = [] if not accts else run_sql(a.connection, [f"SELECT account_id, IFF(COALESCE(kickoff_date, reset_date) IS NOT NULL AND DATEDIFF('day', COALESCE(kickoff_date, reset_date), CURRENT_DATE()) < 365, TRUE, FALSE) w "
                                     f"FROM {T}AT_ACCOUNT WHERE tracker_owner={OWNER} AND account_id IN ({','.join(q(x) for x in accts)})"])[0]
        email_receipts(syn, ops, receipt, {r["ACCOUNT_ID"]: str(r["W"]).lower() == "true" for r in win})
        json.dump(syn, open(a.syntheses, "w"), indent=1)
    print(json.dumps({"ops": len(ops), "zero_row_ops": failed, "receipt": receipt}, indent=1))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
