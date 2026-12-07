"""Integrated tracker views. Analytical snapshots are read-only; actions stay live."""
import html
import json
import re
from datetime import date
import pandas as pd
import live_data
from insights import select_snapshot, markdown_table, COLORS, adoption_highlights, _product, _is_ai
from enrichment import as_object, display_text, norm_direction


STAGE_LABEL = {"Go-Live": "Going Live"}  # display names; stored stage values are unchanged


def label(value):
    if value is None or (not isinstance(value, (dict, list)) and pd.isna(value)):
        return ""
    return str(value)


def cell(value):
    return label(value).replace('|', '\\|').replace('\n', ' ')


def bullets(st, value):
    parts = [part.strip(' -') for part in re.split(r'\n+|(?<=[.!?])\s+', label(value)) if part.strip(' -')]
    if parts:
        st.markdown('\n'.join('- ' + part for part in parts))


def snapshot(st, q, table, accounts, owner, live_only=False):
    rows = q(f"SELECT tracker_owner, run_id, started_at, status, payload FROM {table('INSIGHT_SNAPSHOT')} ORDER BY started_at DESC, run_id DESC LIMIT 20")
    payload, notices = select_snapshot(rows.to_dict('records'), owner, accounts['ACCOUNT_ID'].tolist())
    payload = live_data.overlay_payload(q, payload, accounts, owner)
    for notice in notices:
        if notice.startswith(('Partial insights coverage', 'No insights snapshot', 'No usable insights', 'The saved snapshot covers none')) or (live_only and notice.startswith('Stale snapshot')):
            continue
        if 'added since this snapshot' not in notice:
            st.warning(notice)
    return payload


def live_actions(q, table, owner_name):
    frame = q(f"SELECT * FROM {table('NEXT_STEP')} ORDER BY due_date NULLS LAST, priority NULLS LAST, created_at")
    if frame.empty:
        return []
    # Exact identity avoids showing similarly named colleagues' commitments.
    return [row for row in frame.to_dict('records')
            if label(row.get('OWNER_NAME')).strip().casefold() == owner_name.strip().casefold()
            and label(row.get('OWNER_PARTY')).lower() not in ('customer', 'partner')]


def action_group(row, today=None):
    today = today or date.today()
    status = label(row.get('STATUS')).lower()
    if status in ('done', 'cancelled'):
        return status
    if status not in ('open', 'in_progress', ''):
        return 'suggested'
    kind = label(row.get('ACTION_KIND')).lower()
    signals = as_object(row.get('SOURCE_SIGNALS'))
    if kind == 'send_information' or (kind == 'follow_up' and signals.get('promises_content') is True):
        return 'send_notes'
    due = pd.to_datetime(row.get('DUE_DATE'), errors='coerce')
    return 'overdue' if pd.notna(due) and due.date() < today else 'upcoming'


def recommendations(payload, actions):
    if not payload:
        return []
    canonical = {(label(row.get('ACCOUNT_ID')), label(row.get('STEP_ID'))): row for row in actions}
    normalize = lambda text: re.sub(r'\W+', ' ', label(text)).strip().casefold()
    existing = {(label(row.get('ACCOUNT_ID')), normalize(row.get('RECOMMENDATION'))) for row in actions}
    result = []
    for item in payload['actions']['recommendations']:
        linked = item.get('related_action_ids', [])
        # Legacy suggestions lack explicit links, so account-level suppression is conservative.
        if 'related_action_ids' not in item and any(key[0] == item['account_id'] for key in canonical):
            continue
        if any((item['account_id'], action_id) in canonical for action_id in linked):
            continue
        if (item['account_id'], normalize(item.get('action_text', item['text']))) in existing:
            continue
        result.append(item)
    return result[:5]


def show_recommendations(st, payload, actions, allowed=None):
    st.markdown('### Recommended priorities')
    st.caption('Suggestions, not commitments. Reconciled against current actions; older unlinked suggestions may be withheld pending refresh.')
    items = [item for item in recommendations(payload, actions) if allowed is None or item['account_id'] in allowed]
    if not items:
        st.caption('No additional actionable recommendations in the saved insights.')
    for index, item in enumerate(items, 1):
        st.markdown(f"**{index}.** {item['text']}")


def source_details(st, payload):
    if payload:
        with st.expander('Sources & coverage'):
            if payload.get('schema') == 'team_daily_insights_v2':
                bullets(st, payload['coverage'])
                bullets(st, payload['source_note'])
            else:
                st.caption('Legacy report: showing database sources only; news-related footer text is excluded.')
                sources = sorted(set(re.findall(r'\b[A-Z][A-Z0-9_$]*\.[A-Z][A-Z0-9_$]*\.[A-Z][A-Z0-9_$]*\b', payload['source_note'])))
                bullets(st, '\n'.join(sources))


def report_table(st, payload, key, title=None, allowed=None):
    from insights import TABLES
    st.markdown('### ' + (title or TABLES[key][0]))
    rows = payload.get(key, []) if payload else []
    rows = [row for row in rows if allowed is None or row['account_id'] in allowed]
    if rows:
        import copy
        compact = copy.deepcopy(rows)
        detail = []
        for row in compact:
            for index, value in enumerate(row['cells']):
                if len(value) > 180:
                    detail.append((row['account_id'], TABLES[key][1][index], value))
                    row['cells'][index] = value[:160].rsplit(' ', 1)[0].replace('**', '') + '… (details below)'
        body = markdown_table(key, compact, colored=True)
        if key == 'engagement':
            body = body.replace('Tracker changes this run', 'Progress / blockers (as of snapshot)')
        st.markdown(body)
        if detail:
            with st.expander('Full context — ' + (title or TABLES[key][0])):
                account_names = {row['account_id']: row['cells'][0] for row in rows}
                for account_id, column, value in detail:
                    st.markdown(f"**{account_names[account_id]} · {column}**")
                    bullets(st, value)
    else:
        st.caption('No available insight rows for this selection.')


RED_ENGAGEMENT = ('blocked', 'pause')
AMBER_ENGAGEMENT = ('watch', 'low touch', 'handover', 'unavailable')


def account_pulse(account, health, engagement, actions, today=None):
    """Return (tier, reasons) where tier is red, amber or green."""
    red, amber = pulse_flags(account, health, engagement, actions, today)
    tier = 'red' if red else 'amber' if amber else 'green'
    return tier, red + amber


def pulse_flags(account, health, engagement, actions, today=None):
    """Return (red reasons, amber reasons)."""
    today = today or date.today()
    red, amber = [], []
    status = health.get('status', '')
    values = health.get('values') or {}
    current, prior = values.get('revenue_30d'), values.get('revenue_prior_30d')
    if current is not None and prior:
        pct = (current - prior) / prior * 100
        if pct <= -25:
            red.append(f'Consumption $ ↓ {abs(pct):,.0f}% (30d)')
    if status == 'Attention' and not any(r.startswith('Consumption $') for r in red):
        red.append('Consumption flagged for attention')
    hp = account.get('HEALTHY_PCT') if hasattr(account, 'get') else None
    if hp is None or pd.isna(hp):
        hp = values.get('healthy_pct')
    months = account.get('MONTHS_IN') if hasattr(account, 'get') else None
    if hp is not None and not pd.isna(hp) and hp < 100:
        established = months is not None and not pd.isna(months) and months >= 3
        (red if hp < 50 and established else amber).append(f'Below healthy consumption target ({hp:,.0f}%)')
    # handed over (owner ticked it post activation): engagement, window and silence are expected, not signals
    handed = pd.notna(pd.to_datetime(account.get('HANDED_OVER_DATE'), errors='coerce'))
    overdue = sum(action_bucket(row, today) == 'overdue' for row in actions)
    if overdue:
        red.append(f'{overdue} overdue commitment' + ('s' if overdue > 1 else ''))
    last = pd.to_datetime(account.get('LAST_ACTIVITY_DATE'), errors='coerce')
    paused = pd.notna(pd.to_datetime(account.get('PAUSED_AT'), errors='coerce'))  # owner paused it: silence is expected
    if pd.notna(last) and not handed and not paused and (today - last.date()).days > 21:
        amber.append(f'No activity in {(today - last.date()).days} days')
    return red, amber


