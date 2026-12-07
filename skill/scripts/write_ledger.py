"""Validate syntheses and write their ledger rows (AT_TRANSCRIPT_EXTRACTION) in one session.

  python3 write_ledger.py -c <conn> syntheses.json --status extracted|applied [--dry-run]

syntheses.json = {"<any key>": <activation_transcript_v2 synthesis>, ...}. Emails (source.source_type='gong_email')
are validated with email_validation (require_applied=True when --status applied, so projection_review receipts are
required); calls with synthesis_validation. A grown-thread partial read (source.partial_read='new_messages') must
name a source.prior_fingerprint that is already applied for the same meeting_id; the script checks that first.
Rows are MERGEd on (tracker_owner, meeting_id, source_fingerprint, extraction_version), then read back.
"""
import argparse
import json
import sys

from at_common import T, q, read_json, run_sql
from email_validation import validate_email_synthesis
from synthesis_validation import EXTRACTION_VERSION, validate_synthesis

LEDGER = T + "AT_TRANSCRIPT_EXTRACTION"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("syntheses")
    ap.add_argument("--status", choices=["extracted", "applied"], required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    items = read_json(a.syntheses)
    if not items:
        sys.exit("no syntheses in " + a.syntheses)
    for key, p in items.items():
        if p.get("source", {}).get("source_type") == "gong_email":
            if a.status == "applied" and "projection_review" not in p["source"].get("email", {}):
                sys.exit(f"{key}: no source.email.projection_review. Run apply_projections.py with "
                         f"--syntheses {a.syntheses} first (it fills the receipts), then retry --status applied.")
            validate_email_synthesis(p, require_applied=(a.status == "applied"))
        else:
            validate_synthesis(p)
    grown = [p["source"] for p in items.values() if p["source"].get("partial_read") == "new_messages"]
    if grown and not a.dry_run:
        cond = " OR ".join(f"(meeting_id={q(s['meeting_id'])} AND source_fingerprint={q(s['prior_fingerprint'])})" for s in grown)
        found = run_sql(a.connection, [f"SELECT meeting_id, source_fingerprint FROM {LEDGER} WHERE tracker_owner=CURRENT_USER() "
                                       f"AND status='applied' AND ({cond})"])[0]
        have = {(r["MEETING_ID"], r["SOURCE_FINGERPRINT"]) for r in found}
        missing = [s["meeting_id"] for s in grown if (s["meeting_id"], s["prior_fingerprint"]) not in have]
        if missing:
            sys.exit(f"Grown-thread read needs an applied prior version; none for {missing}. Read the full body instead.")
    stmts = []
    for p in items.values():
        s = p["source"]
        payload = q(json.dumps(p, ensure_ascii=True).replace("&", "\\u0026"))  # JSON escape: keeps "Q&A" intact (q() rewrites a bare &)
        applied = "CURRENT_TIMESTAMP()" if a.status == "applied" else "NULL"
        stmts.append(f"""MERGE INTO {LEDGER} t USING (SELECT CURRENT_USER() o, {q(s['account_id'])} a, {q(s['meeting_id'])} m,
 {q(s['fingerprint'])} f, '{EXTRACTION_VERSION}' v) x
 ON t.tracker_owner=x.o AND t.meeting_id=x.m AND t.source_fingerprint=x.f AND t.extraction_version=x.v
 WHEN MATCHED THEN UPDATE SET status='{a.status}', synthesis=PARSE_JSON({payload}), applied_at={applied}, error=NULL,
   source_length={int(s['length'])}, chars_read={int(s['chars_read'])}
 WHEN NOT MATCHED THEN INSERT (tracker_owner,account_id,meeting_id,source_fingerprint,extraction_version,status,synthesis,source_length,chars_read,extracted_at,applied_at)
 VALUES (x.o,x.a,x.m,x.f,x.v,'{a.status}',PARSE_JSON({payload}),{int(s['length'])},{int(s['chars_read'])},CURRENT_TIMESTAMP(),{applied})""")
    if a.dry_run:
        print(";\n\n".join(stmts) + ";")
        return
    run_sql(a.connection, stmts)
    keys = " OR ".join(f"(meeting_id={q(p['source']['meeting_id'])} AND source_fingerprint={q(p['source']['fingerprint'])})"
                       for p in items.values())
    rows = run_sql(a.connection, [f"SELECT meeting_id, source_fingerprint, status, COUNT(*) n FROM {LEDGER} WHERE tracker_owner=CURRENT_USER() "
                                  f"AND extraction_version='{EXTRACTION_VERSION}' AND ({keys}) GROUP BY 1,2,3"])[0]
    # one row per (meeting_id, fingerprint): two versions of the same meeting in one batch are both valid
    ok = {(r["MEETING_ID"], r["SOURCE_FINGERPRINT"]) for r in rows if r["STATUS"] == a.status and int(r["N"]) == 1}
    bad = [p["source"]["meeting_id"] for p in items.values()
           if (p["source"]["meeting_id"], p["source"]["fingerprint"]) not in ok]
    print(json.dumps({"written": len(items), "status": a.status, "verified": len(ok), "not_verified": bad}, indent=1))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
