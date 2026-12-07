"""Build the refresh work list in ONE read-only session: which Gong calls and emails need reading.

  python3 diff_sources.py -c <conn> [--days 30] [--email-days N] [-o worklist.json]
  (defaults 30/30; accounts still being onboarded always get a full 365 days of calls AND emails)

Calls (TYPE='MEETING', owner matched on AT_TRACKER_USER.GONG_MATCH_TERMS, owner accounts only):
  applied   the source fingerprint is already applied in AT_TRANSCRIPT_EXTRACTION under ANY meeting_id or account
            (tracker meetings are often keyed by calendar ids; merged duplicate SFDC ids carry copies)
  CHANGED   the ACTIVITY_ID (or the tracker meeting it maps to) has an applied entry with another fingerprint
  RETRY     a ledger row exists for this fingerprint but is 'extracted'/'failed' (reuse SYNTHESIS if extracted)
  NEW       no ledger entry at all; `tracker_meeting_id` names an existing same-day AT_MEETING row to reuse
  scheduled no transcript body yet (future invite or lagging transcript); `in_tracker` says if AT_MEETING has it
Emails (TYPE='EMAIL', owner accounts only, NO participant filter; one copy per ACTIVITY_ID + account):
  applied / RETRY / NEW as above, keyed by ledger meeting_id 'email:<ACTIVITY_ID>'; ANY logged copy of the email
            (e.g. under a merged duplicate SFDC id) whose fingerprint is applied counts as applied
  GROWN     the email id is applied under an older fingerprint: read only new messages; `prior_fingerprint` given
Each item carries `in_window` (COALESCE(kickoff_date, reset_date) set and < 365 days ago) and `handed_over` (owner ticked "Handed over" in
the app, AT_ACCOUNT.HANDED_OVER_DATE set). Unread items on handed-over accounts get state HANDED_OVER (original state in
`unread_state`): they are counted and reported, never read, and excluded from to_read. Read-only. Prints a compact summary and,
with -o, writes the full JSON work list ({"calls": [...], "emails": [...], "counts": {...}}).
"""
import argparse
import json
from collections import Counter

from at_common import T, run_sql

READ_STATES = ("NEW", "CHANGED", "RETRY", "GROWN")

ONBOARD_DAYS = 365
ACC = f"""SELECT a.account_id, a.account_name, a.kickoff_date, a.handed_over_date IS NOT NULL handed_over,
  IFF(COALESCE(a.kickoff_date, a.reset_date) IS NOT NULL AND DATEDIFF('day', COALESCE(a.kickoff_date, a.reset_date), CURRENT_DATE()) < 365, TRUE, FALSE) in_window,
  (COALESCE(j.n,0)=0 OR COALESCE(a.notes,'') LIKE '%Onboarding: pending%') is_new
  FROM {T}AT_ACCOUNT a LEFT JOIN (SELECT account_id, COUNT(*) n FROM {T}AT_CUSTOMER_JOURNEY_STEP
    WHERE tracker_owner=CURRENT_USER() GROUP BY 1) j ON j.account_id=a.account_id
  WHERE a.tracker_owner=CURRENT_USER()"""
LEDGER = f"""SELECT account_id, meeting_id, source_fingerprint fp, status
  FROM {T}AT_TRANSCRIPT_EXTRACTION WHERE tracker_owner=CURRENT_USER()"""