PULSE_CSS = """<style>
.pl-head{display:flex;justify-content:space-between;align-items:flex-end;gap:1rem;margin:-.25rem 0 1rem}
.pl-sub{color:#5b6b82;font-size:.95rem}
.pl-fresh{color:#5b6b82;font-size:.8rem;background:#fff;border:1px solid #e3e9f2;border-radius:999px;padding:.3rem .75rem;white-space:nowrap}
.pl-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:.85rem;margin-bottom:1.6rem}
.pl-kpi{background:#fff;border:1px solid #e3e9f2;border-radius:14px;padding:1rem 1.1rem;position:relative;overflow:hidden;box-shadow:0 1px 2px rgba(16,42,84,.04)}
.pl-kpi:before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--c)}
.pl-kpi .k{font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:#5b6b82;font-weight:600}
.pl-kpi .v{font-size:1.9rem;font-weight:700;color:#0b2545;line-height:1.15;margin-top:.25rem}
.pl-kpi .s{font-size:.8rem;color:#5b6b82;margin-top:.15rem}
.pl-sec{display:flex;align-items:center;gap:.6rem;margin:1.4rem 0 .7rem}
.pl-sec h4{margin:0!important;padding:0!important;font-size:1.08rem!important;color:#0b2545!important}
.pl-sec .n{font-size:.75rem;font-weight:700;border-radius:999px;padding:.12rem .55rem;color:#fff;background:var(--c)}
.pl-sec .h{color:#5b6b82;font-size:.82rem}
.pl-movers{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:.7rem}
.pl-mv{background:#fff;border:1px solid #e3e9f2;border-radius:12px;padding:.75rem .9rem}
.pl-mv .a{font-weight:600;color:#0b2545;font-size:.9rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pl-mv .r{display:flex;justify-content:space-between;align-items:baseline;margin-top:.2rem}
.pl-mv .d{font-weight:700;font-size:1.05rem}
.pl-mv .m{color:#5b6b82;font-size:.78rem}
.pl-mv .bar{height:4px;border-radius:4px;background:#eef2f7;margin-top:.5rem;overflow:hidden}
.pl-mv .bar i{display:block;height:100%;border-radius:4px}
.pl-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:.85rem}
.pl-card{background:#fff;border:1px solid #e3e9f2;border-top:3px solid var(--c);border-radius:14px;padding:.95rem 1.05rem;display:flex;flex-direction:column;gap:.55rem;box-shadow:0 1px 2px rgba(16,42,84,.04)}
.pl-card .t{display:flex;justify-content:space-between;gap:.5rem;align-items:flex-start}
.pl-card .nm{font-weight:700;color:#0b2545;font-size:1rem;line-height:1.25}
.pl-card .st{color:#5b6b82;font-size:.8rem;margin-top:.1rem}
.pl-pill{font-size:.72rem;font-weight:600;border-radius:999px;padding:.15rem .55rem;white-space:nowrap;background:#eef2f7;color:#334a68}
.pl-use{background:#f6f8fb;border-radius:10px;padding:.5rem .65rem}
.pl-use .r{display:flex;justify-content:space-between;align-items:baseline}
.pl-use .lb{font-size:.68rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#5b6b82}
.pl-use .d{font-weight:700;font-size:.95rem}
.pl-use+.pl-use{margin-top:.45rem}
.pl-use .m{color:#5b6b82;font-size:.78rem}
.pl-use .bar{height:4px;border-radius:4px;background:#e3e9f2;margin-top:.35rem;overflow:hidden}
.pl-use .bar i{display:block;height:100%;border-radius:4px}
.pl-flags{display:flex;flex-direction:column;gap:.3rem}
.pl-flag{font-size:.83rem;line-height:1.35;border-radius:8px;padding:.32rem .55rem}
.pl-flag.red{background:#fdecec;color:#a61b1b}
.pl-flag.blue{background:#eaf2ff;color:#0f3f8c}
.pl-flag.green{background:#e7f6ec;color:#1d6b3e}
.pl-flag .x{opacity:.8;font-size:.76rem}
.pl-flag.amber{background:#fff4e0;color:#8a5300}
.pl-adopt{background:#eaf2ff;border:1px solid #c9dcff;border-radius:10px;padding:.5rem .65rem;font-size:.83rem;color:#0f3f8c;line-height:1.4}
.pl-adopt .lb{font-size:.68rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#1f6feb;margin-bottom:.15rem}
.pl-adopt .x{color:#4a6a9c;font-size:.76rem}
.pl-mvl{font-size:.8rem;line-height:1.4;color:#1f2f46}
.pl-mvl .u{color:#1d7a46;font-weight:600}.pl-mvl .dn{color:#a61b1b;font-weight:600}
.pl-ai{font-size:.66rem;font-weight:700;color:#6b3fd1;background:#f1ebff;border-radius:6px;padding:.05rem .35rem;margin-left:.3rem}
.pl-ok{font-size:.83rem;color:#1d7a46}
.pl-now{font-size:.85rem;color:#1f2f46;line-height:1.4}
.pl-now b{color:#0b2545}
.pl-foot{border-top:1px solid #eef2f7;padding-top:.5rem;font-size:.78rem;color:#5b6b82;display:flex;flex-direction:column;gap:.15rem}
.pl-ad{background:#fff;border:1px solid #e3e9f2;border-radius:14px;padding:1rem 1.1rem;height:100%}
.pl-ad h5{margin:0 0 .6rem!important;font-size:.95rem!important;display:flex;align-items:center;gap:.45rem}
.pl-ad h5 i{width:8px;height:8px;border-radius:50%;background:var(--c);display:inline-block}
.pl-ad .it{padding:.5rem 0;border-top:1px solid #f0f3f8;font-size:.84rem;line-height:1.4;color:#1f2f46}
.pl-ad .it b{color:#0b2545}
.pl-ad .x{color:#5b6b82;font-size:.78rem}
.pl-ad .ai{font-size:.68rem;font-weight:700;color:#6b3fd1;background:#f1ebff;border-radius:6px;padding:.05rem .35rem;margin-left:.3rem}
.pl-ad .e{color:#8a99ad;font-size:.84rem;font-style:italic}
@media (max-width:1100px){.pl-kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
</style>"""

TIER_COLOUR = {'red': '#d64545', 'amber': '#e39b21', 'green': '#2e9e5b'}


def _h(value):
    """Escape for HTML and keep **bold** from engagement prose."""
    return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', html.escape(str(value)))


def _section(title, colour, count=None, hint=''):
    n = f'<span class="n" style="--c:{colour}">{count}</span>' if count is not None else ''
    h = f'<span class="h">{_h(hint)}</span>' if hint else ''
    return f'<div class="pl-sec"><h4>{_h(title)}</h4>{n}{h}</div>'


