"""Build the team_daily_insights_v2 payload from insights_scan.py output plus live tracker state.

  python3 build_payload.py -c <conn> --scan scan.json [--overrides overrides.json] [--run-start ISO] -o payload.json

Deterministic (no judgement needed): the four metric cards, every health row (cells + contract `values` + a status
from the data-contracts.md heuristics), adoption rows (non-minor signals plus Cortex Code, top 5 per account, CoCo
attribution by verified email), engagement rows (last confirmed = latest meeting with an APPLIED transcript, 30-day
held count, email count, default status Active / Low touch), and the action lists read live from AT_NEXT_STEP
(send_notes, overdue, completed by email since --run-start, auto-discarded today). Then save with save_snapshot.py.

overrides.json carries ONLY the judgement fields (all optional):
  {"health_status": {"<acct>": "Paused"}, "warehouse": {"<acct>": "text"},
   "engagement": {"<acct>": {"status": "Handover", "recap": "one sentence", "changes": "what changed this run"}},
   "recommendations": [{"account_id", "id", "action_text", "why", "contact", "evidence_date", "related_action_ids": []}],
   "receipt": "markdown", "coverage": "extra coverage notes", "valid_until": "ISO with offset"}
Prints the payload summary plus the Needs-you-today triage inputs (consumption change, days left, last held).
"""
import argparse
import json
from datetime import date, datetime, time, timedelta

from at_common import T, q, read_json, run_sql

ENG_STATUS = ("Active", "Active / independent build", "Low touch", "Handover", "Blocked", "Pause requested",
              "Coverage unavailable")
SIGNAL = {"ESTABLISHED": "Established AI", "DECLINING (>25%)": "Declining", "MAJOR GROWTH (2x+)": "Growing",
          "GROWING (50%+)": "Growing", "NEW IN WINDOW": "New in window"}


def cell(text):
    """Table cells: escape literal pipes and keep them on one line."""
    return str(text).replace("|", "\\|").replace("\n", " ")


def money(v):
    if v is None:
        return "N/A"
    a = abs(v)
    s = f"${a:,.0f}" if a >= 100 else (f"${a:,.2f}" if a >= 0.01 else ("< $0.01" if a > 0 else "$0"))
    return ("-" if v < 0 else "") + s


