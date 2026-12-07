"""REFRESH housekeeping in one session: consumption snapshot, 14-day stale discard and checklist done-sync.

  python3 housekeeping.py -c <conn> consumption [--force]   # refresh step 1 (via refresh_prep): one MERGE into AT_CONSUMPTION_METRIC (today)
  python3 housekeeping.py -c <conn> healthy                 # refresh step 1 (via refresh_prep): healthy figures for the deployed app
  python3 housekeeping.py -c <conn> discard [--dry-run]     # refresh step 6: auto-discard stale open actions (after emails!)
  python3 housekeeping.py -c <conn> contact-emails          # refresh step 6: fill AT_CONTACT.email from exact Gong attendee matches
  python3 housekeeping.py -c <conn> sync-done               # refresh step 6: tick MEETING.my_next_steps for done actions
  python3 housekeeping.py -c <conn> post                    # step 6 in one call: discard, then contact-emails + sync-done in parallel

consumption: skips when today's snapshot already exists unless --force. credits=last30=c30, days31_60=c30_prior,
  days61_90=c90-c30-c30_prior, trend Up/Down/Flat at +/-10%. Prints one compact line per account with the change vs
  the previous snapshot and flags any jump over 2x (sanity check; never write inflated multiples by hand).
discard: open/in_progress owner actions whose age basis (earliest SOURCE_SIGNALS:evidence[].date, else CREATED_AT) is
  more than 14 days before local today and that have no due_date on or after today -> 'cancelled', RATIONALE note,
  SOURCE_SIGNALS:auto_discarded_on. Never DELETE. Cancelled checklist items keep done=false (the app reads status).
sync-done: sets done=true on MEETING.notes_rich.my_next_steps items whose action_id is a 'done' AT_NEXT_STEP.
All statements are owner-scoped with CURRENT_USER(); uses joins/CTEs, no correlated scalar subqueries.
"""
import argparse
import json
from datetime import date

from at_common import T, q, run_sql

USAGE = "SNOW_CERTIFIED.SNOWFLAKE_ACCOUNT_DEPLOYMENT.AGG_SNOWFLAKE_ACCOUNT_CREDIT_USAGE_TRAILING"
SRC = f"""SELECT a.account_id, COALESCE(c.c30,0) c30, COALESCE(c.c30p,0) c30p,
  COALESCE(c.c90,0)-COALESCE(c.c30,0)-COALESCE(c.c30p,0) c6190,
  IFF(COALESCE(c.c30,0)>1.1*COALESCE(c.c30p,0),'Up',IFF(COALESCE(c.c30,0)<0.9*COALESCE(c.c30p,0),'Down','Flat')) tr
 FROM {T}AT_ACCOUNT a LEFT JOIN (SELECT SALESFORCE_ACCOUNT_ID id,
   ROUND(SUM(CREDITS_COMPUTE_WAREHOUSE_TRAILING_30_DAY),1) c30, ROUND(SUM(CREDITS_COMPUTE_WAREHOUSE_TRAILING_30_DAY_PRIOR),1) c30p,
   ROUND(SUM(CREDITS_COMPUTE_WAREHOUSE_TRAILING_90_DAY),1) c90 FROM {USAGE}
   WHERE SALESFORCE_ACCOUNT_ID IN (SELECT account_id FROM {T}AT_ACCOUNT WHERE tracker_owner=CURRENT_USER()) GROUP BY 1) c
 ON c.id=a.account_id WHERE a.tracker_owner=CURRENT_USER()"""