def portfolio_insights(st, q, table, accounts, owner, owner_name, navigate, show_heading=True):
    payload = snapshot(st, q, table, accounts, owner) or {}
    health = {row['account_id']: row for row in payload.get('health', [])}
    engagement = {row['account_id']: row for row in payload.get('engagement', [])}
    open_actions = [row for row in live_actions(q, table, owner_name)
                    if action_group(row) in ('send_notes', 'overdue', 'upcoming')]
    by_account = {}
    for row in open_actions:
        by_account.setdefault(row.get('ACCOUNT_ID'), []).append(row)
    pulses = []
    for account in accounts.to_dict('records'):
        aid = account['ACCOUNT_ID']
        red, amber = pulse_flags(account, health.get(aid, {}), engagement.get(aid), by_account.get(aid, []))
        tier = 'red' if red else 'amber' if amber else 'green'
        pulses.append((tier, red, amber, account, engagement.get(aid)))
    order = {'red': 0, 'amber': 1, 'green': 2}
    pulses.sort(key=lambda p: (order[p[0]], -len(p[1]) - len(p[2]), p[3]['ACCOUNT_NAME']))
    count = {t: sum(p[0] == t for p in pulses) for t in order}

    updated = short_date(payload.get('generated_at'))

    st.markdown(PULSE_CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="pl-head"><div class="pl-sub">Every signal for each account in one place: consumption, '
        'engagement, commitments and activity.</div>'
        f'<div class="pl-fresh">{"Insights updated " + updated if updated else "Not yet updated"}</div></div>',
        unsafe_allow_html=True)
    total = len(pulses)
    tiles = [
        ('Needs attention', count['red'], f'of {total} accounts', TIER_COLOUR['red']),
        ('Keep an eye on', count['amber'], f'of {total} accounts', TIER_COLOUR['amber']),
        ('Steady', count['green'], f'of {total} accounts', TIER_COLOUR['green']),
    ]
    targeted = [p[3] for p in pulses if p[3].get('HEALTHY_PCT') is not None and not pd.isna(p[3].get('HEALTHY_PCT'))]
    if targeted:
        at_pace = sum(a['HEALTHY_PCT'] >= 100 for a in targeted)
        tiles.insert(0, ('On healthy pace', f'{at_pace} of {len(targeted)}', 'at or above healthy consumption target',
                         live_data.GREEN if at_pace / len(targeted) >= 0.75 else live_data.AMBER if at_pace / len(targeted) >= 0.5 else live_data.RED))
    st.markdown('<div class="pl-kpis">' + ''.join(
        f'<div class="pl-kpi" style="--c:{c}"><div class="k">{_h(k)}</div><div class="v">{_h(v)}</div>'
        f'<div class="s">{_h(s)}</div></div>' for k, v, s, c in tiles) + '</div>', unsafe_allow_html=True)

    # consumption movers
    names = dict(zip(accounts['ACCOUNT_ID'], accounts['ACCOUNT_NAME']))
    movers = []
    for aid, item in health.items():
        v = item.get('values') or {}
        c, p = v.get('revenue_30d'), v.get('revenue_prior_30d')
        if aid in names and c is not None and p and not pd.isna(c) and not pd.isna(p) and p > 0:
            movers.append((names[aid], c, p, (c - p) / p))
    usage_by = {m[0]: m for m in movers}
    # product adoption per account, shown inside each card
    adopt_rows = [row for row in payload.get('adoption', []) if row['account_id'] in names]
    glance = adoption_highlights(adopt_rows, names) if payload else {'new': [], 'growing': [], 'declining': [], 'quiet': []}
    new_by, moves_by = {}, {}
    for n in glance['new']:
        new_by.setdefault(n['account'], []).append(n)
    for m in glance['growing'] + glance['declining']:
        moves_by.setdefault(m['account'], []).append(m)

    def ai(item):
        return '<span class="pl-ai">AI/ML</span>' if item.get('ai') else ''

    def adoption_flags(name):
        out = ''
        for n in new_by.get(name, []):
            people = f' <span class="x">· {_h(", ".join(n["people"][:2]))}</span>' if n.get('people') else ''
            out += f'<div class="pl-flag blue">● New adoption: {_h(", ".join(n["products"]))}{ai(n)}{people}</div>'
        for m in moves_by.get(name, []):
            up = m['current'] >= m['baseline']
            pct = f"{m['pct']:+,.0%}" if m['baseline'] else 'from zero'
            out += (f'<div class="pl-flag {"green" if up else "red"}">● {_h(m["product"])} {"↑" if up else "↓"} {pct}{ai(m)} '
                    f'<span class="x">${m["baseline"]:,.0f} → ${m["current"]:,.0f}</span></div>')
        return out

    healthy_by = {a['ACCOUNT_ID']: a for a in accounts.to_dict('records')}

    def healthy_html(aid):
        a = healthy_by.get(aid) or {}
        pct = a.get('HEALTHY_PCT')
        if pct is None or pd.isna(pct):
            return ''
        label_, colour, _ = healthy_info(pct)
        return (f'<div class="pl-use"><div class="r"><span class="lb">Healthy consumption</span>'
                f'<span class="d" style="color:{colour}">{_h(label_)}</span></div>'
                f'<div class="r"><span class="m">healthy target and actual</span>'
                f'<span class="m">Target: {_h(money(a.get("HEALTHY_TARGET")))}, Actual: {_h(money(a.get("ACTUAL_CONSUMPTION")))}</span></div>'
                f'<div class="bar"><i style="width:{min(pct, 100):.0f}%;background:{colour}"></i></div></div>')

    def usage_html(name):
        m = usage_by.get(name)
        if not m:
            return ''
        _, c, p, pct = m
        colour = '#2e9e5b' if pct > 0 else '#d64545' if pct < 0 else '#8a99ad'
        arrow = '↑' if pct > 0 else '↓' if pct < 0 else '→'
        return (f'<div class="pl-use"><div class="r"><span class="lb">Consumption 30d</span>'
                f'<span class="d" style="color:{colour}">{arrow} {abs(pct):,.0%}</span></div>'
                f'<div class="r"><span class="m">vs prior 30 days</span><span class="m">{_h(money(p))} → {_h(money(c))}</span></div>'
                f'<div class="bar"><i style="width:{min(abs(pct), 1) * 100:.0f}%;background:{colour}"></i></div></div>')

    # account cards by tier
    sections = [('red', 'Needs attention'), ('amber', 'Keep an eye on'), ('green', 'Steady')]
    for tier, title in sections:
        group = [p for p in pulses if p[0] == tier]
        if not group:
            continue
        st.markdown(_section(title, TIER_COLOUR[tier], len(group)), unsafe_allow_html=True)
        cards = []
        for _, red, amber, account, eng in group:
            days = pd.to_numeric(account.get('ENGAGEMENT_DAYS_REMAINING'), errors='coerce')
            if pd.notna(pd.to_datetime(account.get('HANDED_OVER_DATE'), errors='coerce')):
                pill = 'Post activation'
            elif pd.notna(pd.to_datetime(account.get('PAUSED_AT'), errors='coerce')):
                pill = 'Paused' + (f' · {days:.0f}d left' if pd.notna(days) else '')
            else:
                pill = f'{days:.0f}d left' if pd.notna(days) else ''
            # the consumption strip already shows the 30d change
            flags = ''.join(f'<div class="pl-flag red">● {_h(r)}</div>' for r in red if not r.startswith('Consumption $'))
            flags += ''.join(f'<div class="pl-flag amber">● {_h(r)}</div>' for r in amber if not r.startswith('Consumption $'))
            flags += adoption_flags(account['ACCOUNT_NAME'])
            if not flags:
                flags = '<div class="pl-ok">✓ No flags</div>'
            now, foot = '', []
            if eng:
                cells = eng.get('cells', [])
                if pill != 'Post activation' and len(cells) > 3 and cell(cells[3]) not in ('', 'N/A', 'Unavailable'):
                    now = f'<div class="pl-now"><b>Now:</b> {_h(cell(cells[3]))}</div>'
                if len(cells) > 1 and cell(cells[1]):
                    foot.append(f'Last touch: {_h(cell(cells[1]))}')
            nxt = by_account.get(account['ACCOUNT_ID'], [])
            if nxt:
                foot.append(f"Next: {_h(display_text(label(nxt[0].get('RECOMMENDATION'))))} ({len(nxt)} open)")
            footer = f'<div class="pl-foot">{"".join(f"<div>{x}</div>" for x in foot)}</div>' if foot else ''
            pill_html = f'<span class="pl-pill">{_h(pill)}</span>' if pill else ''
            cards.append(
                f'<div class="pl-card" style="--c:{TIER_COLOUR[tier]}"><div class="t"><div>'
                f'<div class="nm">{_h(account["ACCOUNT_NAME"])}</div>'
                f'<div class="st">{_h(STAGE_LABEL.get(label(account.get("CURRENT_STAGE")), label(account.get("CURRENT_STAGE"))))}</div></div>{pill_html}</div>'
                f'{healthy_html(account["ACCOUNT_ID"])}{usage_html(account["ACCOUNT_NAME"])}<div class="pl-flags">{flags}</div>{now}{footer}</div>')
        st.markdown('<div class="pl-cards">' + ''.join(cards) + '</div>', unsafe_allow_html=True)



def product_adoption_section(st, payload, names, glance):
    st.markdown(_section('Product adoption', '#6b3fd1', hint='New adoption and material changes are shown on each account card above'), unsafe_allow_html=True)
    if not payload:
        st.info('Product adoption and consumption $ appear once your first insights snapshot is saved. Setup '
                'saves it as its final step; if setup has finished, say "Refresh my team activation tracker app".')
        return
    allowed = set(names)
    rows = [row for row in payload.get('adoption', []) if row['account_id'] in allowed]
    period = next((row.get('comparison_period') for row in rows if row.get('comparison_period')), None)
    st.caption(('Changes compare ' + period + '. ' if period else '') + 'Dollar figures are consumption $ (credits valued at the contract price).')
    if glance['quiet']:
        st.caption('No material change: ' + ', '.join(glance['quiet']))
    st.caption('Material = at least \\$20 and 25% change in 30d product consumption $. Early exploration and steady usage are in the detail below.')
    with st.expander('Product-level detail'):
        signals = st.multiselect('Filter by adoption signals', ['New in window', 'Growing', 'Declining', 'Established AI', 'Early exploration', 'No material change', 'Adjustment / validate', 'Unavailable'], key='adoption_signals')
        filtered = dict(payload)
        detail = rows
        if signals:
            # Only typed signals are filterable; never infer classification from display prose.
            detail = [row for row in rows if row.get('signal') in signals]
            if any('signal' not in row for row in payload['adoption']):
                st.info('Older snapshot rows lack typed signals. Clear the signal filter to see them; refresh to enable classification.')
        filtered['adoption'] = detail
        report_table(st, filtered, 'adoption')
    if payload.get('exceptions'):
        report_table(st, payload, 'exceptions', allowed=allowed)


def engagement_label(account):
    """Short engagement status for the page title: (text, badge colour)."""
    days = pd.to_numeric(account.get('ENGAGEMENT_DAYS_REMAINING'), errors='coerce')
    if pd.notna(pd.to_datetime(account.get('HANDED_OVER_DATE'), errors='coerce')):
        return 'Post activation', 'gray'
    if pd.notna(pd.to_datetime(account.get('PAUSED_AT'), errors='coerce')):
        since = pd.to_datetime(account.get('PAUSED_AT')).strftime('%-d %b')
        return f"Paused since {since}" + (f" · {int(round(days))} days left" if pd.notna(days) else ''), 'gray'
    if pd.isna(days):
        return '', 'gray'
    if days <= 0:
        return 'Engagement past 90 days', 'orange'
    n = int(round(days))
    return f"{n} {'day' if n == 1 else 'days'} left of engagement", 'orange' if days <= 14 else 'green'


def number(value, unit=''):
    if value is None or pd.isna(value):
        return 'Unavailable'
    if 0 < abs(value) < .01:
        return ('−' if value < 0 else '') + '<0.01' + unit
    return f'{value:,.2f}{unit}'


def change(current, prior, unit=''):
    if current is None or prior is None or pd.isna(current) or pd.isna(prior):
        return 'Unavailable'
    delta = current - prior
    arrow = '↑' if delta > 0 else '↓' if delta < 0 else '→'
    pct = f'{delta / prior * 100:+,.1f}%' if prior > 0 else 'no positive baseline'
    return f'{arrow} {delta:+,.2f}{unit} ({pct})'