def num(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def health_status(h, today):
    """data-contracts.md heuristics. Returns (status, reason)."""
    if h.get("COVERAGE") != "AVAILABLE":
        return "Unavailable", "no visible consumption summary"
    rv, pr = num(h.get("REVENUE_30D")) or 0, num(h.get("REVENUE_PRIOR_30D")) or 0
    acv = num(h.get("BASE_RENEWAL_ACV")) or 0
    fo, od, end = num(h.get("OVERAGE_UNDERAGE_PREDICTION")), h.get("OVERAGE_DATE"), h.get("CONTRACT_END_DATE")
    start = h.get("CONTRACT_START_DATE")
    drop = pr - rv
    if pr > 0 and drop / pr > 0.20 and drop >= 50:
        return "Attention", f"consumption down {drop / pr:,.0%} (${drop:,.0f})"
    if od and fo and fo > 0 and date.fromisoformat(od[:10]) <= today + timedelta(days=30):
        return "Attention", f"overage forecast from {od[:10]}"
    if rv < 50 or (start and date.fromisoformat(start[:10]) > today - timedelta(days=30)):
        return "New", "early consumption"
    if pr > 0 and drop / pr > 0.10:
        return "Watch", f"consumption down {drop / pr:,.0%}"
    if od and fo and fo > 0 and (not end or od[:10] <= end[:10]):
        return "Watch", f"overage before contract end ({od[:10]})"
    if fo is not None and fo < 0 and (abs(fo) > 100000 or (acv and abs(fo) > 0.25 * acv)):
        return "Watch", f"forecast underuse {money(abs(fo))}"
    return "Healthy", "no material risk"


def strongest_warehouse(signals):
    if not signals:
        return "No material signal"
    def mult(s):
        return num(s.get("MULTIPLIER")) or 0
    best = max(signals, key=lambda s: (s.get("STATUS") == "ACTIVE", abs(mult(s) - 1)))
    kind = "SPIKE" if mult(best) >= 1 else "DROP"
    more = f" (+{len(signals) - 1})" if len(signals) > 1 else ""
    return f"{kind} {best['WAREHOUSE_NAME']} {mult(best):.1f}x · {best['STATUS']}{more}"


def tracker_state(conn, run_start):
    a = "tracker_owner=CURRENT_USER()"
    return run_sql(conn, [
        f"SELECT CURRENT_USER() owner, display_name FROM {T}AT_TRACKER_USER WHERE {a}",
        f"""WITH k AS (SELECT a.account_id, COALESCE(a.kickoff_date, MIN(m.meeting_date)) AS k
    FROM {T}AT_ACCOUNT a LEFT JOIN {T}AT_MEETING m ON m.tracker_owner=a.tracker_owner AND m.account_id=a.account_id
      AND m.meeting_date <= CURRENT_DATE() AND m.meeting_id NOT LIKE 'email:%'
      AND (a.reset_date IS NULL OR m.meeting_date > a.reset_date)
    WHERE a.{a} GROUP BY a.account_id, a.kickoff_date)
  SELECT a.account_id, a.account_name, a.current_stage, a.kickoff_date::STRING kickoff_date,
  DATEDIFF('day', k.k, CURRENT_DATE()) - COALESCE(a.paused_days, 0)
    - IFF(a.paused_at IS NULL, 0, DATEDIFF('day', a.paused_at, CURRENT_DATE())) days_in, a.paused_at::STRING paused_at,
    a.handed_over_date::STRING handed_over_date
  FROM {T}AT_ACCOUNT a JOIN k ON k.account_id = a.account_id WHERE a.{a}""",
        f"""WITH x AS (SELECT DISTINCT account_id, meeting_id FROM {T}AT_TRANSCRIPT_EXTRACTION
   WHERE {a} AND status='applied' AND meeting_id NOT LIKE 'email:%')
 SELECT m.account_id, MAX(m.meeting_date)::STRING last_held,
   COUNT_IF(m.meeting_date >= DATEADD(day,-30,CURRENT_DATE())) held_30d,
   MAX_BY(LEFT(COALESCE(m.short_summary, m.title, ''), 400), m.meeting_date) recap
 FROM {T}AT_MEETING m JOIN x ON x.account_id=m.account_id AND x.meeting_id=m.meeting_id
 WHERE m.{a} AND m.meeting_date <= CURRENT_DATE() GROUP BY 1""",
        f"""SELECT step_id, account_id, status, owner_name, action_kind, due_date::STRING due_date, timing_text,
  LEFT(recommendation, 160) rec, source_signals:promises_content::BOOLEAN promises,
  source_signals:auto_discarded_on::STRING discarded_on, source_signals:completion_evidence ce,
  created_at::STRING created,
  {f"updated_at >= TO_TIMESTAMP_TZ({q(run_start)})" if run_start else 'FALSE'} this_run
  FROM {T}AT_NEXT_STEP WHERE {a}"""])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("--scan", required=True)
    ap.add_argument("--overrides")
    ap.add_argument("--run-start", help="ISO timestamp the refresh started (for 'completed by email this run')")
    ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    scan = read_json(a.scan)
    ov = read_json(a.overrides) if a.overrides else {}
    r = scan["results"]
    today = date.fromisoformat(scan["as_of_date"])
    users, accts, held, steps = tracker_state(a.connection, a.run_start)
    if not users:
        raise SystemExit("No AT_TRACKER_USER row for CURRENT_USER(); the owner must be added in the app first")
    owner_name = users[0]["DISPLAY_NAME"]
    name = {x["ACCOUNT_ID"]: x["ACCOUNT_NAME"] for x in scan["scope"]}
    scope = sorted(name)
    acc = {x["ACCOUNT_ID"]: x for x in accts}
    H = {h["ACCOUNT_ID"]: h for h in r["health"]}
    wh = {}
    for s in r.get("warehouse_signals", []):
        wh.setdefault(s.get("SALESFORCE_ACCOUNT_ID"), []).append(s)

    status, reason = {}, {}
    for aid in scope:
        status[aid], reason[aid] = health_status(H.get(aid, {}), today)
        if aid in ov.get("health_status", {}):
            status[aid], reason[aid] = ov["health_status"][aid], "override"
    order = sorted(scope, key=lambda x: (status[x] != "Attention", name[x].lower()))

    health = []
    for aid in order:
        h = H.get(aid, {})
        if h.get("COVERAGE") != "AVAILABLE":
            cells = [f"**{name[aid]}**", "N/A", "N/A", "N/A", "No visible consumption summary", "—"]
            vals = dict(revenue_30d=None, revenue_prior_30d=None, capacity_used_pct=None, contract_value=None,
                        contract_consumed=None, contract_end=None, forecast_overage=None, overage_date=None,
                        data_through=None, healthy_target=None, healthy_pct=None, contract_start=None,
                        source_period="No unique SDA_CONSUMPTION_SUMMARY_VIEW row")
        else:
            rv, pr = num(h["REVENUE_30D"]) or 0, num(h["REVENUE_PRIOR_30D"]) or 0
            cv = num(h.get("BASE_RENEWAL_ACV"))
            cv = cv if cv and cv > 0 else None
            cc, fo, od = num(h.get("CONTRACT_CONSUMED")), num(h.get("OVERAGE_UNDERAGE_PREDICTION")), h.get("OVERAGE_DATE")
            dl = rv - pr
            arrow = "↑" if dl > 0 else ("↓" if dl < 0 else "→")
            chg = f"{arrow} {money(abs(dl))}" + (f" / {dl / pr * 100:+,.1f}%" if pr >= 1 else "")
            used = 100 * cc / cv if cv and cc is not None else None
            risk = f"Ends {h['CONTRACT_END_DATE']} · " + (f"Overage {money(fo)} from {od}" if fo and fo > 0
                                                          else (f"Underuse {money(abs(fo))}" if fo is not None else "no forecast"))
            cells = [f"**{name[aid]}**", money(rv), chg, f"{used:,.1f}%" if used is not None else "N/A", risk,
                     ov.get("warehouse", {}).get(aid) or strongest_warehouse(wh.get(aid))]
            vals = dict(revenue_30d=round(rv, 2), revenue_prior_30d=round(pr, 2),
                        capacity_used_pct=round(used, 2) if used is not None else None, contract_value=cv,
                        contract_consumed=round(cc, 2) if cc is not None else None, contract_end=h.get("CONTRACT_END_DATE"),
                        forecast_overage=round(fo, 2) if fo is not None else None, overage_date=od,
                        data_through=h.get("DATE_OF_LAST_CONSUMPTION"),
                        healthy_target=round(num(h.get("HEALTHY_TARGET")), 2) if num(h.get("HEALTHY_TARGET")) else None,
                        healthy_pct=(round(100 * cc / num(h["HEALTHY_TARGET"]), 1)
                                     if cc is not None and (num(h.get("HEALTHY_TARGET")) or 0) > 0 else None),
                        contract_start=h.get("CONTRACT_START_DATE"),
                        source_period=f"Consumption summary snapshot (trailing 30d vs prior 30d), last consumption {h.get('DATE_OF_LAST_CONSUMPTION')}")
        health.append(dict(account_id=aid, cells=cells, status=status[aid], values=vals))

    cov = [H[x] for x in scope if H.get(x, {}).get("COVERAGE") == "AVAILABLE"]
    tot = sum(num(h["REVENUE_30D"]) or 0 for h in cov)
    prv = sum(num(h["REVENUE_PRIOR_30D"]) or 0 for h in cov)
    missing = [name[x] for x in scope if H.get(x, {}).get("COVERAGE") != "AVAILABLE"]
    attn = [name[x] for x in scope if status[x] == "Attention"]
    change = f"{'↑' if tot >= prv else '↓'} {abs(tot - prv) / prv * 100:,.1f}%" if prv else "N/A"
    metrics = [
        {"label": "Accounts covered", "value": f"{len(cov)}/{len(scope)}",
         "note": ("No visible consumption summary: " + ", ".join(missing)) if missing else "All accounts covered"},
        {"label": "30d consumption $", "value": money(tot), "note": f"Summary snapshot, {len(cov)} covered accounts"},
        {"label": "Portfolio change", "value": change, "note": f"{money(tot)} vs {money(prv)} prior 30d (sum of deltas / sum of prior)"},
        {"label": "Attention accounts", "value": str(len(attn)), "note": ", ".join(attn) or "None"}]

    coco = {}
    for u in r.get("coco_users", []):
        if u.get("EMAIL"):
            d = coco.setdefault(u["SALESFORCE_ACCOUNT_ID"], {})
            d[u["EMAIL"].lower()] = d.get(u["EMAIL"].lower(), 0) + (u.get("REQUESTS") or 0)
    period = f"14d to {scan['product_end']} (exclusive) vs prior 14d"
    adoption = []
    for aid in order:
        rows = [x for x in r.get("adoption", []) if x["SALESFORCE_ACCOUNT_ID"] == aid
                and (not x.get("MINOR_MOVEMENT") or x.get("FEATURE") == "Cortex Code")]
        rows = sorted(rows, key=lambda x: -(num(x["REVENUE_30D"]) or 0))[:5]
        if not rows:
            adoption.append(dict(account_id=aid, cells=[f"**{name[aid]}**", "No product rows", "N/A", "Unavailable", "—"],
                                 signal="Unavailable", usage_30d=None, baseline=None, current=None, unit="USD consumption",
                                 comparison_period=period))
            continue
        for x in rows:
            sg = SIGNAL.get(x["SIGNAL"], "No material change")
            if x.get("MINOR_MOVEMENT") and sg not in ("Established AI", "Declining"):
                sg = "Early exploration"
            label = x["SIGNAL"].split(" (")[0]
            base, cur = num(x["REVENUE_PRIOR_14D"]) or 0, num(x["REVENUE_14D"]) or 0
            ch = f"**{label}** {money(base)} → {money(cur)}" if base else f"**{label}** ↑ {money(cur)}"
            top = sorted(coco.get(aid, {}).items(), key=lambda t: -t[1])[:2]
            att = ", ".join(e for e, _ in top) if x["FEATURE"] == "Cortex Code" and top else "Attribution unavailable"
            adoption.append(dict(account_id=aid, cells=[f"**{name[aid]}**", x["FEATURE"], money(num(x["REVENUE_30D"])), ch, att],
                                 signal=sg, usage_30d=round(num(x["REVENUE_30D"]) or 0, 2), baseline=round(base, 2),
                                 current=round(cur, 2), unit="USD consumption", comparison_period=period))

    inv = {e["ACCOUNT_ID"]: e for e in r.get("engagement_inventory", [])}
    hd = {x["ACCOUNT_ID"]: x for x in held}
    eov = ov.get("engagement", {})
    engagement, triage = [], []
    for aid in order:
        x, e, o = hd.get(aid, {}), inv.get(aid, {}), eov.get(aid, {})
        n30 = int(x.get("HELD_30D") or 0)
        handed = acc.get(aid, {}).get("HANDED_OVER_DATE")
        paused = acc.get(aid, {}).get("PAUSED_AT")  # owner paused it in the app: quiet is expected, never Low touch
        st = o.get("status") or ("Handover" if handed else ("Pause requested" if paused else ("Active" if n30 else "Low touch")))
        if not any(st.startswith(s) for s in ENG_STATUS):
            raise SystemExit(f"engagement status for {name[aid]} must start with one of {ENG_STATUS}")
        recap = o.get("recap") or (f"Handed over {handed}; post activation, consumption and insights only." if handed else None) or (x.get("RECAP") or "No confirmed meeting with an applied transcript.").split(". ")[0][:200].rstrip(".") + "."
        engagement.append(dict(account_id=aid, cells=[f"**{name[aid]}**", x.get("LAST_HELD") or "None in tracker",
                                                      f"{n30} confirmed · {e.get('RECORDED_EMAIL_COUNT', 0)} emails",
                                                      recap, st, o.get("changes") or "No change"]))
        days_in = acc.get(aid, {}).get("DAYS_IN")
        triage.append(dict(account=name[aid], health=status[aid], reason=reason[aid], engagement=st,
                           days_left=None if handed else ((90 - int(days_in)) if days_in is not None else None),
                           last_held=x.get("LAST_HELD"), handed_over=handed,
                           paused=acc.get(aid, {}).get("PAUSED_AT")))

    mine = [s for s in steps if owner_name and s["OWNER_NAME"] == owner_name]
    def txt(s, label=""):
        when = f" · due {s['DUE_DATE']}" if s.get("DUE_DATE") else (f" · {s['TIMING_TEXT']}" if s.get("TIMING_TEXT") else "")
        return f"{label}**{name.get(s['ACCOUNT_ID'], s['ACCOUNT_ID'])}** — {s['REC']}{when}"
    open_mine = [s for s in mine if s["STATUS"] in ("open", "in_progress")]
    send = [s for s in open_mine if s["ACTION_KIND"] == "send_information" or str(s.get("PROMISES")).lower() == "true"]
    overdue = [s for s in open_mine if s not in send and s.get("DUE_DATE") and s["DUE_DATE"] < today.isoformat()]
    completed = []
    if a.run_start:
        datetime.fromisoformat(a.run_start)  # must be ISO with offset
        for s in mine:
            ce = json.loads(s["CE"]) if isinstance(s.get("CE"), str) else (s.get("CE") or [])
            # closed during THIS run (updated since run start) with email completion evidence
            if (s["STATUS"] == "done" and str(s.get("THIS_RUN")).lower() == "true"
                    and any(str(c.get("meeting_id", "")).startswith("email:") for c in ce)):
                completed.append(s)
    discarded = [s for s in steps if s.get("DISCARDED_ON") == today.isoformat()]
    recs = []
    for rec in ov.get("recommendations", [])[:5]:
        recs.append(dict(account_id=rec["account_id"], id=rec["id"],
                         text=f"**{name[rec['account_id']]}** — {rec['action_text']}. Why now: {rec['why']} Contact: {rec['contact']}",
                         action_text=rec["action_text"], evidence_date=rec["evidence_date"],
                         related_action_ids=rec.get("related_action_ids", [])))
    actions = dict(send_notes=[dict(account_id=s["ACCOUNT_ID"], id=s["STEP_ID"], text=txt(s, "**SEND NOTES** ")) for s in send],
                   overdue=[dict(account_id=s["ACCOUNT_ID"], id=s["STEP_ID"], text=txt(s)) for s in overdue],
                   recommendations=recs,
                   completed=[dict(account_id=s["ACCOUNT_ID"], id=s["STEP_ID"], text=txt(s)) for s in completed],
                   discarded=[dict(account_id=s["ACCOUNT_ID"], id=s["STEP_ID"], text=txt(s) + f" (auto-discarded {today})")
                              for s in discarded])

    now = datetime.fromisoformat(scan["as_of_ts"])
    valid = ov.get("valid_until") or datetime.combine(now.date() + timedelta(days=1), time(12, 0), now.tzinfo).isoformat()
    coverage = (f"{', '.join(missing) or 'No accounts'} without a visible consumption summary; product revenue observed "
                f"through {scan['product_end']} exclusive ({scan.get('product_end_basis', 'provisional')}); Gong transcripts lag "
                f"~2 weeks so held counts are verified minimums; valid_until assumes the next daily refresh plus 3h.")
    if ov.get("coverage"):
        coverage += " " + ov["coverage"]
    payload = dict(schema="team_daily_insights_v2", owner=users[0]["OWNER"],
                   generated_at=now.isoformat(), valid_until=valid, scope=scope,
                   receipt=ov.get("receipt") or f"**Refresh {today:%d %b %Y}** — insights ready.",
                   metrics=metrics, health=health, adoption=adoption, engagement=engagement, exceptions=[],
                   actions=actions, coverage=coverage,
                   source_note=("SALES.RAVEN.SDA_CONSUMPTION_SUMMARY_VIEW, USE_CASE_EXPLORER_ACCOUNT (base renewal ACV), "
                                "A360_DAILY_ACCOUNT_PRODUCT_CATEGORY_REVENUE, A360_WAREHOUSE_ANOMALY_WINDOWS_VIEW, "
                                "A360_JOB_CREDITS_USER_VIEW, A360_COCO_USAGE_USER_DAILY_VIEW, A360_CORTEX_AGENTS_USER_DAY_FACT_VIEW, "
                                "A360_SI_USER_DAY_FACT_VIEW, ALL_ENGAGEMENTS_PREPED_VIEW; tracker TEMP.CSHEATS_SALES_MONITORING.AT_*. "
                                f"Cutoffs: products {scan['product_end']} (exclusive), engagement {scan['as_of_ts']}. "
                                "All money USD. SALES.RAVEN row-access policies apply."))
    for key in ("health", "adoption", "engagement"):
        for row in payload[key]:
            row["cells"] = [cell(c) for c in row["cells"]]
    json.dump(payload, open(a.out, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"wrote": a.out, "health": len(health), "adoption": len(adoption), "engagement": len(engagement),
                      "metrics": [m["value"] for m in metrics],
                      "actions": {k: len(v) for k, v in actions.items()}}, ensure_ascii=False))
    print("triage:")
    for t in triage:
        print("  " + json.dumps(t, ensure_ascii=False))


if __name__ == "__main__":
    main()
