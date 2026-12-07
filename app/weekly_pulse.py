"""Weekly Pulse: a telemetry report card for one account (read-only, SALES.RAVEN A360 views)."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import pandas as pd
import live_data
from tracker_views import PULSE_CSS, TIER_COLOUR, _h, _section, money

WP_CSS = """<style>
.wp-kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:.8rem;margin-bottom:1.4rem}
.wp-two{display:grid;grid-template-columns:1fr 1fr;gap:.9rem;margin-bottom:.6rem}
.wp-card{background:#fff;border:1px solid #e3e9f2;border-radius:14px;padding:.95rem 1.05rem;box-shadow:0 1px 2px rgba(16,42,84,.04)}
.wp-card.top{border-top:3px solid var(--c)}
.wp-card .h{display:flex;justify-content:space-between;align-items:center;font-size:.7rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--c,#5b6b82);margin-bottom:.55rem}
.wp-card .h .n{background:#eef2f7;color:#334a68;border-radius:999px;padding:.08rem .5rem}
.wp-li{font-size:.86rem;line-height:1.45;color:#1f2f46;padding:.42rem .55rem;border-radius:8px;margin-bottom:.3rem}
.wp-li.g{background:#e7f6ec;color:#1d6b3e}.wp-li.r{background:#fdecec;color:#a61b1b}.wp-li.a{background:#fff4e0;color:#8a5300}.wp-li.b{background:#eaf2ff;color:#0f3f8c}
.wp-empty{font-size:.82rem;color:#8a99ad;font-style:italic}
.wp-rows .r{display:grid;grid-template-columns:minmax(120px,1.3fr) 1fr 1fr 1.6fr;gap:.8rem;align-items:center;padding:.55rem 0}
.wp-rows .r+.r{border-top:1px solid #f0f3f8}
.wp-rows .r.hd{font-size:.66rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#5b6b82;padding-top:0}
.wp-rows .nm{font-weight:600;color:#0b2545;font-size:.88rem}
.wp-rows .v{font-size:.88rem;color:#1f2f46}
.wp-bar{height:7px;background:#eef2f7;border-radius:6px;overflow:hidden;margin-top:.25rem}
.wp-bar i{display:block;height:100%;border-radius:6px}
.wp-st{display:grid;grid-template-columns:repeat(3,1fr);gap:.6rem;margin-bottom:.7rem}
.wp-st div{background:#f6f8fb;border-radius:10px;padding:.55rem .7rem}
.wp-st .k{font-size:.64rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#5b6b82}
.wp-st .v{font-size:1.25rem;font-weight:800;color:#0b2545;line-height:1.2}
.wp-st .d{font-size:.72rem}
.wp-up{color:#1d7a46}.wp-dn{color:#a61b1b}.wp-fl{color:#5b6b82}
.wp-ppl{display:flex;justify-content:space-between;gap:.6rem;font-size:.84rem;padding:.35rem 0;color:#1f2f46}
.wp-ppl+.wp-ppl{border-top:1px solid #f0f3f8}
.wp-ppl .m{color:#5b6b82;font-size:.76rem}
.wp-chip{display:inline-block;font-size:.7rem;font-weight:700;border-radius:999px;padding:.12rem .55rem;margin:0 .3rem .3rem 0;background:#eaf2ff;color:#0f3f8c}
.wp-chip.v{background:#f1ebff;color:#6b3fd1}
.wp-stale{font-size:.7rem;font-weight:700;background:#fff4e0;color:#8a5300;border-radius:999px;padding:.1rem .5rem;margin-left:.4rem;text-transform:none;letter-spacing:0}
.wp-note{color:#5b6b82;font-size:.76rem;line-height:1.5;margin-top:.8rem}
@media (max-width:1100px){.wp-kpis{grid-template-columns:repeat(3,minmax(0,1fr))}.wp-two{grid-template-columns:1fr}}
</style>"""


def _frame(q, sql, aid):
    return q(sql, [aid])


def _load(st, q, aid):
    R = 'SALES.RAVEN.'
    sql = {
        'rev': (f"SELECT general_date, product_category, feature, SUM(revenue) revenue FROM {R}A360_DAILY_ACCOUNT_PRODUCT_CATEGORY_REVENUE "
                         "WHERE salesforce_account_id=? AND general_date >= DATEADD(day,-120,CURRENT_DATE) GROUP BY 1,2,3"),
        'coco': (f"SELECT date_at, user_id, COALESCE(NULLIF(display_name,''), user_name) name, origin, SUM(request_count) req, SUM(distinct_sessions) sess, "
                          f"SUM(token_credits) cr FROM {R}A360_COCO_USAGE_USER_DAILY_VIEW WHERE salesforce_account_id=? GROUP BY 1,2,3,4"),
        'si': (f"SELECT ds, user_id, user_name name, SUM(num_requests) req, SUM(total_credits) cr FROM {R}A360_SI_USER_DAY_FACT_VIEW "
                        "WHERE salesforce_account_id=? GROUP BY 1,2,3"),
        'agents': (f"SELECT ds, user_id, user_name name, SUM(num_requests) req, SUM(total_credits) cr FROM {R}A360_CORTEX_AGENTS_USER_DAY_FACT_VIEW "
                            "WHERE salesforce_account_id=? GROUP BY 1,2,3"),
        'newusers': (f"SELECT name, email, default_role, created_on, last_login_date, total_credits_since_creation FROM {R}A360_NEW_USER_CREDITS_VIEW "
                              "WHERE salesforce_account_id=? AND created_on >= DATEADD(day,-30,CURRENT_DATE) ORDER BY created_on DESC LIMIT 25"),
        'wh': (f"SELECT warehouse_id, warehouse_name, DATE_TRUNC('day',date_at)::date d, SUM(credits) cr FROM {R}AGG_DAILY_WAREHOUSE_A360_METRICS "
                        "WHERE salesforce_account_id=? AND date_at >= DATEADD(day,-365,CURRENT_DATE) GROUP BY 1,2,3"),
        'jobs': (f"SELECT name, user_type, total_daily_credits_7 c7, total_daily_credits_14 c14 FROM {R}A360_JOB_CREDITS_USER_VIEW "
                          "WHERE salesforce_account_id=?"),
        'anom': (f"SELECT warehouse_name, category, window_end, status, multiplier FROM {R}A360_WAREHOUSE_ANOMALY_WINDOWS_VIEW "
                          "WHERE salesforce_account_id=? AND category='SPIKE' AND status='ACTIVE' AND multiplier >= 2 AND peak_credits >= 5 "
                          "AND window_end >= DATEADD(day,-14,CURRENT_DATE) ORDER BY multiplier DESC LIMIT 5"),
    }
    # Eight independent A360 reads: run them side by side instead of one after another.
    from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
    ctx = get_script_run_ctx()

    def run(item):
        add_script_run_ctx(ctx=ctx)
        return item[0], _frame(q, item[1], aid)

    with ThreadPoolExecutor(max_workers=len(sql)) as pool:
        data = dict(pool.map(run, sql.items()))
    for k, df in data.items():
        df.columns = [c.lower() for c in df.columns]
    return data


def _days(df, col):
    return pd.to_datetime(df[col], errors='coerce').dt.normalize() if not df.empty else pd.Series(dtype='datetime64[ns]')


def _delta(cur, prior):
    if prior and prior > 0:
        return (cur - prior) / prior
    return None


def _pct(p):
    return f'{p:+,.0%}' if p is not None else ''


def _arrow(cur, prior):
    cls = 'wp-up' if cur > prior else 'wp-dn' if cur < prior else 'wp-fl'
    return cls, '↑' if cur > prior else '↓' if cur < prior else '→'


def _usage(df, date_col, req_col='req'):
    """Weekly users/requests/credits anchored on the source's own latest date."""
    out = {'mx': None, 'users': 0, 'users_prior': 0, 'req': 0, 'req_prior': 0, 'new_users': 0, 'top': [], 'credits': 0.0, 'sess': 0}
    if df.empty:
        return out
    df = df.assign(_d=_days(df, date_col)).dropna(subset=['_d'])
    df[req_col] = pd.to_numeric(df[req_col], errors='coerce').fillna(0)
    if df.empty:
        return out
    mx = df['_d'].max()
    cur = df[df['_d'] > mx - pd.Timedelta(days=7)]
    pri = df[(df['_d'] <= mx - pd.Timedelta(days=7)) & (df['_d'] > mx - pd.Timedelta(days=14))]
    first = df.groupby('user_id')['_d'].min()
    out.update(mx=mx, users=cur.loc[cur[req_col] > 0, 'user_id'].nunique(), users_prior=pri.loc[pri[req_col] > 0, 'user_id'].nunique(),
               req=int(cur[req_col].sum()), req_prior=int(pri[req_col].sum()),
               new_users=int((first > mx - pd.Timedelta(days=7)).sum()) if df['_d'].min() <= mx - pd.Timedelta(days=30) else 0,
               credits=float(pd.to_numeric(cur.get('cr'), errors='coerce').fillna(0).sum()) if 'cr' in cur else 0.0,
               sess=int(pd.to_numeric(cur.get('sess'), errors='coerce').fillna(0).sum()) if 'sess' in cur else 0)
    top = cur.groupby(['user_id', 'name'], dropna=False)[req_col].sum().sort_values(ascending=False).head(5)
    out['top'] = [(str(n or 'Unknown'), int(v)) for (_, n), v in top.items() if v > 0]
    return out


def _person(name):
    name = str(name or '')
    base = name.split('@')[0]
    return ' '.join(p.capitalize() for p in re.split(r'[._+-]', base) if p) or name


def _healthy_tile(q, aid):
    hl = live_data.healthy(q, [aid])
    if hl.empty or hl.iloc[0]["HEALTHY_PCT"] is None or pd.isna(hl.iloc[0]["HEALTHY_PCT"]):
        return '—', 'no healthy target yet', '#5b6b82'
    r = hl.iloc[0]
    return (f'{r["HEALTHY_PCT"]:,.0f}%', f'Target: {money(r["HEALTHY_TARGET"])}, Actual: {money(r["ACTUAL_CONSUMPTION"])}',
            live_data.band_colour(r["HEALTHY_PCT"]))


def render_weekly_pulse(st, alt, q, aid, account_name):
    data = _load(st, q, aid)
    today = pd.Timestamp(date.today())
    st.markdown(PULSE_CSS + WP_CSS, unsafe_allow_html=True)

    # --- consumption by product (anchored on the revenue feed's own latest day)
    rev = data['rev'].copy()
    good, bad = [], []
    cats, new_feats, week_df = [], [], pd.DataFrame()
    cur7 = pri7 = 0.0
    mx_rev = None
    if not rev.empty:
        rev['d'] = _days(rev, 'general_date')
        rev['revenue'] = pd.to_numeric(rev['revenue'], errors='coerce').fillna(0)
        mx_rev = rev['d'].max()
        age = (mx_rev - rev['d']).dt.days
        rev['wk'] = age // 7
        cur7, pri7 = rev.loc[rev.wk == 0, 'revenue'].sum(), rev.loc[rev.wk == 1, 'revenue'].sum()
        for cat, g in rev.groupby('product_category'):
            c, p = g.loc[g.wk == 0, 'revenue'].sum(), g.loc[g.wk == 1, 'revenue'].sum()
            if c or p:
                cats.append((cat or 'Other', c, p))
        cats.sort(key=lambda x: -x[1])
        first = rev.groupby('feature')['d'].min()
        hist = rev['d'].min() <= mx_rev - pd.Timedelta(days=30)
        if hist:
            for feat, d0 in first.items():
                if d0 > mx_rev - pd.Timedelta(days=14) and feat:
                    cat = rev.loc[rev.feature == feat, 'product_category'].iloc[0]
                    spend = rev.loc[(rev.feature == feat) & (rev.wk <= 1), 'revenue'].sum()
                    new_feats.append((feat, cat, spend))
        new_feats.sort(key=lambda x: -x[2])
        week_df = (rev[rev.wk < 8].assign(Week=lambda d: (mx_rev - pd.to_timedelta(d.wk * 7, unit='D')).dt.strftime('Wk to %d %b'),
                                          order=lambda d: -d.wk).groupby(['Week', 'order', 'product_category'], as_index=False)['revenue'].sum()
                   .rename(columns={'product_category': 'Category', 'revenue': 'Consumption $'}))
    wow = _delta(cur7, pri7)

    # --- CoCo / Snowflake Intelligence / agents
    coco, si, agents = _usage(data['coco'], 'date_at'), _usage(data['si'], 'ds'), _usage(data['agents'], 'ds')
    coco_ever = not data['coco'].empty

    # --- users and warehouses
    nu = data['newusers']
    nu_week = int((pd.to_datetime(nu['created_on'], errors='coerce') >= today - pd.Timedelta(days=7)).sum()) if not nu.empty else 0
    wh = data['wh'].copy()
    new_wh = []
    top_wh = []
    if not wh.empty:
        wh['d'] = _days(wh, 'd')
        wh['cr'] = pd.to_numeric(wh['cr'], errors='coerce').fillna(0)
        mxw = wh['d'].max()
        first = wh.groupby(['warehouse_id', 'warehouse_name'])['d'].min()
        for (wid, nm), d0 in first.items():
            if d0 >= today - pd.Timedelta(days=30) and wh['d'].min() <= today - pd.Timedelta(days=45):
                new_wh.append((nm, d0, float(wh.loc[wh.warehouse_id == wid, 'cr'].sum())))
        new_wh.sort(key=lambda x: x[1], reverse=True)
        recent = wh[wh['d'] > mxw - pd.Timedelta(days=7)].groupby('warehouse_name')['cr'].sum().sort_values(ascending=False).head(4)
        top_wh = [(n, float(v)) for n, v in recent.items() if v > 0]
    jobs = data['jobs'].copy()
    active_people = active_svc = 0
    if not jobs.empty:
        jobs['c7'] = pd.to_numeric(jobs['c7'], errors='coerce').fillna(0)
        act = jobs[jobs.c7 > 0]
        active_svc = int((act.user_type.fillna('').str.lower() == 'service').sum())
        active_people = len(act) - active_svc

    # --- going well / needs attention
    if wow is not None and wow >= 0.10:
        good.append(('g', f'Consumption up {wow:,.0%} week on week ({money(pri7)} → {money(cur7)})'))
    elif wow is not None and wow <= -0.15:
        bad.append(('r', f'Consumption down {abs(wow):,.0%} week on week ({money(pri7)} → {money(cur7)})'))
    for cat, c, p in cats:
        d = _delta(c, p)
        if d is not None and abs(c - p) >= 10 and d >= 0.25:
            good.append(('g', f'{cat} up {d:,.0%} ({money(p)} → {money(c)})'))
        elif d is not None and abs(c - p) >= 10 and d <= -0.25:
            bad.append(('a', f'{cat} down {abs(d):,.0%} ({money(p)} → {money(c)})'))
    for feat, cat, spend in new_feats[:3]:
        good.append(('b', f'New product in use: {feat} ({cat})'))
    if coco['users'] and coco['mx'] is not None and (today - coco['mx']).days <= 14:
        extra = f' ({coco["users"] - coco["users_prior"]:+d} vs prior week)' if coco['users_prior'] else ''
        good.append(('g', f'Cortex Code: {coco["users"]} {"person" if coco["users"] == 1 else "people"} active, {coco["req"]:,} requests{extra}'))
    elif coco_ever:
        last = coco['mx']
        bad.append(('a', f'No recent Cortex Code activity (last used {last:%d %b})' if last is not None else 'No recent Cortex Code activity'))
    else:
        bad.append(('a', 'No Cortex Code usage recorded yet'))
    if coco['users_prior'] and coco['users'] < coco['users_prior']:
        bad.append(('a', f'Cortex Code users down ({coco["users_prior"]} → {coco["users"]})'))
    if si['users'] or agents['users']:
        good.append(('g', f'Snowflake Intelligence / agents: {max(si["users"], 0) + max(agents["users"], 0)} active user(s) in the latest week'))
    if len(nu):
        good.append(('g', f'{len(nu)} new Snowflake user{"s" if len(nu) != 1 else ""} created in the last 30 days'))
    if new_wh:
        good.append(('b', f'{len(new_wh)} new warehouse{"s" if len(new_wh) != 1 else ""} in the last 30 days'))
    for _, a in data['anom'].iterrows():
        mult = pd.to_numeric(a.get('multiplier'), errors='coerce')
        bad.append(('r', f'Spend spike on {a.get("warehouse_name")}' + (f' (×{mult:.1f} baseline)' if pd.notna(mult) else '')))
    if not rev.empty and cur7 == 0:
        bad.append(('r', 'No consumption recorded in the latest week'))

    cls, ar = _arrow(cur7, pri7)
    tiles = [
        ('Consumption (7d)', money(cur7) if mx_rev is not None else '—', f'{ar} {_pct(wow)} vs prior week' if wow is not None else 'no prior week', '#1f6feb'),
        ('Cortex Code users', coco['users'], f'{coco["req"]:,} requests', '#6b3fd1'),
        ('Intelligence & agents', max(si['users'], agents['users']), f'{si["req"] + agents["req"]:,} requests', '#0b2545'),
        ('Active users (7d)', active_people, f'{active_svc} service accounts', TIER_COLOUR['green']),
        ('New users (30d)', len(nu), f'{nu_week} in the last 7 days', TIER_COLOUR['amber']),
        ('Healthy consumption', *_healthy_tile(q, aid)),
    ]
    st.markdown('<div class="wp-kpis">' + ''.join(
        f'<div class="pl-kpi" style="--c:{c}"><div class="k">{_h(k)}</div><div class="v">{_h(v)}</div><div class="s">{_h(s)}</div></div>'
        for k, v, s, c in tiles) + '</div>', unsafe_allow_html=True)

    def lst(items, empty):
        return ''.join(f'<div class="wp-li {k}">{_h(t)}</div>' for k, t in items) or f'<div class="wp-empty">{empty}</div>'
    st.markdown(
        '<div class="wp-two">'
        f'<div class="wp-card top" style="--c:{TIER_COLOUR["green"]}"><div class="h">Going well<span class="n">{len(good)}</span></div>{lst(good, "Nothing notable this week.")}</div>'
        f'<div class="wp-card top" style="--c:{TIER_COLOUR["red"]}"><div class="h">Needs attention<span class="n">{len(bad)}</span></div>{lst(bad, "No concerns this week.")}</div>'
        '</div>', unsafe_allow_html=True)

    # --- trend + product adoption
    st.markdown(_section('Consumption by product', '#1f6feb', hint='Latest week vs the week before'), unsafe_allow_html=True)
    if not week_df.empty:
        chart = alt.Chart(week_df).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
            x=alt.X('Week:N', sort=week_df.sort_values('order')['Week'].drop_duplicates().tolist(), title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y('Consumption $:Q', title='Consumption $ (USD)'),
            color=alt.Color('Category:N', legend=alt.Legend(orient='bottom', title=None)),
            tooltip=['Week', 'Category', alt.Tooltip('Consumption $:Q', format='$,.2f')]).properties(height=240)
        st.altair_chart(chart, width='stretch')
    if cats:
        total = max(cur7, 1e-9)
        rows = ['<div class="wp-rows"><div class="r hd"><div>Product category</div><div>Last 7 days</div><div>Prior 7 days</div><div>Change</div></div>']
        for cat, c, p in cats:
            d = _delta(c, p)
            cl, a = _arrow(c, p)
            txt = f'{a} {money(abs(c - p))}' + (f' ({_pct(d)})' if d is not None else (' (new)' if p == 0 and c > 0 else ''))
            rows.append(f'<div class="r"><div class="nm">{_h(cat)}</div><div class="v">{_h(money(c))}'
                        f'<div class="wp-bar"><i style="width:{min(c / total * 100, 100):.0f}%;background:#1f6feb"></i></div></div>'
                        f'<div class="v">{_h(money(p))}</div><div class="v"><span class="{cl}">{_h(txt)}</span></div></div>')
        st.markdown('<div class="wp-card">' + ''.join(rows) + '</div></div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="wp-empty">No product consumption recorded.</div>', unsafe_allow_html=True)
    if new_feats:
        st.markdown('<div style="margin-top:.7rem">' + ''.join(
            f'<span class="wp-chip">New · {_h(f)} <span style="opacity:.7">({_h(c)})</span></span>' for f, c, _ in new_feats[:8]) + '</div>',
            unsafe_allow_html=True)

    # --- Cortex
    def usage_card(title, u, colour, empty, stale_label):
        stale = ''
        if u['mx'] is not None and (today - u['mx']).days > 7:
            stale = f'<span class="wp-stale">data through {u["mx"]:%d %b}</span>'
        if u['mx'] is None:
            return f'<div class="wp-card top" style="--c:{colour}"><div class="h">{title}</div><div class="wp-empty">{empty}</div></div>'
        cu, au = _arrow(u['users'], u['users_prior']), _arrow(u['req'], u['req_prior'])
        stats = (f'<div class="wp-st"><div><div class="k">Users</div><div class="v">{u["users"]}</div>'
                 f'<div class="d {cu[0]}">{cu[1]} vs {u["users_prior"]} prior week</div></div>'
                 f'<div><div class="k">Requests</div><div class="v">{u["req"]:,}</div><div class="d {au[0]}">{au[1]} vs {u["req_prior"]:,} prior week</div></div>'
                 f'<div><div class="k">New users</div><div class="v">{u["new_users"]}</div><div class="d wp-fl">first-time this week</div></div></div>')
        people = ''.join(f'<div class="wp-ppl"><span>{_h(_person(n))}</span><span class="m">{c:,} requests</span></div>' for n, c in u['top'])
        return (f'<div class="wp-card top" style="--c:{colour}"><div class="h">{title}{stale}</div>{stats}'
                + (people or '<div class="wp-empty">No activity in the latest week.</div>') + '</div>')
    origins = ''
    cdf = data['coco']
    if not cdf.empty and coco['mx'] is not None:
        c30 = cdf.assign(_d=_days(cdf, 'date_at'))
        c30 = c30[c30['_d'] > coco['mx'] - pd.Timedelta(days=30)]
        o = c30.groupby(c30['origin'].fillna('Other'))['req'].sum().sort_values(ascending=False).head(4)
        origins = ''.join(f'<span class="wp-chip v">{_h(k)} · {int(v):,}</span>' for k, v in o.items() if v)
    st.markdown(_section('Cortex adoption', '#6b3fd1', hint='Anchored on each source’s latest day'), unsafe_allow_html=True)
    left = usage_card('Cortex Code', coco, '#6b3fd1', 'No Cortex Code usage recorded for this account.', '')
    if origins:
        left = left[:-6] + f'<div style="margin-top:.6rem">{origins}</div></div>'
    si_agents = {k: si[k] + agents[k] if isinstance(si[k], (int, float)) and k not in ('mx', 'top') else si[k] for k in si}
    si_agents['users'] = max(si['users'], agents['users'])
    si_agents['users_prior'] = max(si['users_prior'], agents['users_prior'])
    si_agents['mx'] = max([m for m in (si['mx'], agents['mx']) if m is not None], default=None)
    si_agents['top'] = sorted(si['top'] + agents['top'], key=lambda x: -x[1])[:5]
    right = usage_card('Snowflake Intelligence & agents', si_agents, '#0b2545', 'No Snowflake Intelligence or agent usage recorded.', '')
    st.markdown(f'<div class="wp-two">{left}{right}</div>', unsafe_allow_html=True)

    # --- people and infrastructure
    st.markdown(_section('People & infrastructure', '#1f6feb', hint='Last 30 days'), unsafe_allow_html=True)
    users_html = ''.join(
        f'<div class="wp-ppl"><div>{_h(_person(r["name"]))}<div class="m">{_h(r.get("default_role") or "no default role")}</div></div>'
        f'<span class="m">{pd.to_datetime(r["created_on"]):%d %b}</span></div>' for _, r in nu.iterrows()) if not nu.empty else ''
    wh_html = ''.join(
        f'<div class="wp-ppl"><span>{_h(n)}</span><span class="m">first seen {d:%d %b} · {cr:,.1f} credits</span></div>' for n, d, cr in new_wh)
    top_html = ''.join(f'<div class="wp-ppl"><span>{_h(n)}</span><span class="m">{v:,.1f} credits (7d)</span></div>' for n, v in top_wh)
    st.markdown(
        '<div class="wp-two">'
        f'<div class="wp-card top" style="--c:{TIER_COLOUR["amber"]}"><div class="h">New Snowflake users<span class="n">{len(nu)}</span></div>'
        f'{users_html or "<div class=wp-empty>No new users created in the last 30 days.</div>"}</div>'
        f'<div class="wp-card top" style="--c:#5b6b82"><div class="h">New warehouses<span class="n">{len(new_wh)}</span></div>'
        f'{wh_html or "<div class=wp-empty>No new warehouses in the last 30 days.</div>"}'
        + (f'<div class="h" style="margin-top:.9rem">Busiest warehouses</div>{top_html}' if top_html else '') + '</div></div>', unsafe_allow_html=True)
    st.markdown('<div class="wp-note">Source: SALES.RAVEN A360 views (product revenue, Cortex Code, Snowflake Intelligence, Cortex agents, '
                'new users, warehouse metrics and anomalies). Weeks are the 7 days ending on each source’s latest available day; '
                'dollar figures are consumption $ at contract price.</div>', unsafe_allow_html=True)