def consumption_table(names, allowed, health):
    output = ['| Account | 30d consumption | vs prior 30d | Consumed on contract | Base renewal ACV | % of ACV consumed | Contract ends | Forecast at end | Health |',
              '|---|---:|---:|---:|---:|---:|---|---|---|']
    for account_id, name in names.items():
        if account_id not in allowed:
            continue
        item = health.get(account_id, {})
        status = item.get('status', 'Unavailable')
        v = item.get('values') or {}
        cap = acv_used_pct(v)
        output.append('| ' + ' | '.join([
            f'**{cell(name)}**', money(v.get('revenue_30d')), money_change(v.get('revenue_30d'), v.get('revenue_prior_30d')),
            money(v.get('contract_consumed')), money(v.get('contract_value')),
            f'{cap:,.1f}%' if cap is not None else '—', short_date(v.get('contract_end')) or '—', forecast(v),
            f':{COLORS.get(status, "gray")}[**{status}**]']) + ' |')
    return output


def acv_used_pct(values):
    used, acv = values.get('contract_consumed'), values.get('contract_value')
    if used is not None and acv and not pd.isna(used) and not pd.isna(acv) and acv > 0:
        return 100 * used / acv
    return None


def healthy_info(pct, actual=None, target=None):
    """(label, colour, sub) for a healthy-consumption figure; label is '—' when there is no target yet."""
    if pct is None or pd.isna(pct):
        return '—', '#5b6b82', 'no healthy target yet'
    sub = f'Target: {money(target)}, Actual: {money(actual)}' if actual is not None and target is not None else ''
    return f'{pct:,.0f}%', live_data.band_colour(pct), sub


def money(value):
    if value is None or pd.isna(value):
        return '—'
    sign = '−' if value < 0 else ''
    value = abs(value)
    return f'{sign}${value:,.0f}' if value >= 100 else f'{sign}${value:,.2f}'


def money_change(current, prior):
    """Arrow, $ delta and % vs prior; % omitted when there is no positive baseline."""
    if current is None or prior is None or pd.isna(current) or pd.isna(prior):
        return '—'
    delta = current - prior
    arrow = '↑' if delta > 0 else '↓' if delta < 0 else '→'
    text = f'{arrow} {money(abs(delta))}'
    return text + (f' ({delta / prior * 100:+,.0f}%)' if prior > 0 else '')


def short_date(value):
    parsed = pd.to_datetime(value, errors='coerce')
    return f'{parsed:%d %b %Y}' if pd.notna(parsed) else ''


def forecast(values):
    amount = values.get('forecast_overage')
    if amount is None or pd.isna(amount):
        return '—'
    if amount > 0:
        when = short_date(values.get('overage_date'))
        return f':green[Overage {money(amount)}]' + (f' · from {when}' if when else '')
    return f':blue[Underuse {money(-amount)}]' if amount < 0 else 'On target'


CONS_CSS = """<style>
.cs-tbl{background:#fff;border:1px solid #e3e9f2;border-radius:14px;overflow:hidden;box-shadow:0 1px 2px rgba(16,42,84,.04)}
.cs-row{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1.15fr) minmax(0,1fr) minmax(0,1.35fr) minmax(0,.8fr) minmax(0,1fr);gap:1rem;align-items:center;padding:.85rem 1.1rem}
.cs-row+.cs-row{border-top:1px solid #eef2f7}
.cs-row.h{background:#f6f8fb;font-size:.68rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#5b6b82;padding:.6rem 1.1rem}
.cs-nm{font-weight:700;color:#0b2545;font-size:.92rem;line-height:1.25}
.cs-hp{display:inline-block;margin-top:.25rem;font-size:.68rem;font-weight:700;border-radius:999px;padding:.1rem .5rem}
.cs-big{font-weight:700;color:#0b2545;font-size:1rem}
.cs-sm{font-size:.76rem;color:#5b6b82;margin-top:.1rem}
.cs-bar{height:8px;border-radius:6px;background:#eef2f7;overflow:hidden;margin:.3rem 0 .2rem}
.cs-bar i{display:block;height:100%;border-radius:6px}
.cs-fc{display:inline-block;font-size:.78rem;font-weight:600;border-radius:8px;padding:.25rem .55rem}
.cs-up{color:#1d7a46}.cs-dn{color:#a61b1b}.cs-fl{color:#5b6b82}
.cs-note{color:#5b6b82;font-size:.78rem;line-height:1.5;margin-top:.8rem}
</style>"""

HEALTH_STYLE = {'Attention': ('#fdecec', '#a61b1b'), 'Watch': ('#fff4e0', '#8a5300'), 'Healthy': ('#e7f6ec', '#1d6b3e'),
                'New': ('#eaf2ff', '#0f3f8c')}


def consumption_view(st, q, table, accounts, owner):
    st.title('Consumption')
    payload = snapshot(st, q, table, accounts, owner, live_only=True)
    names = dict(zip(accounts['ACCOUNT_ID'], accounts['ACCOUNT_NAME']))
    health = {row['account_id']: row for row in payload['health']} if payload else {}
    if not payload:
        st.info('Consumption $ appear once your first insights snapshot is saved. Setup '
                'saves it as its final step; if setup has finished, say "Refresh my team activation tracker app".')
        return
    selected = st.multiselect('Filter by accounts', list(names), format_func=names.get, key='consumption_accounts',
                              placeholder='All accounts')
    allowed = set(selected or names)
    rows = []
    for aid, name in names.items():
        if aid in allowed:
            rows.append((name, health.get(aid, {}).get('status', 'Unavailable'), health.get(aid, {}).get('values') or {}))

    def total(key):
        vals = [v.get(key) for _, _, v in rows if v.get(key) is not None and not pd.isna(v.get(key))]
        return sum(vals) if vals else None

    cur, pri = total('revenue_30d'), total('revenue_prior_30d')
    used, acv = total('contract_consumed'), total('contract_value')
    over = [v for _, _, v in rows if (v.get('forecast_overage') or 0) > 0]
    under = [v for _, _, v in rows if (v.get('forecast_overage') or 0) < 0]
    updated = short_date(payload.get('generated_at'))
    through = max((v.get('data_through') or '' for _, _, v in rows), default='')

    st.markdown(PULSE_CSS + CONS_CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="pl-head"><div class="pl-sub">How every account is tracking against its contract: '
        'recent consumption, capacity used and where it is heading.</div>'
        f'<div class="pl-fresh">{"Updated " + updated if updated else "Not yet updated"}'
        f'{" · data through " + short_date(through) if through else ""}</div></div>', unsafe_allow_html=True)
    pct_used = f'{used / acv:,.0%} of base renewal ACV' if used is not None and acv else '—'
    with_target = [v for _, _, v in rows if v.get('healthy_target') and v.get('healthy_pct') is not None]
    on_pace = sum(v['healthy_pct'] >= 100 for v in with_target)
    tgt_sum = sum(v['healthy_target'] for v in with_target)
    act_sum = sum(v.get('contract_consumed') or 0 for v in with_target)
    pace_sub = f'{act_sum / tgt_sum:,.0%} of target overall (Target: {money(tgt_sum)}, Actual: {money(act_sum)})' if tgt_sum else 'no healthy targets yet'
    tiles = [
        ('On healthy pace', f'{on_pace} of {len(with_target)}' if with_target else '—', pace_sub,
         live_data.band_colour(100 * act_sum / tgt_sum) if tgt_sum else '#5b6b82'),
        ('Consumption (30d)', money(cur), f'{money_change(cur, pri)} vs prior 30d', '#1f6feb'),
        ('Consumed on contract', money(used), pct_used, '#0b2545'),
        ('Base renewal ACV', money(acv), f'{len(rows)} accounts', '#5b6b82'),
        ('Forecast overage', str(len(over)), f'{money(sum(v["forecast_overage"] for v in over))} predicted' if over else 'No accounts', '#2e9e5b'),
        ('Forecast underuse', str(len(under)), f'{money(-sum(v["forecast_overage"] for v in under))} unused' if under else 'No accounts', '#d64545'),
    ]
    st.markdown('<div class="pl-kpis">' + ''.join(
        f'<div class="pl-kpi" style="--c:{c}"><div class="k">{_h(k)}</div><div class="v">{_h(v)}</div>'
        f'<div class="s">{_h(s)}</div></div>' for k, v, s, c in tiles) + '</div>', unsafe_allow_html=True)

    order = {'Attention': 0, 'Watch': 1, 'New': 2, 'Healthy': 3}
    rows.sort(key=lambda r: (order.get(r[1], 4), -(r[2].get('revenue_30d') or 0)))
    st.markdown(_section('Accounts', '#1f6feb', len(rows), 'Sorted by health, then 30-day consumption'), unsafe_allow_html=True)
    out = ['<div class="cs-row h"><div>Account</div><div>Healthy consumption</div><div>Consumption 30d</div><div>Consumed on contract</div>'
           '<div>Contract ends</div><div>Forecast at end</div></div>']
    for name, status, v in rows:
        bg, fg = HEALTH_STYLE.get(status, ('#eef2f7', '#5b6b82'))
        c, p = v.get('revenue_30d'), v.get('revenue_prior_30d')
        if c is not None and p is not None and not pd.isna(c) and not pd.isna(p):
            d = c - p
            cls, arrow = ('cs-up', '↑') if d > 0 else ('cs-dn', '↓') if d < 0 else ('cs-fl', '→')
            pct = f' ({d / p:+,.0%})' if p > 0 else ''
            trend = f'<div class="cs-sm"><span class="{cls}">{arrow} {_h(money(abs(d)))}{pct}</span> vs prior</div>'
        else:
            trend = '<div class="cs-sm">No prior period</div>'
        cap = acv_used_pct(v)
        if cap is not None:
            colour = '#e39b21' if cap > 100 else '#1f6feb'
            usage = (f'<div class="r" style="display:flex;justify-content:space-between"><span class="cs-big">{cap:,.0f}%</span>'
                     f'<span class="cs-sm">{_h(money(v.get("contract_consumed")))} of {_h(money(v.get("contract_value")))}</span></div>'
                     f'<div class="cs-bar"><i style="width:{min(cap, 100):.0f}%;background:{colour}"></i></div>')
        else:
            usage = f'<div class="cs-sm">{_h(money(v.get("contract_consumed")))} consumed · no ACV on record</div>'
        amount = v.get('forecast_overage')
        if amount is None or pd.isna(amount):
            fc = '<span class="cs-sm">—</span>'
        elif amount > 0:
            when = short_date(v.get('overage_date'))
            fc = (f'<span class="cs-fc" style="background:#e7f6ec;color:#1d6b3e">Overage {_h(money(amount))}</span>'
                  + (f'<div class="cs-sm">from {_h(when)}</div>' if when else ''))
        elif amount < 0:
            fc = f'<span class="cs-fc" style="background:#fdecec;color:#a61b1b">Underuse {_h(money(-amount))}</span>'
        else:
            fc = '<span class="cs-fc" style="background:#e7f6ec;color:#1d6b3e">On target</span>'
        h_label, h_colour, h_sub = healthy_info(v.get('healthy_pct'), v.get('contract_consumed'), v.get('healthy_target'))
        h_bar = (f'<div class="cs-bar"><i style="width:{min(v["healthy_pct"], 100):.0f}%;background:{h_colour}"></i></div>'
                 if v.get('healthy_pct') is not None else '')
        h_cell = f'<div class="cs-big" style="color:{h_colour}">{_h(h_label)}</div><div class="cs-sm">{_h(h_sub)}</div>{h_bar}'
        out.append(
            f'<div class="cs-row"><div><div class="cs-nm">{_h(name)}</div>'
            f'<span class="cs-hp" style="background:{bg};color:{fg}">{_h(status)}</span></div>'
            f'<div>{h_cell}</div>'
            f'<div><div class="cs-big">{_h(money(c))}</div>{trend}</div>'
            f'<div>{usage}</div>'
            f'<div class="cs-big" style="font-size:.88rem">{_h(short_date(v.get("contract_end")) or "—")}</div>'
            f'<div>{fc}</div></div>')
    st.markdown('<div class="cs-tbl">' + ''.join(out) + '</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="cs-note">All $ are USD (consumption valued at contract price). Consumed on contract is consumption '
        'since the contract start date, not YTD; the bar shows that as a share of base renewal ACV. 30d compares the last '
        '30 days with the 30 days before; green is growth, red is decline. Healthy consumption is consumed on contract '
        'as a share of the healthy target (the linear pace to the contract amount): green at 100% or more, amber '
        '75-99%, red below 75%. Forecast is the predicted overage or '
        'unused capacity at contract end.</div>', unsafe_allow_html=True)