def calls_sql(days, inner):
    return f"""WITH acc AS ({ACC}),
terms AS (SELECT LOWER(TRIM(t.value::STRING)) term FROM {T}AT_TRACKER_USER u,
  LATERAL FLATTEN(input=>u.gong_match_terms) t WHERE u.tracker_owner=CURRENT_USER() AND TRIM(t.value::STRING)<>''),
g AS (SELECT v.ACTIVITY_ID::STRING activity_id, v.ACTIVITY_DATE::DATE d, v.SALESFORCE_ACCOUNT_ID account_id,
  v.SUBJECT subject, v.SCHEDULED_DURATION_MINUTES dur, LENGTH(v.RAW_CONTENT) len, SHA2(v.RAW_CONTENT,256) fp
  FROM SALES.RAVEN.ALL_ENGAGEMENTS_PREPED_VIEW v JOIN acc ON acc.account_id=v.SALESFORCE_ACCOUNT_ID
  WHERE v.TYPE='MEETING' AND v.ACTIVITY_DATE >= DATEADD(day,-IFF(acc.is_new,{ONBOARD_DAYS},{days}),CURRENT_DATE())
    AND v.ACTIVITY_ID IN (SELECT v2.ACTIVITY_ID FROM SALES.RAVEN.ALL_ENGAGEMENTS_PREPED_VIEW v2 JOIN terms
      ON CONTAINS(LOWER(v2.PARTICIPANT_NAMES), terms.term) WHERE v2.TYPE='MEETING'
      AND v2.ACTIVITY_DATE >= DATEADD(day,-{inner},CURRENT_DATE()))
  QUALIFY ROW_NUMBER() OVER (PARTITION BY v.SALESFORCE_ACCOUNT_ID, v.ACTIVITY_ID ORDER BY LENGTH(v.RAW_CONTENT) DESC NULLS LAST)=1),
l AS ({LEDGER}),
fp_hit AS (SELECT fp, MAX(IFF(status='applied',1,0)) applied, MAX_BY(meeting_id, IFF(status='applied',1,0)) ledger_meeting_id
  FROM l GROUP BY 1),
mt AS (SELECT account_id, meeting_id, meeting_date FROM {T}AT_MEETING WHERE tracker_owner=CURRENT_USER()
  AND meeting_id NOT LIKE 'manual:%'),  -- meetings people add in the app are theirs: never reused or overwritten
same_day AS (SELECT g.activity_id, g.account_id, MIN(mt.meeting_id) tracker_meeting_id
  FROM g JOIN mt ON mt.account_id=g.account_id AND mt.meeting_date=g.d GROUP BY 1,2),
id_applied AS (SELECT account_id, meeting_id, MAX(fp) prior_fp FROM l WHERE status='applied' GROUP BY 1,2)
SELECT g.activity_id, g.d::STRING meeting_date, g.account_id, acc.account_name, acc.in_window, acc.handed_over, acc.is_new, g.subject, g.dur, g.len, g.fp,
  COALESCE(ex.meeting_id, sd.tracker_meeting_id) tracker_meeting_id,
  (ex.meeting_id IS NOT NULL OR sd.tracker_meeting_id IS NOT NULL) in_tracker,
  f.applied, f.ledger_meeting_id, ia.prior_fp,
  CASE WHEN g.fp IS NULL THEN 'scheduled'
       WHEN f.applied=1 THEN 'applied'
       WHEN f.fp IS NOT NULL THEN 'RETRY'
       WHEN ia.prior_fp IS NOT NULL THEN 'CHANGED'
       ELSE 'NEW' END state
FROM g JOIN acc ON acc.account_id=g.account_id
LEFT JOIN fp_hit f ON f.fp=g.fp
LEFT JOIN mt ex ON ex.account_id=g.account_id AND ex.meeting_id=g.activity_id
LEFT JOIN same_day sd ON sd.activity_id=g.activity_id AND sd.account_id=g.account_id
LEFT JOIN id_applied ia ON ia.account_id=g.account_id AND ia.meeting_id IN (g.activity_id, sd.tracker_meeting_id)
ORDER BY state, g.d DESC"""


def emails_sql(days):
    return f"""WITH acc AS ({ACC}),
g AS (SELECT v.ACTIVITY_ID::STRING activity_id, v.ACTIVITY_DATE::DATE d, v.ACTIVITY_TIMESTAMP::STRING ts,
  v.SALESFORCE_ACCOUNT_ID account_id, v.SUBJECT subject, LENGTH(v.RAW_CONTENT) len, SHA2(v.RAW_CONTENT,256) fp
  FROM SALES.RAVEN.ALL_ENGAGEMENTS_PREPED_VIEW v JOIN acc ON acc.account_id=v.SALESFORCE_ACCOUNT_ID
  WHERE v.TYPE='EMAIL' AND v.RAW_CONTENT IS NOT NULL
    AND v.ACTIVITY_DATE >= DATEADD(day,-IFF(acc.is_new,{ONBOARD_DAYS},{days}),CURRENT_DATE()) AND v.ACTIVITY_DATE <= CURRENT_DATE()
  QUALIFY ROW_NUMBER() OVER (PARTITION BY v.ACTIVITY_ID, v.SALESFORCE_ACCOUNT_ID ORDER BY LENGTH(v.RAW_CONTENT) DESC)=1),
l AS ({LEDGER}),
copies AS (SELECT DISTINCT v.ACTIVITY_ID::STRING activity_id, SHA2(v.RAW_CONTENT,256) fp
  FROM SALES.RAVEN.ALL_ENGAGEMENTS_PREPED_VIEW v JOIN g ON g.activity_id=v.ACTIVITY_ID::STRING
  WHERE v.TYPE='EMAIL' AND v.RAW_CONTENT IS NOT NULL),
same AS (SELECT c.activity_id, MAX(IFF(l.status='applied',1,0)) applied
  FROM copies c JOIN g ON g.activity_id=c.activity_id
  JOIN l ON l.meeting_id='email:'||c.activity_id AND l.fp=c.fp GROUP BY 1),
prior AS (SELECT meeting_id, MAX(fp) prior_fp FROM l WHERE status='applied' GROUP BY 1)
SELECT g.activity_id, 'email:'||g.activity_id ledger_meeting_id, g.d::STRING email_date, g.ts, g.account_id, acc.account_name,
  acc.in_window, acc.handed_over, acc.is_new, g.subject, g.len, g.fp, IFF(g.len > 200000, TRUE, FALSE) oversize,
  CASE WHEN s.applied=1 THEN 'applied'
       WHEN s.activity_id IS NOT NULL THEN 'RETRY'
       WHEN p.prior_fp IS NOT NULL THEN 'GROWN'
       ELSE 'NEW' END state,
  IFF(s.activity_id IS NULL AND p.prior_fp IS NOT NULL, p.prior_fp, NULL) prior_fingerprint
FROM g JOIN acc ON acc.account_id=g.account_id
LEFT JOIN same s ON s.activity_id=g.activity_id
LEFT JOIN prior p ON p.meeting_id='email:'||g.activity_id
ORDER BY state, acc.account_name, g.d"""


