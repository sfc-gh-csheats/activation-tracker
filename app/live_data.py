"""Live reads from the upstream Snowflake tables for fields the skill used to copy into AT_* tables.

Every function returns data in the same shape the stored copy had, and returns the stored value unchanged when the
live query fails or has no row, so the app never gets worse than the stored copy. `q` is the app's cached query helper.
"""
from datetime import date, datetime, timedelta, timezone

import pandas as pd

SDA = "SALES.RAVEN.SDA_CONSUMPTION_SUMMARY_VIEW"
# Set by the app to the AT_INSIGHT_SNAPSHOT table. SALES.RAVEN row-access policies hide some owners' accounts from the
# app's role, so their own last saved snapshot (written under their role by the refresh) is the fallback.
SNAPSHOT_TABLE = None
SAVED_HEALTHY_TABLE = None  # AT_HEALTHY_CONSUMPTION, written by each owner's refresh (the deployed app can't see SDA rows)
ACV = "SALES.RAVEN.USE_CASE_EXPLORER_ACCOUNT"
SF_ACCOUNT = "SALES.RAVEN.D_SALESFORCE_ACCOUNT_CUSTOMERS"
TRAILING = "SNOW_CERTIFIED.SNOWFLAKE_ACCOUNT_DEPLOYMENT.AGG_SNOWFLAKE_ACCOUNT_CREDIT_USAGE_TRAILING"
EDITION = "SALES.RAVEN.DD_SUBSCRIPTION_A360"
PRODUCT = "SALES.RAVEN.A360_DAILY_ACCOUNT_PRODUCT_CATEGORY_REVENUE"
COCO = "SALES.RAVEN.A360_COCO_USAGE_USER_DAILY_VIEW"
WAREHOUSE = "SALES.RAVEN.A360_WAREHOUSE_ANOMALY_WINDOWS_VIEW"

SIGNAL = {"ESTABLISHED": "Established AI", "DECLINING (>25%)": "Declining", "MAJOR GROWTH (2x+)": "Growing",
          "GROWING (50%+)": "Growing", "NEW IN WINDOW": "New in window"}


def _ids(ids):
    ids = [str(i) for i in ids if i]
    return ids, ",".join(["?"] * len(ids))


def _num(v):
    try:
        out = float(v) if v is not None else None
    except (TypeError, ValueError):
        return None
    return None if out is not None and out != out else out


def _money(v):
    if v is None:
        return "N/A"
    a = abs(v)
    s = f"${a:,.0f}" if a >= 100 else (f"${a:,.2f}" if a >= 0.01 else ("< $0.01" if a > 0 else "$0"))
    return ("-" if v < 0 else "") + s


def _cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


PROTECTED_READ = None  # set by the app: runs SALES.RAVEN / SNOW_CERTIFIED reads as the signed-in viewer


def _query(q, sql, params):
    if PROTECTED_READ is not None and ("SALES.RAVEN." in sql or "SNOW_CERTIFIED." in sql):
        q = PROTECTED_READ
    try:
        df = q(sql, params=params)
    except Exception:
        return pd.DataFrame()
    return df if df is not None else pd.DataFrame()


# --------------------------------------------------------------------------------- healthy consumption
GREEN, AMBER, RED = "#2e9e5b", "#e39b21", "#d64545"


def healthy_pct(actual, target):
    """Actual consumption as a % of the healthy (linear-pace) target; None when there is no target yet."""
    a, t = _num(actual), _num(target)
    return 100 * a / t if a is not None and t and t > 0 else None


def healthy_band(pct):
    """green at or above target, amber 75-99%, red below 75%."""
    if pct is None:
        return None
    return "green" if pct >= 100 else "amber" if pct >= 75 else "red"


def band_colour(pct):
    return {"green": GREEN, "amber": AMBER, "red": RED}.get(healthy_band(pct), "#5b6b82")


def months_in(start):
    try:
        return max((date.today() - date.fromisoformat(str(start)[:10])).days, 0) / 30.44
    except (TypeError, ValueError):
        return None


def months_category(start):
    m = months_in(start)
    if m is None:
        return None
    return "0-3 Months In" if m < 3 else "3-6 Months In" if m < 6 else "6-9 Months In" if m < 9 else (
        "9-12 Months In" if m < 12 else "12+ Months In")