def due_phrase(due, today=None):
    today = today or date.today()
    days = (due.date() - today).days
    if days < 0:
        return f":red[**{-days}d overdue**]"
    if days == 0:
        return ':orange[**Due today**]'
    if days == 1:
        return ':orange[**Due tomorrow**]'
    return f"Due {due.strftime('%a %d %b')}"


def action_bucket(row, today=None):
    today = today or date.today()
    due = pd.to_datetime(row.get('DUE_DATE'), errors='coerce')
    if pd.notna(due) and due.date() < today:
        return 'overdue'
    if action_group(row, today) == 'send_notes':
        return 'notes'
    if pd.notna(due) and (due.date() - today).days <= 7:
        return 'week'
    return 'later'


ACTIONS_CSS = """<style>
[class*="st-key-aigrp_"]{background:#fff;border:1px solid #e3e9f2!important;border-radius:14px!important;
  box-shadow:0 1px 2px rgba(16,42,84,.04);padding:.9rem 1.05rem!important;gap:.35rem!important}
.ai-hd{display:flex;justify-content:space-between;align-items:center;gap:.5rem;margin-bottom:.9rem}
.ai-nm{font-weight:700;color:#0b2545;font-size:1rem}
.ai-ch{display:flex;gap:.3rem;flex-wrap:wrap}
.ai-c{font-size:.7rem;font-weight:700;border-radius:999px;padding:.12rem .5rem;white-space:nowrap}
.ai-idea{font-size:.8rem;color:#5b6b82;border-top:1px solid #eef2f7;padding-top:.45rem;margin-top:.2rem}
[class*="st-key-aigrp_"] [data-testid="stCheckbox"] label p{font-size:.88rem;line-height:1.4;color:#1f2f46}
.ai-done{display:flex;align-items:center;gap:.85rem;background:#fff;border:1px solid #e3e9f2;border-radius:12px;padding:.65rem .9rem;margin-bottom:.5rem}
.ai-tick{flex:none;width:34px;height:34px;border-radius:50%;background:linear-gradient(135deg,#34c27a,#1d9a5c);display:flex;align-items:center;justify-content:center;box-shadow:0 2px 6px rgba(29,154,92,.35)}
.ai-tick svg{width:18px;height:18px}
.ai-dt{flex:1;min-width:0}
.ai-dt .a{font-size:.9rem;color:#1f2f46;line-height:1.35}
.ai-dt .m{font-size:.76rem;color:#5b6b82;margin-top:.15rem}
.ai-dt .m b{color:#0b2545}
.ai-auto{flex:none;font-size:.7rem;font-weight:700;color:#1d6b3e;background:#e7f6ec;border-radius:999px;padding:.2rem .6rem;white-space:nowrap}
</style>"""


def due_badge(due, today=None):
    today = today or date.today()
    days = (due.date() - today).days
    if days < 0:
        return f':red-badge[{-days}d overdue]'
    if days == 0:
        return ':orange-badge[Due today]'
    if days == 1:
        return ':orange-badge[Due tomorrow]'
    if days <= 7:
        return f":blue-badge[{due.strftime('%a %d %b')}]"
    return f":gray-badge[{due.strftime('%d %b')}]"