def lower_keys(rows):
    return [{k.lower(): v for k, v in r.items()} for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("--days", type=int, default=30, help="call lookback")
    ap.add_argument("--email-days", type=int, help="email lookback (default = --days)")
    ap.add_argument("-o", "--out")
    a = ap.parse_args()
    a.email_days = a.email_days or a.days
    if not (1 <= a.days <= 365 and 1 <= a.email_days <= 365):
        raise SystemExit("--days/--email-days must be 1..365")
    n_new = int(run_sql(a.connection, [f"SELECT COUNT(*) n FROM ({ACC}) WHERE is_new"])[0][0]["N"])
    inner = max(a.days, ONBOARD_DAYS) if n_new else a.days
    calls, emails = (lower_keys(r) for r in run_sql(a.connection, [calls_sql(a.days, inner), emails_sql(a.email_days)]))
    for x in calls + emails:
        x["is_new"] = str(x.get("is_new")).lower() == "true"
    for c in calls:
        c["in_window"] = str(c["in_window"]).lower() == "true"
        c["in_tracker"] = str(c["in_tracker"]).lower() == "true"
        # reuse the existing tracker meeting row when the Gong call maps to one; otherwise key by ACTIVITY_ID
        c["meeting_id"] = c.get("ledger_meeting_id") if c["state"] == "RETRY" else (c.get("tracker_meeting_id") or c["activity_id"])
        if c["state"] == "CHANGED":
            c["prior_fingerprint"] = c.pop("prior_fp")
        else:
            c.pop("prior_fp", None)
    for e in emails:
        e["in_window"] = str(e["in_window"]).lower() == "true"
        e["oversize"] = str(e["oversize"]).lower() == "true"
    for x in calls + emails:
        # owner ticked "handed over" in the app: count new evidence, never read it (consumption + insights only)
        x["handed_over"] = str(x.get("handed_over")).lower() == "true"
        if x["handed_over"] and x["state"] in READ_STATES:
            x["unread_state"], x["state"] = x["state"], "HANDED_OVER"
    counts = {"calls": dict(Counter(c["state"] for c in calls)), "emails": dict(Counter(e["state"] for e in emails))}
    work = {"days": a.days, "email_days": a.email_days, "calls": calls, "emails": emails, "counts": counts,
            "to_read": sum(1 for x in calls + emails if x["state"] in READ_STATES),
            "handed_over_unread": sum(1 for x in calls + emails if x["state"] == "HANDED_OVER")}
    if a.out:
        json.dump(work, open(a.out, "w"), indent=1)
    print(json.dumps(counts))
    for kind, rows, date_key in (("CALL", calls, "meeting_date"), ("EMAIL", emails, "email_date")):
        for r in rows:
            if r["state"] in READ_STATES:
                extra = f" prior={r['prior_fingerprint'][:10]}" if r.get("prior_fingerprint") else ""
                extra += f" meeting_id={r['meeting_id']}" if kind == "CALL" else ""
                extra += " OVERSIZE" if r.get("oversize") else ""
                print(f"{r['state']:8} {kind:5} {r[date_key]} {r['account_name'][:24]:24} window={'Y' if r['in_window'] else 'N'} "
                      f"len={r['len']} {r['activity_id'][:40]}{extra} | {str(r['subject'])[:60]}")
    sched = [c for c in calls if c["state"] == "scheduled" and not c["in_tracker"]]
    if sched:
        print(f"scheduled, not in AT_MEETING: {len(sched)} (" +
              ", ".join(f"{c['account_name'][:14]} {c['meeting_date']}" for c in sched[:8]) + ")")
    held = [x for x in calls + emails if x["state"] == "HANDED_OVER"]
    if held:
        per = Counter(x["account_name"] for x in held)
        print("handed over, not read: " + ", ".join(f"{k} {v}" for k, v in per.items()))
    new_names = sorted({x["account_name"] for x in calls + emails if x.get("is_new")})
    if new_names:
        print("onboarding (full 365-day history): " + ", ".join(new_names))
    print(f"to_read={work['to_read']}")


if __name__ == "__main__":
    main()
