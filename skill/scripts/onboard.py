"""New-account onboarding helpers (accounts the owner added in the app that the skill has not loaded yet).

  python3 onboard.py -c <conn> identity             # make sure Gong can find the owner (name AND email forms)
  python3 onboard.py -c <conn> detect               # list the owner's accounts that still need onboarding
  python3 onboard.py -c <conn> prepare              # kickoff_date (from Gong, only if empty), edition, journey seed, 'pending' marker
  python3 onboard.py -c <conn> finish [--accounts id,id]   # mark onboarded once every source is applied

An account needs onboarding when it has no AT_CUSTOMER_JOURNEY_STEP rows (the app inserts only AT_ACCOUNT) or its
AT_ACCOUNT.NOTES carries the marker `Onboarding: pending`. `prepare` seeds the 24 journey steps and writes the marker, so a
run that stops half way is picked up again next time (the ledger fingerprints stop anything being reread). `finish`
replaces the marker with `Onboarded: <date>`. Everything is owner-scoped with CURRENT_USER(); no owner argument exists.
"""
import argparse
import json
import re
from datetime import date

from at_common import T, q, run_sql

PENDING = "Onboarding: pending"
NEW_IDS = f"""SELECT a.account_id FROM {T}AT_ACCOUNT a
  LEFT JOIN (SELECT account_id, COUNT(*) n FROM {T}AT_CUSTOMER_JOURNEY_STEP WHERE tracker_owner=CURRENT_USER() GROUP BY 1) j
    ON j.account_id=a.account_id
  WHERE a.tracker_owner=CURRENT_USER() AND (COALESCE(j.n,0)=0 OR COALESCE(a.notes,'') LIKE '%{PENDING}%')"""


def identity(conn):
    """The app stores only the typed name as GONG_MATCH_TERMS; Gong attendee lists also use the email form
    (jane.smith). Add both (lower case), keep anything the owner typed. Own row only; idempotent."""
    upd = f"""MERGE INTO {T}AT_TRACKER_USER t USING (
  SELECT u.tracker_owner, ARRAY_DISTINCT(ARRAY_CAT(COALESCE(ARRAY_AGG(LOWER(TRIM(x.value::STRING))), ARRAY_CONSTRUCT()),
    ARRAY_CONSTRUCT_COMPACT(NULLIF(LOWER(TRIM(ANY_VALUE(u.display_name))),''), NULLIF(LOWER(SPLIT_PART(ANY_VALUE(u.email),'@',1)),'')))) terms
  FROM {T}AT_TRACKER_USER u, LATERAL FLATTEN(input=>COALESCE(u.gong_match_terms, ARRAY_CONSTRUCT()), outer=>TRUE) x
  WHERE u.tracker_owner=CURRENT_USER() AND (x.value IS NULL OR TRIM(x.value::STRING)<>'') GROUP BY 1) s
 ON t.tracker_owner=s.tracker_owner WHEN MATCHED THEN UPDATE SET gong_match_terms=s.terms"""
    rows = run_sql(conn, [upd, f"""SELECT display_name, email, gong_match_terms::STRING terms, active
  FROM {T}AT_TRACKER_USER WHERE tracker_owner=CURRENT_USER()"""])[1]
    print(json.dumps(rows[0] if rows else {"registered": False}, default=str))


def detect(conn):
    rows = run_sql(conn, [f"""SELECT a.account_id, a.account_name, a.kickoff_date::STRING kickoff_date,
  a.handed_over_date IS NOT NULL handed_over FROM {T}AT_ACCOUNT a WHERE a.tracker_owner=CURRENT_USER()
  AND a.account_id IN ({NEW_IDS}) ORDER BY a.account_name"""])[0]
    print(json.dumps({"new_accounts": len(rows)}))
    for r in rows:
        print(f"  {r['ACCOUNT_ID']}  {r['ACCOUNT_NAME']}  kickoff={r['KICKOFF_DATE']}")
    return rows