def actions_view(st, q, table, accounts, owner, owner_name, can_edit, complete, complete_legacy):
    st.title('Action Items')
    names = dict(zip(accounts['ACCOUNT_ID'], accounts['ACCOUNT_NAME']))
    selected = st.multiselect('Filter by accounts', list(names), format_func=names.get, key='action_accounts', placeholder='All accounts')
    allowed = set(selected or names)
    actions = live_actions(q, table, owner_name)
    open_rows = [row for row in actions if row['ACCOUNT_ID'] in allowed and action_group(row) in ('send_notes', 'overdue', 'upcoming')]

    # older meeting-note next steps not yet tracked as commitments
    meetings = q(f"SELECT account_id, meeting_id, meeting_date, notes_rich FROM {table('MEETING')} WHERE notes_rich IS NOT NULL ORDER BY meeting_date DESC")
    seen = {(row['ACCOUNT_ID'], re.sub(r'\W+', ' ', label(row.get('RECOMMENDATION'))).strip().casefold()) for row in actions}
    legacy = {}
    for row in meetings.to_dict('records'):
        if row['ACCOUNT_ID'] not in allowed:
            continue
        for index, item in enumerate(as_object(row.get('NOTES_RICH')).get('my_next_steps', [])):
            if isinstance(item, dict) and (item.get('action_id') or item.get('done')):
                continue
            text = item.get('text', '') if isinstance(item, dict) else str(item)
            identity = (row['ACCOUNT_ID'], re.sub(r'\W+', ' ', text).strip().casefold())
            if not text or identity in seen:
                continue
            seen.add(identity)
            legacy.setdefault(row['ACCOUNT_ID'], []).append((row, index, text))

    payload = snapshot(st, q, table, accounts, owner)
    ideas = {}
    for item in recommendations(payload, actions):
        if item['account_id'] in allowed:
            ideas.setdefault(item['account_id'], []).append(item['text'])

    buckets = [action_bucket(row) for row in open_rows]
    overdue, notes, week = buckets.count('overdue'), buckets.count('notes'), buckets.count('week')
    total = len(open_rows) + sum(len(v) for v in legacy.values())
    by_account = {}
    for row in open_rows:
        by_account.setdefault(row['ACCOUNT_ID'], []).append(row)
    accounts_open = set(by_account) | set(legacy)

    st.markdown(PULSE_CSS + ACTIONS_CSS, unsafe_allow_html=True)
    tiles = [
        ('Open actions', total, f'across {len(accounts_open)} accounts', '#1f6feb'),
        ('Overdue', overdue, 'past due date', TIER_COLOUR['red']),
        ('Due in 7 days', week, 'coming up', TIER_COLOUR['amber']),
        ('Notes owed', notes, 'promised to customers', '#6b3fd1'),
        ('Accounts clear', len(allowed - accounts_open), f'of {len(allowed)} accounts', TIER_COLOUR['green']),
    ]
    st.markdown('<div class="pl-kpis">' + ''.join(
        f'<div class="pl-kpi" style="--c:{c}"><div class="k">{_h(k)}</div><div class="v">{_h(v)}</div>'
        f'<div class="s">{_h(s)}</div></div>' for k, v, s, c in tiles) + '</div>', unsafe_allow_html=True)

    if not accounts_open:
        st.success('Nothing open. You are all caught up.')

    far = pd.Timestamp.max
    def due_of(row):
        due = pd.to_datetime(row.get('DUE_DATE'), errors='coerce')
        return due if pd.notna(due) else far
    for rows in by_account.values():
        rows.sort(key=due_of)
    order = sorted(accounts_open, key=lambda aid: (
        -sum(action_bucket(r) == 'overdue' for r in by_account.get(aid, [])),
        min([due_of(r) for r in by_account.get(aid, [])] or [far]), names.get(aid, '')))

    grid = st.columns(2)
    for i, aid in enumerate(order):
        rows = by_account.get(aid, [])
        n_over = sum(action_bucket(r) == 'overdue' for r in rows)
        n_week = sum(action_bucket(r) == 'week' for r in rows)
        n_notes = sum(action_bucket(r) == 'notes' for r in rows)
        n_all = len(rows) + len(legacy.get(aid, []))
        chips = [(f'{n_over} overdue', '#fdecec', '#a61b1b') if n_over else None,
                 (f'{n_week} this week', '#fff4e0', '#8a5300') if n_week else None,
                 (f'{n_notes} note' + ('s' if n_notes > 1 else '') + ' owed', '#f1ebff', '#6b3fd1') if n_notes else None,
                 (f'{n_all} open', '#eef2f7', '#334a68')]
        chip_html = ''.join(f'<span class="ai-c" style="background:{b};color:{f}">{_h(t)}</span>' for t, b, f in filter(None, chips))
        with grid[i % 2].container(key=f'aigrp_{aid}'):
            st.markdown(f'<div class="ai-hd"><div class="ai-nm">{_h(names.get(aid, aid))}</div>'
                        f'<div class="ai-ch">{chip_html}</div></div>', unsafe_allow_html=True)
            for row in rows:
                due = pd.to_datetime(row.get('DUE_DATE'), errors='coerce')
                when = due_badge(due) if pd.notna(due) else ':gray-badge[' + (label(row.get('TIMING_TEXT')) or 'No date') + ']'
                tag = ' :violet-badge[Notes owed]' if action_group(row) == 'send_notes' else ''
                st.checkbox(f"{display_text(label(row.get('RECOMMENDATION')))}  \n{when}{tag}",
                            key=f"ai_commitment_{row['ACCOUNT_ID']}_{row['STEP_ID']}", disabled=not can_edit,
                            on_change=complete, args=(row['ACCOUNT_ID'], row['STEP_ID']),
                            help=display_text(label(row.get('RATIONALE'))) or None)
            for mrow, index, text in legacy.get(aid, []):
                st.checkbox(f"{display_text(text)}  \n:gray-badge[From meeting {mrow.get('MEETING_DATE')}]",
                            key=f"ai_{mrow['MEETING_ID']}_{index}", disabled=not can_edit,
                            on_change=complete_legacy, args=(mrow['MEETING_ID'], index))
            if ideas.get(aid):
                st.markdown(f'<div class="ai-idea">Suggested: {_h(ideas[aid][0])}</div>', unsafe_allow_html=True)

    with st.expander('Done in the last 30 days'):
        receipt = []
        for row in actions:
            status = action_group(row)
            if row['ACCOUNT_ID'] not in allowed or status not in ('done', 'cancelled'):
                continue
            updated = pd.to_datetime(row.get('UPDATED_AT'), errors='coerce', utc=True)
            if pd.isna(updated) or updated < pd.Timestamp.now(tz='UTC') - pd.Timedelta(days=30):
                continue
            signals = as_object(row.get('SOURCE_SIGNALS'))
            completion = signals.get('completion_evidence', [])
            if isinstance(completion, dict):
                completion = [completion]
            email_dates = [label(item.get('date')) for item in completion if isinstance(item, dict) and label(item.get('meeting_id')).startswith('email:')]
            # An email in generic evidence may be the original promise, not its delivery.
            if status == 'done' and not email_dates:
                continue
            if status == 'cancelled' and not signals.get('auto_discarded_on'):
                continue
            receipt.append((names.get(row['ACCOUNT_ID']), display_text(label(row.get('RECOMMENDATION'))),
                            ', '.join(email_dates) if status == 'done' else label(signals['auto_discarded_on'])))
        tick = ('<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3.2" stroke-linecap="round" '
                'stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>')
        if receipt:
            st.markdown(''.join(
                f'<div class="ai-done"><div class="ai-tick">{tick}</div><div class="ai-dt"><div class="a">{_h(act)}</div>'
                f'<div class="m"><b>{_h(acct)}</b> · {_h(when)}</div></div><div class="ai-auto">Auto-detected complete</div></div>'
                for acct, act, when in receipt), unsafe_allow_html=True)
        else:
            st.caption('Nothing in the last 30 days.')



SIGNAL_ORDER = ['New in window', 'Growing', 'Early exploration', 'Declining', 'No material change', 'Adjustment / validate']
SIGNAL_COLOUR = {'New in window': '#29B5E8', 'Growing': '#2E7D32', 'Early exploration': '#7E57C2',
                 'Declining': '#C62828', 'No material change': '#98A2B3', 'Adjustment / validate': '#F59E0B'}


def usage_people(rows):
    """Named users with their largest stated activity count across products; admin/service identities flagged."""
    people = {}
    for row in rows:
        text = (row.get('cells') or [''] * 5)[4]
        for email, count, rest in re.findall(r'([\w.+-]+@[\w.-]+)\s*\((\d+)([^)]*)\)', text):
            key = email.lower()
            name = ' '.join(p.capitalize() for p in re.split(r'[._+-]', key.split('@')[0]) if p)
            admin = 'admin' in rest.lower() or key.split('@')[0] in ('cloud', 'admin', 'svc', 'service')
            entry = people.setdefault(key, {'name': name, 'count': 0, 'products': [], 'admin': admin})
            entry['count'] = max(entry['count'], int(count))
            if _product(row) not in entry['products']:
                entry['products'].append(_product(row))
    return sorted(people.values(), key=lambda p: (p['admin'], -p['count']))


CT_CSS = """<style>
.ct-kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:.85rem;margin:.2rem 0 1.2rem}
.ct-two{display:grid;grid-template-columns:1.4fr 1fr;gap:.9rem;margin-bottom:.6rem}
.ct-card{background:#fff;border:1px solid #e3e9f2;border-radius:14px;padding:.95rem 1.05rem;box-shadow:0 1px 2px rgba(16,42,84,.04)}
.ct-card .h{font-size:.7rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--c,#5b6b82);margin-bottom:.6rem}
.ct-bar{height:12px;border-radius:12px;background:#eef2f7;overflow:hidden;margin:.5rem 0 .35rem}
.ct-bar i{display:block;height:100%;border-radius:12px;background:linear-gradient(90deg,#1f6feb,#4d96ff)}
.ct-row{display:flex;justify-content:space-between;gap:.6rem;font-size:.86rem;color:#1f2f46;padding:.4rem 0}
.ct-row+.ct-row{border-top:1px solid #f0f3f8}
.ct-row .m{color:#5b6b82}
.ct-row b{color:#0b2545}
.ct-grp{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:.85rem;margin-top:.8rem}
.ct-gc{background:#fff;border:1px solid #e3e9f2;border-top:3px solid var(--c);border-radius:14px;padding:.85rem 1rem}
.ct-gc .h{font-size:.7rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--c);margin-bottom:.4rem;display:flex;justify-content:space-between}
.ct-gi{font-size:.84rem;color:#1f2f46;line-height:1.4;padding:.4rem 0}
.ct-gi+.ct-gi{border-top:1px solid #f0f3f8}
.ct-gi .x{color:#5b6b82;font-size:.76rem}
.ct-ai{font-size:.64rem;font-weight:700;color:#6b3fd1;background:#f1ebff;border-radius:6px;padding:.05rem .35rem;margin-left:.3rem}
.ct-pp{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:.7rem}
.ct-pc{background:#fff;border:1px solid #e3e9f2;border-radius:12px;padding:.7rem .85rem}
.ct-pc .n{font-weight:700;color:#0b2545;font-size:.9rem}
.ct-pc .s{font-size:.76rem;color:#5b6b82;margin-top:.15rem}
@media (max-width:1100px){.ct-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.ct-two{grid-template-columns:1fr}}
</style>"""