def consumption(conn, force, today):
    d = q(today)
    exists = run_sql(conn, [f"SELECT COUNT(*) n FROM {T}AT_CONSUMPTION_METRIC WHERE tracker_owner=CURRENT_USER() AND as_of_date={d}::DATE"])[0]
    if int(exists[0]["N"]) and not force:
        print(json.dumps({"consumption": "skipped", "reason": f"snapshot for {today} already exists (use --force)"}))
        return
    merge = f"""MERGE INTO {T}AT_CONSUMPTION_METRIC t USING (SELECT CURRENT_USER() o, s.* FROM ({SRC}) s) s
 ON t.tracker_owner=s.o AND t.account_id=s.account_id AND t.as_of_date={d}::DATE
 WHEN MATCHED THEN UPDATE SET credits=s.c30, run_rate=ROUND(s.c30), trend=s.tr, last30=s.c30, days31_60=s.c30p,
   days61_90=s.c6190, update_source='refresh', last_updated_at=CURRENT_TIMESTAMP()
 WHEN NOT MATCHED THEN INSERT (tracker_owner,account_id,as_of_date,credits,run_rate,trend,last30,days31_60,days61_90,update_source,last_updated_at)
   VALUES (s.o,s.account_id,{d}::DATE,s.c30,ROUND(s.c30),s.tr,s.c30,s.c30p,s.c6190,'refresh',CURRENT_TIMESTAMP())"""
    compare = f"""WITH r AS (SELECT account_id, as_of_date, last30, trend,
   ROW_NUMBER() OVER (PARTITION BY account_id ORDER BY as_of_date DESC) rn
   FROM {T}AT_CONSUMPTION_METRIC WHERE tracker_owner=CURRENT_USER())
 SELECT a.account_name, cur.last30 now30, cur.trend, prev.last30 prev30, prev.as_of_date::STRING prev_date
 FROM {T}AT_ACCOUNT a LEFT JOIN r cur ON cur.account_id=a.account_id AND cur.rn=1
 LEFT JOIN r prev ON prev.account_id=a.account_id AND prev.rn=2
 WHERE a.tracker_owner=CURRENT_USER() ORDER BY a.account_name"""
    res = run_sql(conn, [merge, compare])
    rows = res[1]
    print(json.dumps({"consumption": "merged", "as_of_date": today, "result": res[0][0]}))
    for r in rows:
        now, prev = float(r["NOW30"] or 0), float(r["PREV30"] or 0)
        flag = " CHECK: >2x jump vs previous snapshot" if prev > 0 and (now > 2 * prev or now < prev / 2) else ""
        print(f"  {r['ACCOUNT_NAME'][:28]:28} last30={now:>9.1f} trend={r['TREND']:4} prev={prev:>9.1f} ({r['PREV_DATE']}){flag}")


def discard(conn, dry_run, today):
    d = q(today)
    cand = f"""WITH ev AS (SELECT n.step_id, MIN(TRY_TO_DATE(e.value:date::STRING)) d
   FROM {T}AT_NEXT_STEP n, LATERAL FLATTEN(input=>n.source_signals:evidence, outer=>TRUE) e
   WHERE n.tracker_owner=CURRENT_USER() AND n.status IN ('open','in_progress') GROUP BY 1)
 SELECT n.step_id FROM {T}AT_NEXT_STEP n JOIN ev ON ev.step_id=n.step_id
 WHERE n.tracker_owner=CURRENT_USER() AND n.status IN ('open','in_progress')
   AND COALESCE(ev.d, n.created_at::DATE) < DATEADD(day,-14,{d}::DATE)
   AND (n.due_date IS NULL OR n.due_date < {d}::DATE)"""
    listing = f"""SELECT a.account_name, n.step_id, n.owner_name, LEFT(n.recommendation,90) rec
 FROM {T}AT_NEXT_STEP n JOIN {T}AT_ACCOUNT a ON a.tracker_owner=n.tracker_owner AND a.account_id=n.account_id
 WHERE n.tracker_owner=CURRENT_USER() AND n.step_id IN ({cand}) ORDER BY 1"""
    rows = run_sql(conn, [listing])[0]
    print(json.dumps({"discard": "dry_run" if dry_run else "apply", "count": len(rows)}))
    for r in rows:
        print(f"  {r['ACCOUNT_NAME'][:22]:22} {r['STEP_ID'][:40]:40} {str(r['OWNER_NAME'])[:20]:20} {r['REC']}")
    if dry_run or not rows:
        return
    note = q(f" Auto-discarded {today}: open over 14 days with no completion evidence.")
    upd = f"""UPDATE {T}AT_NEXT_STEP SET status='cancelled', rationale=COALESCE(rationale,'') || {note},
   source_signals=OBJECT_INSERT(COALESCE(source_signals, OBJECT_CONSTRUCT()), 'auto_discarded_on', {d}, TRUE),
   updated_at=CURRENT_TIMESTAMP(), updated_by='refresh'
 WHERE tracker_owner=CURRENT_USER() AND status IN ('open','in_progress') AND step_id IN ({cand})"""
    print(json.dumps({"updated": run_sql(conn, [upd])[0][0]}))


def sync_done(conn):
    upd = f"""UPDATE {T}AT_MEETING m SET notes_rich=OBJECT_INSERT(m.notes_rich, 'my_next_steps', s.items, TRUE),
   last_updated_at=CURRENT_TIMESTAMP(), last_updated_by='refresh'
 FROM (WITH items AS (SELECT m2.meeting_id, m2.account_id, f.index i, f.value v
         FROM {T}AT_MEETING m2, LATERAL FLATTEN(input=>m2.notes_rich:my_next_steps) f WHERE m2.tracker_owner=CURRENT_USER())
       SELECT x.meeting_id, x.account_id,
         ARRAY_AGG(IFF(n.status='done' AND x.v:done::BOOLEAN IS DISTINCT FROM TRUE,
                       OBJECT_INSERT(x.v, 'done', TRUE, TRUE), x.v)) WITHIN GROUP (ORDER BY x.i) items,
         COUNT_IF(n.status='done' AND x.v:done::BOOLEAN IS DISTINCT FROM TRUE) changed
       FROM items x LEFT JOIN {T}AT_NEXT_STEP n ON n.tracker_owner=CURRENT_USER() AND n.step_id=x.v:action_id::STRING
       GROUP BY 1,2 HAVING changed>0) s
 WHERE m.tracker_owner=CURRENT_USER() AND m.meeting_id=s.meeting_id AND m.account_id=s.account_id"""
    print(json.dumps({"sync_done": run_sql(conn, [upd])[0][0]}))