def _stored_healthy(q, ids):
    """Healthy figures from each owner's latest saved snapshot, for accounts the live read cannot see."""
    ids, ph = _ids(ids)
    if not ids or not SNAPSHOT_TABLE:
        return pd.DataFrame()
    return _query(q, f"""WITH s AS (SELECT payload, started_at FROM {SNAPSHOT_TABLE} WHERE status IN ('ready', 'partial')
          QUALIFY ROW_NUMBER() OVER (PARTITION BY tracker_owner ORDER BY started_at DESC) = 1)
        SELECT h.value:account_id::string AS ACCOUNT_ID, h.value:values:contract_consumed::float AS ACTUAL_CONSUMPTION,
          h.value:values:healthy_target::float AS HEALTHY_TARGET, h.value:values:contract_start::string AS CONTRACT_START_TXT
        FROM s, LATERAL FLATTEN(INPUT => s.payload:health) h
        WHERE h.value:account_id::string IN ({ph}) AND h.value:values:healthy_target IS NOT NULL
        QUALIFY ROW_NUMBER() OVER (PARTITION BY h.value:account_id::string ORDER BY s.started_at DESC) = 1""", ids)


def _saved_healthy(q, ids):
    """Healthy figures each owner's refresh saved; used when the live view returns nothing (e.g. in the deployed app)."""
    ids, ph = _ids(ids)
    if not ids or not SAVED_HEALTHY_TABLE:
        return pd.DataFrame()
    return _query(q, f"""SELECT account_id AS ACCOUNT_ID, actual_consumption AS ACTUAL_CONSUMPTION, healthy_target AS HEALTHY_TARGET,
          TO_VARCHAR(contract_start, 'YYYY-MM-DD') AS CONTRACT_START_TXT FROM {SAVED_HEALTHY_TABLE}
        WHERE account_id IN ({ph}) AND healthy_target IS NOT NULL
        QUALIFY ROW_NUMBER() OVER (PARTITION BY account_id ORDER BY as_of DESC) = 1""", ids)


def healthy(q, ids):
    """Per account: ACTUAL_CONSUMPTION, HEALTHY_TARGET, HEALTHY_PCT, MONTHS_IN_CATEGORY, MONTHS_IN.
    Live (unique summary rows only); falls back to the owner's saved snapshot for accounts the app's role cannot see."""
    ids, ph = _ids(ids)
    if not ids:
        return pd.DataFrame()
    live = _query(q, f"""WITH s AS (SELECT c.*, COUNT(*) OVER (PARTITION BY SALESFORCE_ACCOUNT_ID) AS n
        FROM {SDA} c WHERE SALESFORCE_ACCOUNT_ID IN ({ph}))
        SELECT SALESFORCE_ACCOUNT_ID AS ACCOUNT_ID, CAPACITY_AVAILABLE - CAPACITY_USAGE_REMAINING AS ACTUAL_CONSUMPTION,
          CONTRACT_PREDICTION_VALUE_RUNNING_TARGET AS HEALTHY_TARGET,
          TO_VARCHAR(CONTRACT_START_DATE, 'YYYY-MM-DD') AS CONTRACT_START_TXT FROM s WHERE n = 1""", ids)
    seen = set(live["ACCOUNT_ID"]) if not live.empty else set()
    missing = [i for i in ids if i not in seen]
    saved = _saved_healthy(q, missing) if missing else pd.DataFrame()
    seen |= set(saved["ACCOUNT_ID"]) if not saved.empty else set()
    missing = [i for i in ids if i not in seen]
    stored = _stored_healthy(q, missing) if missing else pd.DataFrame()
    parts = [d for d in (live, saved, stored) if not d.empty]
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    if df.empty:
        return df
    df["ACTUAL_CONSUMPTION"] = pd.to_numeric(df["ACTUAL_CONSUMPTION"], errors="coerce")
    df["HEALTHY_TARGET"] = pd.to_numeric(df["HEALTHY_TARGET"], errors="coerce")
    df["HEALTHY_PCT"] = [healthy_pct(a, t) for a, t in zip(df["ACTUAL_CONSUMPTION"], df["HEALTHY_TARGET"])]
    df["MONTHS_IN_CATEGORY"] = df["CONTRACT_START_TXT"].map(months_category)
    df["MONTHS_IN"] = df["CONTRACT_START_TXT"].map(months_in)
    return df.drop(columns=["CONTRACT_START_TXT"]).drop_duplicates("ACCOUNT_ID")