def prepare(conn):
    rows = detect(conn)
    if not rows:
        return
    kickoff = f"""MERGE INTO {T}AT_ACCOUNT t USING (
  SELECT v.SALESFORCE_ACCOUNT_ID id, MIN(v.ACTIVITY_DATE::DATE) d
  FROM SALES.RAVEN.ALL_ENGAGEMENTS_PREPED_VIEW v
  LEFT JOIN {T}AT_ACCOUNT rs ON rs.tracker_owner=CURRENT_USER() AND rs.account_id=v.SALESFORCE_ACCOUNT_ID
  WHERE v.TYPE='MEETING' AND v.ACTIVITY_DATE<=CURRENT_DATE() AND v.SALESFORCE_ACCOUNT_ID IN ({NEW_IDS})
    AND v.ACTIVITY_DATE::DATE > COALESCE(rs.reset_date, '1900-01-01'::DATE)
    AND v.ACTIVITY_ID IN (SELECT v2.ACTIVITY_ID FROM SALES.RAVEN.ALL_ENGAGEMENTS_PREPED_VIEW v2
      JOIN (SELECT LOWER(TRIM(x.value::STRING)) term FROM {T}AT_TRACKER_USER u, LATERAL FLATTEN(input=>u.gong_match_terms) x
            WHERE u.tracker_owner=CURRENT_USER() AND TRIM(x.value::STRING)<>'') terms
        ON CONTAINS(LOWER(v2.PARTICIPANT_NAMES), terms.term) WHERE v2.TYPE='MEETING')
  GROUP BY 1) s ON t.tracker_owner=CURRENT_USER() AND t.account_id=s.id AND t.kickoff_date IS NULL
WHEN MATCHED THEN UPDATE SET kickoff_date=s.d,
  notes=TRIM(COALESCE(t.notes,'') || ' Kickoff source: Gong'), last_updated_by='refresh', last_updated_at=CURRENT_TIMESTAMP()"""
    edition = f"""MERGE INTO {T}AT_ACCOUNT t USING (
  SELECT SALESFORCE_ACCOUNT_ID id, MAX_BY(SERVICE_LEVEL, DECODE(SERVICE_LEVEL,'Virtual Private Snowflake',4,
    'Business Critical',3,'Enterprise',2,'Standard',1,0)) ed
  FROM SNOW_CERTIFIED.SNOWFLAKE_ACCOUNT_DEPLOYMENT.FCT_DAILY_SNOWFLAKE_ACCOUNT_DEPLOYMENT_REVENUE
  WHERE SALESFORCE_ACCOUNT_ID IN ({NEW_IDS}) AND DATE_AT BETWEEN DATEADD(day,-30,CURRENT_DATE()) AND CURRENT_DATE()
  GROUP BY 1) s ON t.tracker_owner=CURRENT_USER() AND t.account_id=s.id AND t.snowflake_edition IS NULL
WHEN MATCHED THEN UPDATE SET snowflake_edition=s.ed, last_updated_at=CURRENT_TIMESTAMP()"""
    seed = f"""INSERT INTO {T}AT_CUSTOMER_JOURNEY_STEP (tracker_owner, account_id, phase, phase_order, step, step_order,
    description, status, update_source, updated_at)
  SELECT CURRENT_USER(), n.account_id, tp.phase, tp.phase_order, tp.step, tp.step_order, tp.description, 'Not Started',
    'derived', CURRENT_TIMESTAMP()
  FROM ({NEW_IDS}) n CROSS JOIN (SELECT phase, phase_order, step, step_order, description
    FROM {T}AT_CUSTOMER_JOURNEY_STEP QUALIFY ROW_NUMBER() OVER (PARTITION BY step_order ORDER BY updated_at DESC NULLS LAST)=1) tp
  WHERE NOT EXISTS (SELECT 1 FROM {T}AT_CUSTOMER_JOURNEY_STEP e WHERE e.tracker_owner=CURRENT_USER()
    AND e.account_id=n.account_id AND e.step_order=tp.step_order)"""
    mark = f"""UPDATE {T}AT_ACCOUNT SET notes=TRIM(COALESCE(notes,'') || ' {PENDING}'), last_updated_at=CURRENT_TIMESTAMP()
  WHERE tracker_owner=CURRENT_USER() AND account_id IN ({NEW_IDS}) AND COALESCE(notes,'') NOT LIKE '%{PENDING}%'"""
    # check the template BEFORE writing anything, so a short template never seeds partial journeys
    tpl = run_sql(conn, [f"SELECT COUNT(DISTINCT step_order) n FROM {T}AT_CUSTOMER_JOURNEY_STEP"])[0][0]
    if int(tpl["N"]) < 24:
        raise SystemExit("journey template has fewer than 24 steps in AT_CUSTOMER_JOURNEY_STEP; ask the app maintainer")
    # mark BEFORE seeding: NEW_IDS keys off "no journey rows", so the marker keeps the accounts selected after the seed
    res = run_sql(conn, [kickoff, edition, mark, seed])
    print(json.dumps({"kickoff_filled": res[0][0], "edition_filled": res[1][0], "marked_pending": res[2][0],
                      "journey_rows_seeded": res[3][0]}))
    after = run_sql(conn, [f"""SELECT account_id, account_name, kickoff_date::STRING kickoff_date,
  IFF(COALESCE(kickoff_date, reset_date) IS NOT NULL AND DATEDIFF('day', COALESCE(kickoff_date, reset_date), CURRENT_DATE()) < 365,TRUE,FALSE) in_window
  FROM {T}AT_ACCOUNT WHERE tracker_owner=CURRENT_USER() AND COALESCE(notes,'') LIKE '%{PENDING}%' ORDER BY account_name"""])[0]
    for r in after:
        print(f"  {r['ACCOUNT_NAME']}: kickoff={r['KICKOFF_DATE'] or 'UNKNOWN (no Gong meeting; owner can set it in the app)'} "
              f"in_window={r['IN_WINDOW']}")


def finish(conn, accounts):
    clause = ""
    if accounts:
        ids = [a.strip() for a in accounts.split(",") if a.strip()]
        if not all(re.fullmatch(r"[A-Za-z0-9]{15,18}", i) for i in ids):
            raise SystemExit("--accounts must be Salesforce account ids")
        clause = " AND account_id IN (" + ",".join(q(i) for i in ids) + ")"
    stamp = f"Onboarded: {date.today().isoformat()}"
    upd = f"""UPDATE {T}AT_ACCOUNT SET notes=REPLACE(notes, '{PENDING}', {q(stamp)}), last_updated_at=CURRENT_TIMESTAMP()
  WHERE tracker_owner=CURRENT_USER() AND COALESCE(notes,'') LIKE '%{PENDING}%'{clause}"""
    print(json.dumps({"finished": run_sql(conn, [upd])[0][0]}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("action", choices=["identity", "detect", "prepare", "finish"])
    ap.add_argument("--accounts", help="finish only: comma-separated SFDC ids (default: every pending account)")
    a = ap.parse_args()
    if a.action == "identity":
        identity(a.connection)
    elif a.action == "detect":
        detect(a.connection)
    elif a.action == "prepare":
        prepare(a.connection)
    else:
        finish(a.connection, a.accounts)


if __name__ == "__main__":
    main()