def account_consumption_tab(st, alt, q, table, accounts, account, owner):
    aid = account['ACCOUNT_ID']
    rows = q(f"SELECT tracker_owner, run_id, started_at, status, payload FROM {table('INSIGHT_SNAPSHOT')} ORDER BY started_at DESC, run_id DESC LIMIT 20")
    payload, _ = select_snapshot(rows.to_dict('records'), owner, accounts['ACCOUNT_ID'].tolist())
    payload = live_data.overlay_payload(q, payload, accounts, owner) or {}
    health = next((r for r in payload.get('health', []) if r['account_id'] == aid), {})
    adoption = [r for r in payload.get('adoption', []) if r['account_id'] == aid and r.get('signal') not in (None, 'Unavailable')]
    con = q(f"SELECT as_of_date, last30, days31_60, days61_90 FROM {table('CONSUMPTION_METRIC')} "
            f"WHERE account_id='{aid}' AND as_of_date <= CURRENT_DATE() ORDER BY as_of_date")
    fresh = live_data.credits(q, [aid])
    con = live_data.with_today(con, fresh.iloc[0].to_dict() if not fresh.empty else None)
    if not health and con.empty and not adoption:
        st.info('No consumption data yet. It appears after the next refresh.')
        return
    latest = con.iloc[-1].to_dict() if not con.empty else {}
    values = health.get('values') or {}
    cells = health.get('cells') or [''] * 6
    status = health.get('status', 'Unavailable')
    st.markdown((PULSE_CSS + CT_CSS).replace('</style><style>', '\n'), unsafe_allow_html=True)

    rev, prior = values.get('revenue_30d'), values.get('revenue_prior_30d')
    used, total = values.get('contract_consumed'), values.get('contract_value')
    cap = acv_used_pct(values)
    end = pd.to_datetime(values.get('contract_end'), errors='coerce')
    days_left = (end.normalize() - pd.Timestamp.today().normalize()).days if pd.notna(end) else None
    amount = values.get('forecast_overage')
    ok = lambda v: v is not None and not pd.isna(v)

    # 1. Headline tiles
    chg = money_change(rev, prior) if ok(rev) and ok(prior) else ''
    if not ok(amount):
        fc_v, fc_s, fc_c = '—', 'no forecast yet', '#5b6b82'
    elif amount > 0:
        when = short_date(values.get('overage_date'))
        fc_v, fc_s, fc_c = f'Overage {money(amount)}', (f'from {when}' if when else 'predicted'), TIER_COLOUR['green']
    elif amount < 0:
        fc_v, fc_s, fc_c = f'Underuse {money(-amount)}', 'unused at contract end', TIER_COLOUR['red']
    else:
        fc_v, fc_s, fc_c = 'On target', 'at contract end', TIER_COLOUR['green']
    hcol = {'Attention': TIER_COLOUR['red'], 'Watch': TIER_COLOUR['amber'], 'Healthy': TIER_COLOUR['green']}.get(status, '#5b6b82')
    hp = values.get('healthy_pct')
    h_label, h_colour, h_sub = healthy_info(hp, used, values.get('healthy_target'))
    tiles = [
        ('Healthy consumption', h_label, h_sub, h_colour),
        ('Consumption (30d)', money(rev), f'{chg} vs prior 30d' if chg else '', '#1f6feb'),
        ('Consumed on contract', money(used), f'of {money(total)} ACV' if ok(total) else 'no ACV on record', '#0b2545'),
        ('Contract ends', short_date(end) or '—', (f'{days_left} days left' if days_left is not None and days_left >= 0 else 'ended') if days_left is not None else '', '#6b3fd1'),
        ('Forecast at end', fc_v, fc_s, fc_c),
        ('Consumption health', status, f'{cap:,.0f}% of ACV used' if cap is not None and not pd.isna(cap) else '', hcol),
    ]
    st.markdown('<div class="ct-kpis">' + ''.join(
        f'<div class="pl-kpi" style="--c:{c}"><div class="k">{_h(k)}</div><div class="v" style="font-size:1.55rem">{_h(v)}</div>'
        f'<div class="s">{_h(s)}</div></div>' for k, v, s, c in tiles) + '</div>', unsafe_allow_html=True)

    notes = [cell(c) for c in cells[4:6] if cell(c) and cell(c) not in ('N/A', 'Unavailable', 'None')
             and not re.match(r'(DROP|SPIKE|NEW_WAREHOUSE)\b', cell(c))]
    if notes:
        kind = 'red' if status == 'Attention' else 'amber' if status == 'Watch' else 'blue'
        st.markdown(''.join(f'<span class="pl-flag {kind}" style="display:block;margin-bottom:.35rem">● {_h(n)}</span>' for n in notes), unsafe_allow_html=True)

    # 2. Trend and contract pace
    st.markdown('<div style="height:.4rem"></div>', unsafe_allow_html=True)
    left, right = st.columns([1.4, 1])
    with left:
        windows = pd.DataFrame([
            {'Window': '61–90 days ago', 'Credits': latest.get('DAYS61_90'), 'order': 1},
            {'Window': '31–60 days ago', 'Credits': latest.get('DAYS31_60'), 'order': 2},
            {'Window': 'Last 30 days', 'Credits': latest.get('LAST30'), 'order': 3},
        ]).dropna(subset=['Credits']) if latest else pd.DataFrame()
        st.markdown(_section('Credits by 30-day window', '#1f6feb'), unsafe_allow_html=True)
        if not windows.empty:
            chart = alt.Chart(windows).mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, size=70).encode(
                x=alt.X('Window:N', sort=alt.SortField('order'), title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y('Credits:Q', title=None),
                color=alt.condition(alt.datum.order == 3, alt.value('#1f6feb'), alt.value('#c5d3e8')),
                tooltip=['Window', alt.Tooltip('Credits:Q', format=',.1f')]).properties(height=220)
            st.altair_chart(chart, use_container_width=True)
        else:
            st.caption('No credit history yet.')
    with right:
        st.markdown(_section('Contract pace', '#6b3fd1'), unsafe_allow_html=True)
        body = ''
        if cap is not None:
            body += (f'<div style="display:flex;justify-content:space-between;align-items:baseline"><span style="font-size:1.6rem;font-weight:800;color:#0b2545">{cap:,.0f}%</span>'
                     f'<span style="font-size:.78rem;color:#5b6b82">{_h(money(used))} of {_h(money(total))}</span></div>'
                     f'<div class="ct-bar"><i style="width:{min(cap, 100):.0f}%"></i></div>')
        target = values.get('healthy_target')
        if hp is not None and ok(target) and target > 0:
            fill = min(hp, 200) / 2
            body += (f'<div class="ct-row" style="border-top:0;padding-top:.7rem"><span class="m">Healthy consumption target</span>'
                     f'<b>{_h(money(target))}</b></div>'
                     f'<div class="ct-bar" style="position:relative"><i style="width:{fill:.0f}%;background:{h_colour}"></i>'
                     f'<span style="position:absolute;left:50%;top:-2px;bottom:-2px;width:2px;background:#0b2545"></span></div>'
                     f'<div class="ct-row" style="padding-top:0"><span class="m">{_h(money(used))} actual · target marker at 100%</span>'
                     f'<b style="color:{h_colour}">{hp:,.0f}% of target</b></div>')
        if ok(used) and ok(total) and days_left is not None and days_left > 0 and ok(rev):
            need = max(total - used, 0) / days_left
            pace = rev / 30
            body += (f'<div class="ct-row"><span class="m">Remaining to ACV</span><b>{_h(money(max(total - used, 0)))}</b></div>'
                     f'<div class="ct-row"><span class="m">Needed per day to land on ACV</span><b>{_h(money(need))}</b></div>'
                     f'<div class="ct-row"><span class="m">Current pace per day</span><b>{_h(money(pace))}</b></div>')
        through = short_date(values.get('data_through'))
        if through:
            body += f'<div class="ct-row"><span class="m">Data through</span><b>{_h(through)}</b></div>'
        st.markdown(f'<div class="ct-card">{body or "<div class=wp-empty>No contract data yet.</div>"}</div>', unsafe_allow_html=True)

    # 3. Product adoption
    if adoption:
        st.markdown(_section('Product adoption', '#6b3fd1', hint='30-day consumption $ by product'), unsafe_allow_html=True)
        frame = pd.DataFrame([{'Product': _product(r), 'Consumption $': r.get('usage_30d') or r.get('current') or 0,
                               'Signal': r['signal'], 'AI': '✦ AI' if _is_ai(r) else ''} for r in adoption]).sort_values('Consumption $', ascending=False)
        present = [s for s in SIGNAL_ORDER if s in set(frame['Signal'])]
        chart = alt.Chart(frame).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y('Product:N', sort='-x', title=None),
            x=alt.X('Consumption $:Q', title=None),
            color=alt.Color('Signal:N', scale=alt.Scale(domain=present, range=[SIGNAL_COLOUR[s] for s in present]),
                            legend=alt.Legend(orient='bottom', title=None)),
            tooltip=['Product', alt.Tooltip('Consumption $:Q', format='$,.2f'), 'Signal', 'AI']).properties(height=max(160, 30 * len(frame)))
        st.altair_chart(chart, use_container_width=True)

        def line(r):
            base, cur = r.get('baseline'), r.get('current')
            move = f'${base:,.2f} → ${cur:,.2f}' if base is not None and cur is not None else ''
            ai = '<span class="ct-ai">AI</span>' if _is_ai(r) else ''
            return f'<div class="ct-gi"><b>{_h(_product(r))}</b>{ai}' + (f'<div class="x">{_h(move)}</div>' if move else '') + '</div>'
        groups = [('New in window', 'New this month', '#1f6feb'), ('Growing', 'Growing', '#2e9e5b'),
                  ('Declining', 'Declining', '#d64545'), ('Early exploration', 'Early exploration', '#6b3fd1')]
        cards = ''
        for sig, title, colour in groups:
            items = sorted([r for r in adoption if r['signal'] == sig], key=lambda r: -(r.get('usage_30d') or 0))
            if items:
                cards += (f'<div class="ct-gc" style="--c:{colour}"><div class="h"><span>{title}</span><span>{len(items)}</span></div>'
                          + ''.join(line(r) for r in items) + '</div>')
        if cards:
            st.markdown(f'<div class="ct-grp">{cards}</div>', unsafe_allow_html=True)

    # 4. Who is driving usage
    people = usage_people(adoption)
    if people:
        st.markdown(_section('Who is driving usage', '#1f6feb', hint='Contact these users for feedback, champions and expansion'), unsafe_allow_html=True)
        st.markdown('<div class="ct-pp">' + ''.join(
            f'<div class="ct-pc"><div class="n">{_h(p["name"])}'
            + ('<span class="ct-ai" style="background:#eef2f7;color:#5b6b82">service/admin</span>' if p['admin'] else '')
            + f'</div><div class="s">{p["count"]:,} activity · {_h(", ".join(p["products"][:3]))}</div></div>' for p in people[:9]) + '</div>',
            unsafe_allow_html=True)