# ----------------------------------------------------------------------------------------- account attributes
def account_attrs(q, ids):
    """Live AE, SE, region, country and industry from Salesforce (one row per account)."""
    ids, ph = _ids(ids)
    if not ids:
        return pd.DataFrame()
    return _query(q, f"""SELECT salesforce_account_id AS ACCOUNT_ID, salesforce_owner_name AS OWNER_AE,
        lead_sales_engineer_name AS SE, geo AS REGION, country AS COUNTRY, industry AS INDUSTRY
        FROM {SF_ACCOUNT} WHERE salesforce_account_id IN ({ph})
        QUALIFY ROW_NUMBER() OVER (PARTITION BY salesforce_account_id ORDER BY salesforce_owner_name NULLS LAST) = 1""", ids)


def editions(q, ids):
    """Highest Snowflake edition on the account's subscriptions (small dimension table; the daily revenue fact is too slow)."""
    ids, ph = _ids(ids)
    if not ids:
        return pd.DataFrame()
    return _query(q, f"""SELECT SALESFORCE_ACCOUNT_ID AS ACCOUNT_ID,
        MAX_BY(SERVICE_LEVEL, DECODE(SERVICE_LEVEL, 'Virtual Private Snowflake', 4, 'Business Critical', 3,
                                     'Enterprise', 2, 'Standard', 1, 0)) AS SNOWFLAKE_EDITION
        FROM {EDITION} WHERE SALESFORCE_ACCOUNT_ID IN ({ph}) GROUP BY 1""", ids)


def contracts(q, ids):
    """Current capacity ACV (A360) and current contract start (unique SDA summary row)."""
    ids, ph = _ids(ids)
    if not ids:
        return pd.DataFrame()
    return _query(q, f"""WITH acv AS (SELECT salesforce_account_id AS ACCOUNT_ID, MAX(capacity_purchased) AS CAP1_CONTRACT_ACV
          FROM SALES.RAVEN.DD_SALESFORCE_ACCOUNT_A360 WHERE salesforce_account_id IN ({ph}) GROUP BY 1),
        sda AS (SELECT SALESFORCE_ACCOUNT_ID AS ACCOUNT_ID, MAX(CONTRACT_START_DATE) AS CONTRACT_START
          FROM {SDA} WHERE SALESFORCE_ACCOUNT_ID IN ({ph}) GROUP BY 1 HAVING COUNT(*) = 1)
        SELECT COALESCE(acv.ACCOUNT_ID, sda.ACCOUNT_ID) AS ACCOUNT_ID, NULLIF(acv.CAP1_CONTRACT_ACV, 0) AS CAP1_CONTRACT_ACV,
          sda.CONTRACT_START FROM acv FULL JOIN sda ON sda.ACCOUNT_ID = acv.ACCOUNT_ID""", ids + ids)


def overlay_accounts(q, accounts):
    """Replace the stored copies of the Salesforce fields with live values; keep the stored value when there is none."""
    if accounts is None or accounts.empty or "ACCOUNT_ID" not in accounts.columns:
        return accounts
    ids = accounts["ACCOUNT_ID"].dropna().unique().tolist()
    out = accounts.copy()
    for live, key in ((account_attrs(q, ids), ["OWNER_AE", "SE", "REGION", "COUNTRY", "INDUSTRY"]),
                      (editions(q, ids), ["SNOWFLAKE_EDITION"]),
                      (contracts(q, ids), ["CAP1_CONTRACT_ACV", "CONTRACT_START"])):
        if live.empty:
            continue
        live = live.drop_duplicates("ACCOUNT_ID").set_index("ACCOUNT_ID")
        for col in key:
            if col not in live.columns:
                continue
            fresh = out["ACCOUNT_ID"].map(live[col])
            fresh = fresh.where(fresh.astype(str).str.strip().ne("") & fresh.notna())
            out[col] = fresh.where(fresh.notna(), out[col] if col in out.columns else None)
    hl = healthy(q, ids)
    if not hl.empty:
        hl = hl.drop_duplicates("ACCOUNT_ID").set_index("ACCOUNT_ID")
        for col in ("ACTUAL_CONSUMPTION", "HEALTHY_TARGET", "HEALTHY_PCT", "MONTHS_IN_CATEGORY", "MONTHS_IN"):
            out[col] = out["ACCOUNT_ID"].map(hl[col])
    else:
        for col in ("ACTUAL_CONSUMPTION", "HEALTHY_TARGET", "HEALTHY_PCT", "MONTHS_IN_CATEGORY", "MONTHS_IN"):
            out[col] = None
    return out


