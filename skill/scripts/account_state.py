"""Dump everything a transcript/email reader needs for ONE owner account in one read-only session.

  python3 account_state.py -c <conn> --account <SFDC id> [-o state.json]

Returns JSON: account (stage, kickoff, in_window, last_activity), use_cases (ids, states, short descriptions,
handover section sizes), next_steps (open/in_progress plus anything touched in the last 30 days), journey (24 steps:
status + decision), data_sources, pipeline_layers, contacts, meetings (last 90 days, ids/dates/titles),
architecture (summary + whether a diagram exists), and fact_ids: the stable fact ids already used per synthesis
category in this account's applied ledger entries (reuse them when the same fact repeats). Never returns
RAW_CONTENT or full syntheses. The owner is always CURRENT_USER().
"""
import argparse
import json
import re

from at_common import T, q, run_sql

CATEGORIES = ("opportunities", "timelines", "commitments", "journey_updates", "data_sources",
              "architecture_changes", "risks", "open_questions", "stakeholders", "account_updates")


def queries(acct):
    a = q(acct)
    w = f"tracker_owner=CURRENT_USER() AND account_id={a}"
    return [
        f"""SELECT account_id, account_name, current_stage, stage_status, stage_entered_date::STRING stage_entered_date,
  kickoff_date::STRING kickoff_date, target_go_live_date::STRING target_go_live_date, last_activity_date::STRING last_activity_date,
  IFF(COALESCE(kickoff_date, reset_date) IS NOT NULL AND DATEDIFF('day', COALESCE(kickoff_date, reset_date), CURRENT_DATE()) < 365, TRUE, FALSE) in_window,
  LEFT(use_case_summary, 600) use_case_summary FROM {T}AT_ACCOUNT WHERE {w}""",
        f"""SELECT use_case_id, use_case_name, delivery_state, discovery_origin, validation_state, short_description,
  go_live_date::STRING go_live_date, first_identified_on::STRING first_identified_on, last_evidence_on::STRING last_evidence_on,
  OBJECT_KEYS(handover) handover_sections FROM {T}AT_USE_CASE WHERE {w} ORDER BY use_case_name""",
        f"""SELECT step_id, status, owner_name, owner_party, action_kind, due_date::STRING due_date, timing_text,
  LEFT(recommendation, 200) recommendation, source_meeting_id, source_signals:promises_content::BOOLEAN promises_content,
  updated_at::DATE::STRING updated FROM {T}AT_NEXT_STEP
  WHERE {w} AND (status IN ('open','in_progress') OR updated_at >= DATEADD(day,-30,CURRENT_TIMESTAMP())) ORDER BY status, due_date""",
        f"""SELECT step_order, step, status, LEFT(decision, 300) decision FROM {T}AT_CUSTOMER_JOURNEY_STEP WHERE {w} ORDER BY step_order""",
        f"""SELECT source_name, direction, status, ingestion_pattern, data_type FROM {T}AT_DATA_SOURCE WHERE {w} ORDER BY source_name""",
        f"""SELECT layer, layer_order, LEFT(purpose, 200) purpose, tooling FROM {T}AT_PIPELINE_LAYER WHERE {w} ORDER BY layer_order""",
        f"""SELECT name, role, is_primary FROM {T}AT_CONTACT WHERE {w} ORDER BY is_primary DESC, name""",
        f"""SELECT meeting_id, meeting_date::STRING meeting_date, title FROM {T}AT_MEETING
  WHERE {w} AND meeting_date >= DATEADD(day,-90,CURRENT_DATE()) ORDER BY meeting_date DESC""",
        f"""SELECT LEFT(summary, 600) summary, diagram_dot IS NOT NULL has_diagram, diagram_dot_prev IS NOT NULL has_backup
  FROM {T}AT_ARCHITECTURE WHERE {w}""",
        f"""SELECT c.key category, LISTAGG(DISTINCT f.value:id::STRING, ',') ids
  FROM {T}AT_TRANSCRIPT_EXTRACTION x, LATERAL FLATTEN(input=>x.synthesis) c, LATERAL FLATTEN(input=>c.value) f
  WHERE x.tracker_owner=CURRENT_USER() AND x.account_id={a} AND x.status='applied'
    AND c.key IN ({','.join(q(k) for k in CATEGORIES)}) AND IS_ARRAY(c.value) AND f.value:id IS NOT NULL
  GROUP BY 1""",
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("--account", required=True)
    ap.add_argument("-o", "--out")
    a = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9]{15,18}", a.account):
        raise SystemExit("--account must be a Salesforce account id")
    names = ["account", "use_cases", "next_steps", "journey", "data_sources", "pipeline_layers", "contacts",
             "meetings", "architecture", "fact_ids"]
    res = dict(zip(names, run_sql(a.connection, queries(a.account))))
    if not res["account"]:
        raise SystemExit(f"{a.account} is not one of your tracker accounts")
    res["account"] = res["account"][0]
    res["architecture"] = res["architecture"][0] if res["architecture"] else None
    res["fact_ids"] = {r["CATEGORY"]: sorted(r["IDS"].split(",")) for r in res["fact_ids"]}
    for uc in res["use_cases"]:
        if isinstance(uc.get("HANDOVER_SECTIONS"), str):
            uc["HANDOVER_SECTIONS"] = json.loads(uc["HANDOVER_SECTIONS"])
    text = json.dumps(res, indent=1, default=str)
    if a.out:
        open(a.out, "w").write(text)
        print(f"wrote {a.out}: " + ", ".join(f"{k}={len(v) if isinstance(v, (list, dict)) else 1}" for k, v in res.items()))
    else:
        print(text)


if __name__ == "__main__":
    main()