def fmt(value):
    d = pd.to_datetime(value, errors='coerce')
    return '—' if pd.isna(d) else d.strftime('%d %b %Y')


LIVE_WORDS = re.compile(r'\b(live|in use|implemented|ingested|loaded|operational|active|production)\b', re.I)
NOT_LIVE = re.compile(r'\b(planned|discuss|abandon|fail|not |paused|unverified|incomplete|proposed)', re.I)


def _live(status):
    text = str(status or '')
    return bool(LIVE_WORDS.search(text)) and not NOT_LIVE.search(text)


def journey_signals(q, table, accounts, account, owner, today=None):
    """Facts the Customer Journey checks are derived from (see enrichment.JOURNEY_CHECKS)."""
    aid = account['ACCOUNT_ID']
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    where = "WHERE account_id=?"
    one = accounts[accounts['ACCOUNT_ID'] == aid]  # live overlay for this account only, not the whole portfolio

    def overlay():
        rows = q(f"SELECT tracker_owner, run_id, started_at, status, payload FROM {table('INSIGHT_SNAPSHOT')} "
                 f"ORDER BY started_at DESC, run_id DESC LIMIT 20")
        payload, _ = select_snapshot(rows.to_dict('records'), owner, [aid])
        return live_data.overlay_payload(q, payload, one, owner) or {}

    # Every read below is independent: run them side by side (the live consumption reads take most of the time).
    jobs = {
        'meetings': lambda: q(f"SELECT meeting_date, attendees, notes_rich FROM {table('MEETING')} {where}", [aid]),
        'contacts': lambda: q(f"SELECT is_primary FROM {table('CONTACT')} {where}", [aid]),
        'cases': lambda: q(f"SELECT delivery_state, validation_state, go_live_date, handover FROM {table('USE_CASE')} {where}", [aid]),
        'sources': lambda: q(f"SELECT direction, status FROM {table('DATA_SOURCE')} {where}", [aid]),
        'layers': lambda: q(f"SELECT layer FROM {table('PIPELINE_LAYER')} {where}", [aid]),
        'arch': lambda: q(f"SELECT diagram_dot, diagram_stage_path FROM {table('ARCHITECTURE')} {where}", [aid]),
        'waf': lambda: q(f"SELECT run_date, pillar_security, pillar_reliability, pillar_performance, pillar_cost, pillar_ops, "
                         f"findings FROM {table('WAF_ASSESSMENT')} {where} ORDER BY run_date DESC LIMIT 1", [aid]),
        # saved daily by the refresh; the live trailing-credits view takes ~25s and only feeds the "consuming" check
        'saved_con': lambda: q(f"SELECT last30 FROM {table('CONSUMPTION_METRIC')} {where} AND as_of_date <= CURRENT_DATE() "
                               f"ORDER BY as_of_date DESC LIMIT 1", [aid]),
        'payload': overlay,
    }
    r = live_data.run_parallel(jobs)
    meetings = r['meetings']
    held = meetings[pd.to_datetime(meetings['MEETING_DATE'], errors='coerce') <= today] if not meetings.empty else meetings
    ae = str(account.get('OWNER_AE') or '').strip().lower()
    ae_dates = [pd.to_datetime(r['MEETING_DATE'], errors='coerce') for _, r in held.iterrows()
                if ae and ae in (str(r.get('ATTENDEES') or '') + str(r.get('NOTES_RICH') or '')).lower()]
    contacts, cases = r['contacts'], r['cases']
    state = cases['DELIVERY_STATE'].fillna('').str.lower() if not cases.empty else pd.Series(dtype=str)
    sources = r['sources']
    direction = sources['DIRECTION'].map(norm_direction).fillna('').str.lower() if not sources.empty else pd.Series(dtype=str)
    live = sources['STATUS'].map(_live) if not sources.empty else pd.Series(dtype=bool)
    layers = r['layers']
    names = ' '.join(layers['LAYER'].fillna('').str.lower()) if not layers.empty else ''
    arch, waf = r['arch'], r['waf']
    w = waf.iloc[0].to_dict() if not waf.empty else {}
    findings = w.get('FINDINGS')
    if isinstance(findings, str):
        try:
            findings = json.loads(findings)
        except ValueError:
            findings = {}
    telemetry = ((findings or {}).get('header') or {}).get('telemetry') if isinstance(findings, dict) else None
    pillars = [w.get(k) for k in ('PILLAR_SECURITY', 'PILLAR_RELIABILITY', 'PILLAR_PERFORMANCE', 'PILLAR_COST', 'PILLAR_OPS')]
    run = pd.to_datetime(w.get('RUN_DATE'), errors='coerce')
    con = r['saved_con']
    if con.empty or pd.isna(con.iloc[0]['LAST30']):
        fresh = live_data.credits(q, [aid])
        con = fresh[['LAST30']] if not fresh.empty else con
    payload = r['payload']
    adoption = [r for r in payload.get('adoption', []) if r.get('account_id') == aid and r.get('signal') not in (None, 'Unavailable')]
    health = next((r for r in payload.get('health', []) if r.get('account_id') == aid), {})
    coco = [r for r in adoption if 'cortex code' in _product(r).lower()]
    ai = [r for r in adoption if _is_ai(r)]
    kickoff = pd.to_datetime(account.get('KICKOFF_DATE'), errors='coerce')
    active = cases[state.isin(['current_build', 'live'])] if not cases.empty else cases
    lives = pd.to_datetime(cases.loc[state == 'live', 'GO_LIVE_DATE'], errors='coerce').dropna() if not cases.empty else []
    domains = {}
    for pillar in (findings or {}).get('pillars', []) if isinstance(findings, dict) else []:
        domains[str(pillar.get('pillar', '')).lower()] = pillar.get('rating')
        for row in pillar.get('rows') or []:
            domains[str(row.get('domain', '')).lower()] = row.get('rating')
    return {
        'today': today,
        'meetings_held': len(held),
        'kickoff_date': kickoff if pd.notna(kickoff) else None,
        'ae_after_live': bool(len(lives)) and any(d >= min(lives) for d in ae_dates if pd.notna(d)),
        'handover_complete': bool(len(active)) and active['HANDOVER'].map(lambda h: bool(as_object(h))).all(),
        'waf_domains': domains if w else None,
        'primary_contact': bool(not contacts.empty and contacts['IS_PRIMARY'].fillna(False).astype(bool).any()),
        'current_builds': int((state == 'current_build').sum()),
        'live_builds': int((state == 'live').sum()),
        'go_live_set': bool(not cases.empty and cases.loc[state.isin(['current_build', 'live']), 'GO_LIVE_DATE'].notna().any()),
        'future_cases': int((state == 'future_opportunity').sum()),
        'future_confirmed': int(((state == 'future_opportunity') & (cases['VALIDATION_STATE'] == 'customer_confirmed')).sum()) if not cases.empty else 0,
        'inbound_live': int((direction.str.contains('inbound|bidirectional|migration') & live).sum()) if not sources.empty else 0,
        'outbound_live': int((direction.str.contains('outbound|bidirectional') & live).sum()) if not sources.empty else 0,
        'pipeline_layers': len(layers),
        'medallion': all(re.search(p, names) for p in (r'bronze|raw|landing', r'silver|staging', r'gold|curated|reporting')),
        'has_diagram': bool(not arch.empty and (arch['DIAGRAM_DOT'].notna().any() or arch['DIAGRAM_STAGE_PATH'].notna().any())),
        'waf': telemetry if isinstance(telemetry, dict) else None,
        'waf_recent': bool(pd.notna(run) and (today - run.normalize()).days <= 30),
        'waf_pillars': sum('🔴' in str(p) for p in pillars) if w else None,
        'credits_30d': None if con.empty or pd.isna(con.iloc[0]['LAST30']) else float(con.iloc[0]['LAST30']),
        'capacity_tracked': (health.get('values') or {}).get('capacity_used_pct') is not None,
        'coco_used': bool(coco),
        'coco_users': len(usage_people(coco)) if coco else (0 if adoption else None),
        'ai_products': len(ai),
        'ai_growing': any(str(r.get('signal', '')).lower() in ('new', 'new in window', 'growing', 'up', 'expanding') for r in ai),
    }