# ----------------------------------------------------------------------------------------------- consumption
def credits(q, ids):
    """Current trailing-window warehouse credits per account: LAST30, DAYS31_60, DAYS61_90 (same maths as the snapshot)."""
    ids, ph = _ids(ids)
    if not ids:
        return pd.DataFrame()
    df = _query(q, f"""SELECT SALESFORCE_ACCOUNT_ID AS ACCOUNT_ID,
        SUM(CREDITS_COMPUTE_WAREHOUSE_TRAILING_30_DAY) AS C30, SUM(CREDITS_COMPUTE_WAREHOUSE_TRAILING_30_DAY_PRIOR) AS C30P,
        SUM(CREDITS_COMPUTE_WAREHOUSE_TRAILING_90_DAY) AS C90
        FROM {TRAILING} WHERE SALESFORCE_ACCOUNT_ID IN ({ph}) GROUP BY 1""", ids)
    if df.empty:
        return df
    for col in ("C30", "C30P", "C90"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["LAST30"] = df["C30"].round(1)
    df["DAYS31_60"] = df["C30P"].round(1)
    df["DAYS61_90"] = (df["C90"] - df["C30"] - df["C30P"]).round(1)
    return df[["ACCOUNT_ID", "LAST30", "DAYS31_60", "DAYS61_90"]]


def with_today(history, live_row):
    """Append today's live point to the stored daily history (the stored rows are still the only past)."""
    if not live_row:
        return history
    today = pd.Timestamp.today().normalize()
    row = {"AS_OF_DATE": today, "LAST30": live_row["LAST30"], "DAYS31_60": live_row["DAYS31_60"],
           "DAYS61_90": live_row["DAYS61_90"]}
    if history is None or history.empty:
        return pd.DataFrame([row])
    prior = history.assign(AS_OF_DATE=pd.to_datetime(history["AS_OF_DATE"], errors="coerce"))
    prior = prior[prior["AS_OF_DATE"].dt.normalize() != today]
    out = pd.concat([prior, pd.DataFrame([row])], ignore_index=True)
    return out[list(dict.fromkeys(list(history.columns) + list(row)))]


# ------------------------------------------------------------------------------------------------ health rows
def _health_status(h, today):
    if h.get("COVERAGE") != "AVAILABLE":
        return "Unavailable", "no visible consumption summary"
    rv, pr = _num(h.get("REVENUE_30D")) or 0, _num(h.get("REVENUE_PRIOR_30D")) or 0
    acv = _num(h.get("BASE_RENEWAL_ACV")) or 0
    fo, od, end = _num(h.get("OVERAGE_UNDERAGE_PREDICTION")), h.get("OVERAGE_DATE"), h.get("CONTRACT_END_DATE")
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
        return "Watch", f"forecast underuse {_money(abs(fo))}"
    return "Healthy", "no material risk"


def _strongest_warehouse(signals):
    if not signals:
        return "No material signal"
    mult = lambda s: _num(s.get("MULTIPLIER")) or 0
    best = max(signals, key=lambda s: (s.get("STATUS") == "ACTIVE", abs(mult(s) - 1)))
    kind = "SPIKE" if mult(best) >= 1 else "DROP"
    more = f" (+{len(signals) - 1})" if len(signals) > 1 else ""
    return f"{kind} {best['WAREHOUSE_NAME']} {mult(best):.1f}x · {best['STATUS']}{more}"


def run_parallel(jobs):
    """Run independent reads concurrently, keeping the Streamlit script context so st.cache_data and connections work."""
    from concurrent.futures import ThreadPoolExecutor
    try:
        from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
        ctx = get_script_run_ctx()
    except Exception:
        ctx = None

    def run(item):
        if ctx is not None:
            add_script_run_ctx(ctx=ctx)
        return item[0], item[1]()

    with ThreadPoolExecutor(max_workers=max(len(jobs), 1)) as pool:
        return dict(pool.map(run, jobs.items()))


def _health_source(q, ids):
    ids, ph = _ids(ids)
    sql_summary = (f"""WITH s AS (SELECT c.*, COUNT(*) OVER (PARTITION BY SALESFORCE_ACCOUNT_ID) AS source_rows
        FROM {SDA} c WHERE SALESFORCE_ACCOUNT_ID IN ({ph}))
        SELECT SALESFORCE_ACCOUNT_ID AS ACCOUNT_ID, source_rows AS SOURCE_ROWS,
          REVENUE_TRAILING_30D AS REVENUE_30D, REVENUE_TRAILING_30_60D AS REVENUE_PRIOR_30D,
          CAPACITY_AVAILABLE - CAPACITY_USAGE_REMAINING AS CONTRACT_CONSUMED,
          TO_VARCHAR(CONTRACT_START_DATE, 'YYYY-MM-DD') AS CONTRACT_START_DATE,
          TO_VARCHAR(CONTRACT_END_DATE, 'YYYY-MM-DD') AS CONTRACT_END_DATE,
          TO_VARCHAR(OVERAGE_DATE, 'YYYY-MM-DD') AS OVERAGE_DATE, OVERAGE_UNDERAGE_PREDICTION,
          TO_VARCHAR(DATE_OF_LAST_CONSUMPTION, 'YYYY-MM-DD') AS DATE_OF_LAST_CONSUMPTION,
          CONTRACT_PREDICTION_VALUE_RUNNING_TARGET AS HEALTHY_TARGET
        FROM s""")
    sql_acv = (f"SELECT ID AS ACCOUNT_ID, MAX(ACCOUNT_BASE_RENEWAL_ACV_C) AS BASE_RENEWAL_ACV FROM {ACV} "
                    f"WHERE ID IN ({ph}) GROUP BY 1")
    sql_wh = (f"""WITH c AS (SELECT a.*, UPPER(a.CATEGORY) AS kind,
          CASE
            WHEN UPPER(a.CATEGORY)='SPIKE' AND a.MULTIPLIER>=1.5 AND a.MATERIALITY_PCT>=14
              AND (a.PEAK_Z>=4 OR (a.PEAK_Z>=3 AND a.PEAK_WOW_PCT>100)) THEN 'CRITICAL'
            WHEN UPPER(a.CATEGORY)='DROP' AND a.MATERIALITY_PCT>=14 AND a.MULTIPLIER<1
              AND ((a.PEAK_Z>=4 AND a.MULTIPLIER<=0.5) OR (a.PEAK_Z>=3 AND a.PEAK_WOW_PCT>60)) THEN 'CRITICAL'
            WHEN UPPER(a.CATEGORY)='NEW_WAREHOUSE' AND a.MATERIALITY_PCT>=5 THEN 'HIGH'
            WHEN UPPER(a.CATEGORY)='SPIKE' AND a.MULTIPLIER>1
              AND ((a.PEAK_Z>=4 AND a.MATERIALITY_PCT>=1) OR (a.PEAK_Z>=3 AND a.MATERIALITY_PCT>=5)) THEN 'HIGH'
          END AS severity
          FROM {WAREHOUSE} a
          WHERE a.SALESFORCE_ACCOUNT_ID IN ({ph}) AND a.WINDOW_START < CURRENT_DATE()
            AND COALESCE(a.WINDOW_END, a.WINDOW_START) >= DATEADD(day, -14, CURRENT_DATE()) AND a.MATERIALITY_PCT >= 1)
        SELECT SALESFORCE_ACCOUNT_ID, WAREHOUSE_NAME, STATUS, MULTIPLIER FROM c WHERE severity IS NOT NULL
        QUALIFY ROW_NUMBER() OVER (PARTITION BY SALESFORCE_ACCOUNT_ID ORDER BY IFF(UPPER(STATUS)='ACTIVE',0,1),
          IFF(severity='CRITICAL',0,1), ABS(WINDOW_AVG-BASELINE_AVG) DESC NULLS LAST, WINDOW_START DESC) <= 3""")
    r = run_parallel({k: (lambda sql=sql: _query(q, sql, ids)) for k, sql in
                      (("summary", sql_summary), ("acv", sql_acv), ("wh", sql_wh))})
    return r["summary"], r["acv"], r["wh"]


def health_rows(q, ids, names, stored=None):
    """Same rows build_payload.py wrote: cells, status and contract values per account, computed live."""
    summary, acv, warehouse = _health_source(q, ids)
    today = date.today()
    h_by = {}
    for r in summary.to_dict("records"):
        h_by[r["ACCOUNT_ID"]] = r
    acv_by = {r["ACCOUNT_ID"]: r["BASE_RENEWAL_ACV"] for r in acv.to_dict("records")}
    wh = {}
    for s in warehouse.to_dict("records"):
        wh.setdefault(s["SALESFORCE_ACCOUNT_ID"], []).append(s)
    kept = {r["account_id"]: r for r in (stored or [])}
    rows, status_of = [], {}
    for aid in ids:
        raw = h_by.get(aid)
        h = dict(raw) if raw else {}
        h["COVERAGE"] = "AVAILABLE" if raw and int(raw.get("SOURCE_ROWS") or 0) == 1 else (
            "AMBIGUOUS_SUMMARY_GRAIN" if raw else "NO_VISIBLE_SUMMARY")
        h["BASE_RENEWAL_ACV"] = acv_by.get(aid)
        old_row = kept.get(aid) or {}
        if h["COVERAGE"] != "AVAILABLE" and (old_row.get("values") or {}).get("revenue_30d") is not None:
            row = dict(old_row, values=dict(old_row["values"]))
            v = row["values"]
            if v.get("healthy_target") is not None and v.get("healthy_pct") is None:
                v["healthy_pct"] = healthy_pct(v.get("contract_consumed"), v.get("healthy_target"))
            rows.append(row)
            status_of[aid] = row.get("status")
            continue
        status, _ = _health_status(h, today)
        old = kept.get(aid, {}).get("status")
        if old == "Paused":
            status = old
        status_of[aid] = status
        name = names.get(aid, aid)
        if h["COVERAGE"] != "AVAILABLE":
            cells = [f"**{name}**", "N/A", "N/A", "N/A", "No visible consumption summary", "—"]
            vals = dict(revenue_30d=None, revenue_prior_30d=None, capacity_used_pct=None, contract_value=None,
                        contract_consumed=None, contract_end=None, forecast_overage=None, overage_date=None,
                        data_through=None, healthy_target=None, healthy_pct=None, months_in_category=None,
                        source_period="No unique SDA_CONSUMPTION_SUMMARY_VIEW row")
        else:
            rv, pr = _num(h["REVENUE_30D"]) or 0, _num(h["REVENUE_PRIOR_30D"]) or 0
            cv = _num(h.get("BASE_RENEWAL_ACV"))
            cv = cv if cv and cv > 0 else None
            cc, fo, od = _num(h.get("CONTRACT_CONSUMED")), _num(h.get("OVERAGE_UNDERAGE_PREDICTION")), h.get("OVERAGE_DATE")
            dl = rv - pr
            arrow = "↑" if dl > 0 else ("↓" if dl < 0 else "→")
            chg = f"{arrow} {_money(abs(dl))}" + (f" / {dl / pr * 100:+,.1f}%" if pr >= 1 else "")
            used = 100 * cc / cv if cv and cc is not None else None
            risk = (f"Ends {h['CONTRACT_END_DATE']} · " if h.get("CONTRACT_END_DATE") else "") + (f"Overage {_money(fo)} from {od}" if fo and fo > 0 else (
                f"Underuse {_money(abs(fo))}" if fo is not None else "no forecast"))
            cells = [f"**{name}**", _money(rv), chg, f"{used:,.1f}%" if used is not None else "N/A", risk,
                     _strongest_warehouse(wh.get(aid))]
            vals = dict(revenue_30d=round(rv, 2), revenue_prior_30d=round(pr, 2),
                        capacity_used_pct=round(used, 2) if used is not None else None, contract_value=cv,
                        contract_consumed=round(cc, 2) if cc is not None else None,
                        contract_end=h.get("CONTRACT_END_DATE"),
                        forecast_overage=round(fo, 2) if fo is not None else None, overage_date=od,
                        data_through=h.get("DATE_OF_LAST_CONSUMPTION"),
                        healthy_target=_num(h.get("HEALTHY_TARGET")),
                        healthy_pct=healthy_pct(cc, h.get("HEALTHY_TARGET")),
                        months_in_category=months_category(h.get("CONTRACT_START_DATE")),
                        source_period=f"Consumption summary (trailing 30d vs prior 30d), live, last consumption "
                                      f"{h.get('DATE_OF_LAST_CONSUMPTION')}")
        rows.append(dict(account_id=aid, cells=[_cell(c) for c in cells], status=status, values=vals))
    rows.sort(key=lambda r: (r["status"] != "Attention", names.get(r["account_id"], "").lower()))
    return rows


def metrics(health, names):
    cov = [r for r in health if r["status"] != "Unavailable" and r["values"].get("revenue_30d") is not None]
    tot = sum(r["values"]["revenue_30d"] or 0 for r in cov)
    prv = sum(r["values"]["revenue_prior_30d"] or 0 for r in cov)
    missing = [names.get(r["account_id"], r["account_id"]) for r in health if r not in cov]
    attn = [names.get(r["account_id"], r["account_id"]) for r in health if r["status"] == "Attention"]
    change = f"{'↑' if tot >= prv else '↓'} {abs(tot - prv) / prv * 100:,.1f}%" if prv else "N/A"
    return [
        {"label": "Accounts covered", "value": f"{len(cov)}/{len(health)}",
         "note": ("No visible consumption summary: " + ", ".join(missing)) if missing else "All accounts covered"},
        {"label": "30d consumption $", "value": _money(tot), "note": f"Live, {len(cov)} covered accounts"},
        {"label": "Portfolio change", "value": change,
         "note": f"{_money(tot)} vs {_money(prv)} prior 30d (sum of deltas / sum of prior)"},
        {"label": "Attention accounts", "value": str(len(attn)), "note": ", ".join(attn) or "None"}]


# ---------------------------------------------------------------------------------------------- adoption rows
def adoption_rows(q, ids, names, order):
    """Same rows build_payload.py wrote: top five product/feature signals per account, 14d vs prior 14d."""
    id_list, ph = _ids(ids)
    if not id_list:
        return [], None
    latest = _query(q, f"SELECT MAX(GENERAL_DATE)::VARCHAR AS D FROM {PRODUCT} WHERE SALESFORCE_ACCOUNT_ID IN ({ph}) "
                       f"AND GENERAL_DATE <= CURRENT_DATE()", id_list)
    d = None if latest.empty else latest.iloc[0]["D"]
    if d is None or (isinstance(d, float) and pd.isna(d)) or not str(d).strip():
        return [], None
    product_end = min(date.fromisoformat(str(latest.iloc[0]["D"])[:10]) + timedelta(days=1), date.today())
    pe = product_end.isoformat()
    feats = _query(q, f"""WITH f AS (SELECT SALESFORCE_ACCOUNT_ID, PRODUCT_CATEGORY, FEATURE,
          SUM(REVENUE) AS revenue_30d,
          SUM(IFF(GENERAL_DATE >= DATEADD(day,-14,'{pe}'::DATE), REVENUE, 0)) AS revenue_14d,
          SUM(IFF(GENERAL_DATE >= DATEADD(day,-28,'{pe}'::DATE) AND GENERAL_DATE < DATEADD(day,-14,'{pe}'::DATE), REVENUE, 0)) AS revenue_prior_14d,
          COUNT_IF(REVENUE IS NULL) AS null_metric_rows
        FROM {PRODUCT} WHERE SALESFORCE_ACCOUNT_ID IN ({ph})
          AND GENERAL_DATE >= DATEADD(day,-30,'{pe}'::DATE) AND GENERAL_DATE < '{pe}'::DATE GROUP BY 1,2,3),
        sg AS (SELECT *, CASE WHEN null_metric_rows>0 THEN 'INCOMPLETE_METRIC'
          WHEN revenue_prior_14d<0 OR revenue_14d<0 THEN 'ADJUSTMENT / VALIDATE'
          WHEN revenue_prior_14d=0 AND revenue_14d>0 THEN 'NEW IN WINDOW'
          WHEN revenue_prior_14d>0 AND revenue_14d>=2*revenue_prior_14d THEN 'MAJOR GROWTH (2x+)'
          WHEN revenue_prior_14d>0 AND revenue_14d>1.5*revenue_prior_14d THEN 'GROWING (50%+)'
          WHEN revenue_prior_14d>0 AND revenue_14d<0.75*revenue_prior_14d THEN 'DECLINING (>25%)'
          ELSE 'ESTABLISHED' END AS signal FROM f)
        SELECT SALESFORCE_ACCOUNT_ID, PRODUCT_CATEGORY, FEATURE, revenue_30d AS REVENUE_30D, revenue_14d AS REVENUE_14D,
          revenue_prior_14d AS REVENUE_PRIOR_14D, signal AS SIGNAL, ABS(revenue_14d - revenue_prior_14d) < 5 AS MINOR_MOVEMENT
        FROM sg WHERE (PRODUCT_CATEGORY = 'AI/ML' AND (revenue_30d<>0 OR revenue_14d<>0 OR revenue_prior_14d<>0))
          OR signal <> 'ESTABLISHED'""", id_list)
    users = _query(q, f"""SELECT SALESFORCE_ACCOUNT_ID, LOWER(EMAIL) AS EMAIL, SUM(REQUEST_COUNT) AS REQUESTS
        FROM {COCO} WHERE SALESFORCE_ACCOUNT_ID IN ({ph}) AND NULLIF(EMAIL, '') IS NOT NULL
          AND DATE_AT >= DATEADD(day,-14,'{pe}'::DATE) AND DATE_AT < '{pe}'::DATE GROUP BY 1, 2""", id_list)
    coco = {}
    for u in users.to_dict("records"):
        coco.setdefault(u["SALESFORCE_ACCOUNT_ID"], {})[u["EMAIL"]] = _num(u["REQUESTS"]) or 0
    period = f"14d to {pe} (exclusive) vs prior 14d"
    rows = []
    for aid in order:
        name = names.get(aid, aid)
        mine = [x for x in feats.to_dict("records") if x["SALESFORCE_ACCOUNT_ID"] == aid
                and (not x.get("MINOR_MOVEMENT") or x.get("FEATURE") == "Cortex Code")]
        mine = sorted(mine, key=lambda x: -(_num(x["REVENUE_30D"]) or 0))[:5]
        if not mine:
            rows.append(dict(account_id=aid, cells=[f"**{name}**", "No product rows", "N/A", "Unavailable", "—"],
                             signal="Unavailable", usage_30d=None, baseline=None, current=None, unit="USD consumption",
                             comparison_period=period))
            continue
        for x in mine:
            sg = SIGNAL.get(x["SIGNAL"], "No material change")
            if x.get("MINOR_MOVEMENT") and sg not in ("Established AI", "Declining"):
                sg = "Early exploration"
            label = x["SIGNAL"].split(" (")[0]
            base, cur = _num(x["REVENUE_PRIOR_14D"]) or 0, _num(x["REVENUE_14D"]) or 0
            change = f"**{label}** {_money(base)} → {_money(cur)}" if base else f"**{label}** ↑ {_money(cur)}"
            top = sorted(coco.get(aid, {}).items(), key=lambda t: -t[1])[:2]
            who = ", ".join(e for e, _ in top) if x["FEATURE"] == "Cortex Code" and top else "Attribution unavailable"
            rows.append(dict(account_id=aid, cells=[_cell(c) for c in (f"**{name}**", x["FEATURE"],
                                                                         _money(_num(x["REVENUE_30D"])), change, who)],
                             signal=sg, usage_30d=round(_num(x["REVENUE_30D"]) or 0, 2), baseline=round(base, 2),
                             current=round(cur, 2), unit="USD consumption", comparison_period=period))
    return rows, pe


# ------------------------------------------------------------------------------------------------- overlay
def overlay_payload(q, payload, accounts, owner):
    """Swap the stored copies of health, adoption and the four metric cards for live ones. Engagement, actions and
    recommendations (judgement and tracker state) stay from the stored snapshot. Falls back to the stored payload."""
    try:
        ids = [i for i in accounts["ACCOUNT_ID"].dropna().tolist()]
        names = dict(zip(accounts["ACCOUNT_ID"], accounts["ACCOUNT_NAME"]))
        if not ids:
            return payload
        r = run_parallel({"health": lambda: health_rows(q, ids, names, (payload or {}).get("health")),
                          "adoption": lambda: adoption_rows(q, ids, names, ids)})
        health = r["health"]
        if all(x["status"] == "Unavailable" for x in health):
            return payload
        rank = {x["account_id"]: i for i, x in enumerate(health)}  # adoption follows the health order
        adoption, product_end = r["adoption"]
        adoption = sorted(adoption or [], key=lambda x: rank.get(x.get("account_id"), len(rank)))
        now = datetime.now(timezone.utc)
        out = dict(payload) if payload else dict(
            schema="team_daily_insights_v2", owner=owner, receipt="", engagement=[], exceptions=[], coverage="",
            actions=dict(send_notes=[], overdue=[], recommendations=[], completed=[], discarded=[]))
        out.update(
            generated_at=now.isoformat(), valid_until=(now + timedelta(days=1)).isoformat(), scope=list(ids),
            metrics=metrics(health, names), health=health,
            adoption=adoption or (payload or {}).get("adoption", []),
            source_note=("Live: SALES.RAVEN.SDA_CONSUMPTION_SUMMARY_VIEW, USE_CASE_EXPLORER_ACCOUNT (base renewal ACV), "
                         "A360_DAILY_ACCOUNT_PRODUCT_CATEGORY_REVENUE, A360_WAREHOUSE_ANOMALY_WINDOWS_VIEW, "
                         "A360_COCO_USAGE_USER_DAILY_VIEW. Engagement and actions come from the tracker snapshot. "
                         "All money USD. SALES.RAVEN row-access policies apply."))
        if payload and (set(payload.get("scope", [])) != set(ids)):
            keep = set(ids)
            out["engagement"] = [r for r in payload.get("engagement", []) if r.get("account_id") in keep]
        out.setdefault("coverage", "")
        if product_end:
            out["coverage"] = (out.get("coverage") or "") + f" Product revenue observed through {product_end} (exclusive)."
        return out
    except Exception:
        return payload