def healthy(conn):
    """Save this owner's healthy-consumption figures to AT_HEALTHY_CONSUMPTION. The deployed app runs as a service that
    cannot read the row-access-protected SDA view, so its colour dots and healthy tiles read this table."""
    merge = f"""MERGE INTO {T}AT_HEALTHY_CONSUMPTION t
USING (
  WITH a AS (SELECT account_id FROM {T}AT_ACCOUNT WHERE tracker_owner=CURRENT_USER()),
  s AS (SELECT c.*, COUNT(*) OVER (PARTITION BY salesforce_account_id) n FROM SALES.RAVEN.SDA_CONSUMPTION_SUMMARY_VIEW c
        WHERE salesforce_account_id IN (SELECT account_id FROM a))
  SELECT salesforce_account_id account_id, capacity_available - capacity_usage_remaining actual,
         contract_prediction_value_running_target target, contract_start_date::DATE cstart FROM s WHERE n=1) src
ON t.tracker_owner=CURRENT_USER() AND t.account_id=src.account_id
WHEN MATCHED THEN UPDATE SET actual_consumption=src.actual, healthy_target=src.target, contract_start=src.cstart, as_of=CURRENT_TIMESTAMP()
WHEN NOT MATCHED THEN INSERT (tracker_owner, account_id, actual_consumption, healthy_target, contract_start)
  VALUES (CURRENT_USER(), src.account_id, src.actual, src.target, src.cstart)"""
    print(json.dumps({"healthy": run_sql(conn, [merge])[0][0]}))


def contact_emails(conn):
    """Fill AT_CONTACT.email only when a Gong attendee on the same account has the exact same name and exactly one
    customer email. Never guesses (no name-pattern emails); Salesforce contact emails are masked for SALES_ENGINEER."""
    merge = f"""MERGE INTO {T}AT_CONTACT t
USING (
  WITH kc AS (SELECT account_id, name,
                     LOWER(TRIM(REGEXP_REPLACE(REGEXP_REPLACE(name, '\\\\(.*?\\\\)', ''), '\\\\s+', ' '))) nkey
              FROM {T}AT_CONTACT WHERE tracker_owner=CURRENT_USER() AND email IS NULL),
  g AS (SELECT salesforce_account_id account_id,
               LOWER(TRIM(REGEXP_REPLACE(gong_conversation_participant_name, '\\\\s+', ' '))) nkey,
               LOWER(TRIM(gong_conversation_participant_email)) email
        FROM SNOW_CERTIFIED.SALESFORCE_ACCOUNT.FCT_GONG_CALL_PARTICIPANT
        WHERE gong_conversation_participant_affiliation='non_company'
          AND gong_conversation_participant_email ILIKE '%_@_%._%'
          AND gong_conversation_participant_email NOT ILIKE '%snowflake.com'
          AND salesforce_account_id IN (SELECT account_id FROM kc)),
  m AS (SELECT account_id, nkey, MIN(email) email FROM g GROUP BY 1,2 HAVING COUNT(DISTINCT email)=1)
  SELECT kc.account_id, kc.name, m.email FROM kc JOIN m ON m.account_id=kc.account_id AND m.nkey=kc.nkey) s
ON t.tracker_owner=CURRENT_USER() AND t.account_id=s.account_id AND t.name=s.name AND t.email IS NULL
WHEN MATCHED THEN UPDATE SET email=s.email, email_source='gong_attendee'"""
    print(json.dumps({"contact_emails": run_sql(conn, [merge])[0][0]}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("action", choices=["consumption", "healthy", "discard", "sync-done", "contact-emails", "post"])
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--today", default=date.today().isoformat(), help="local date (default: this machine's date)")
    a = ap.parse_args()
    today = date.fromisoformat(a.today).isoformat()
    if a.action == "consumption":
        consumption(a.connection, a.force, today)
    elif a.action == "discard":
        discard(a.connection, a.dry_run, today)
    elif a.action == "post":
        # discard first (it must follow every email apply); the other two touch different tables
        discard(a.connection, a.dry_run, today)
        if not a.dry_run:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(2) as ex:
                for f in [ex.submit(contact_emails, a.connection), ex.submit(sync_done, a.connection)]:
                    f.result()
    elif a.action == "healthy":
        healthy(a.connection)
    elif a.action == "contact-emails":
        contact_emails(a.connection)
    else:
        sync_done(a.connection)


if __name__ == "__main__":
    main()
