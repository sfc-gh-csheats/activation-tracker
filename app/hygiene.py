"""Salesforce Hygiene: a weekly copy-and-paste prompt for Raven with the week's Salesforce updates, plus a Friday reminder."""
from datetime import date, datetime, timedelta

import pandas as pd

WEEKS_SHOWN = 9  # current week + 8 prior weeks
SF = "https://snowforce.lightning.force.com/lightning/r"

PROMPT = """Salesforce Use Case hygiene, {start} – {end}. I'm {name} (SE, {ini}).

RULES
- Write my SE Comments lines now, no preview: add only missing lines (same date + initials = already there), newest first, never edit existing text. Format "dd/mm/yy {ini} - Comment".
- Pick the open Use Case on the account where I'm on the team (a suggested one is listed per account). If there's none, or more than one, skip it and say so in one line.
- Incomplete lines (ending "…"): write as pasted.
- Auto-fix without asking: Status (match stage), empty Next Steps (from my latest line).
- Flag only, one line each, don't propose: name format, stage vs evidence, passed or slipped dates, empty MEDDPICC/risk/implementer, missing Renewal/Growth Opp link, commercial content that belongs on the Opp, not updated within 7 days (Decision or Go-Live this or next quarter) or 30 days (others), me not on the account team.
- Don't flag changes a teammate's note says they'll make.
- Re-read before writing, read back after. Retry once on a clear error.

OUTPUT (nothing else)
1. Table: Account | UC | Lines added | Lines skipped | Auto-fixes | Result | Link
2. Flags: max 1 line per UC
3. Questions: only true blockers, numbered
"go N" = write flag N. Anything else = question only.

ACCOUNTS"""


def today_local():
    """Today in the viewer's timezone (falls back to the server clock)."""
    try:
        import streamlit as st
        from zoneinfo import ZoneInfo
        tz = st.context.timezone
        if tz:
            return datetime.now(ZoneInfo(tz)).date()
    except Exception:
        pass
    return date.today()


def week_end_for(day):
    """Weeks run Saturday to Friday so the Friday reminder covers the whole week."""
    return day + timedelta(days=(4 - day.weekday()) % 7)


def initials(name):
    return "".join(w[0] for w in str(name or "").split()[:2]).upper() or "SE"


def _d(value):
    d = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(d) else d.date()


def _dmy(d):
    return d.strftime("%d/%m/%y")


def _one_line(text, limit=320):
    s = " ".join(str(text or "").split())
    return s if len(s) <= limit else s[:limit - 1].rsplit(" ", 1)[0] + "…"


def load(q, table, since):
    meetings = q(f"SELECT account_id, meeting_id, meeting_date, title, short_summary, notes_summary "
                 f"FROM {table('MEETING')} WHERE meeting_date >= ? AND meeting_date <= CURRENT_DATE() "
                 f"ORDER BY meeting_date DESC", params=[since.isoformat()])
    cases = q(f"SELECT account_id, use_case_id, use_case_name, delivery_state, eacv, short_description, description, "
              f"first_identified_on FROM {table('USE_CASE')} WHERE first_identified_on >= ?", params=[since.isoformat()])
    first = q(f"SELECT account_id, MIN(meeting_date) AS first_meeting FROM {table('MEETING')} "
              f"WHERE meeting_id NOT LIKE 'email:%' GROUP BY 1")
    return meetings, cases, first


def week_updates(accounts, meetings, cases, first, start, end):
    """Per account: meeting lines, new use cases, and whether the account is new to the list this week."""
    names = dict(zip(accounts["ACCOUNT_ID"], accounts["ACCOUNT_NAME"]))
    first_by = dict(zip(first["ACCOUNT_ID"], first["FIRST_MEETING"].map(_d))) if not first.empty else {}
    out = {}

    def slot(aid):
        return out.setdefault(aid, {"meetings": [], "emails": [], "cases": [], "new": False})

    for r in meetings.to_dict("records") if not meetings.empty else []:
        d = _d(r["MEETING_DATE"])
        if r["ACCOUNT_ID"] not in names or not d or not (start <= d <= end):
            continue
        text = _one_line(r.get("SHORT_SUMMARY") or r.get("NOTES_SUMMARY") or r.get("TITLE"), limit=10**6)
        if not text:
            continue
        kind = "emails" if str(r["MEETING_ID"]).startswith("email:") else "meetings"
        slot(r["ACCOUNT_ID"])[kind].append((d, str(r.get("TITLE") or "").strip(), text))
    for r in cases.to_dict("records") if not cases.empty else []:
        d = _d(r["FIRST_IDENTIFIED_ON"])
        if r["ACCOUNT_ID"] in names and d and start <= d <= end:
            slot(r["ACCOUNT_ID"])["cases"].append((d, r))
    for a in accounts.to_dict("records"):
        began = _d(a.get("KICKOFF_DATE")) or first_by.get(a["ACCOUNT_ID"])
        if began and start <= began <= end:
            slot(a["ACCOUNT_ID"])["new"] = True
    return {aid: v for aid, v in out.items() if v["meetings"] or v["emails"] or v["cases"] or v["new"]}


def build_items(updates, accounts, resolve_sf, ini):
    """One entry per account: header lines (account, suggested UC) and the editable items the prompt asks Raven to apply."""
    names = dict(zip(accounts["ACCOUNT_ID"], accounts["ACCOUNT_NAME"]))
    out = []
    for aid in sorted(updates, key=lambda a: str(names.get(a) or "").lower()):
        u = updates[aid]
        sf = resolve_sf(aid)
        items = []
        if u["new"]:
            items.append(dict(kind="account", tag="New account", prefix="",
                              text="New on my list this week: check I'm on the account team."))
        for d, c in sorted(u["cases"], key=lambda x: x[0], reverse=True):
            acv = pd.to_numeric(c.get("EACV"), errors="coerce")
            items.append(dict(kind="case", tag=f"New use case · {_dmy(d)}", prefix=f"New use case found {_dmy(d)}: ",
                              text=f"{c.get('USE_CASE_NAME')}" + (f", est. ACV ${acv:,.0f}" if pd.notna(acv) and acv else "")
                              + ". Flag if there's no Use Case record for it."))
        for d, _, text in sorted(u["meetings"] + u["emails"], key=lambda x: x[0], reverse=True):
            items.append(dict(kind="comment", tag=_dmy(d), prefix=f"{_dmy(d)} {ini} - ", text=text))
        out.append(dict(aid=aid, name=names.get(aid, aid), sf=sf, items=items))
    return out


def text_from_items(head, accts, edits=None):
    """The Raven prompt. edits maps (aid, i) -> (include, text); missing keys keep the generated text."""
    edits = edits or {}
    parts = [head]
    for acc in accts:
        lines = []
        for i, it in enumerate(acc["items"]):
            keep, text = edits.get((acc["aid"], i), (True, it["text"]))
            text = " ".join(str(text or "").split())
            if keep and text:
                lines.append(f"- {it['prefix']}{text}")
        if not lines:
            continue
        block = [f"\n### {acc['name']} – {SF}/Account/{acc['aid']}/view"]
        if acc["sf"] is not None:
            sf = acc["sf"]
            block.append(f"- Suggested UC: {sf.get('USE_CASE_NUMBER')} {sf.get('USE_CASE_NAME')} – "
                         f"{SF}/Use_Case__c/{sf.get('USE_CASE_ID')}/view")
        parts.append("\n".join(block + lines))
    if len(parts) == 1:
        return head + "\nNo new meetings, use cases or accounts in the tracker this week."
    return "\n".join(parts)


def build_text(updates, accounts, resolve_sf, name, email, start, end):
    ini = initials(name)
    head = PROMPT.format(name=name, ini=ini, start=_dmy(start), end=_dmy(end))
    return text_from_items(head, build_items(updates, accounts, resolve_sf, ini))


REVIEW_CSS = """<style>
.hy-strip{display:flex;flex-wrap:wrap;gap:.45rem;margin:.1rem 0 1rem}
.hy-chip{display:inline-flex;align-items:center;gap:.4rem;font-size:.8rem;font-weight:600;border-radius:999px;padding:.28rem .75rem;
 background:#fff;border:1px solid #E3EEF5;color:#334A68}
.hy-chip b{font-size:.95rem;color:var(--c)}
.hy-step{display:flex;align-items:center;gap:.6rem;margin:1.1rem 0 .55rem;font-weight:700;color:#0B2545;font-size:1rem}
.hy-step .n{width:26px;height:26px;border-radius:50%;background:#11567F;color:#fff;display:flex;align-items:center;justify-content:center;font-size:.8rem}
.hy-step .h{font-weight:500;color:#6B7F92;font-size:.85rem}
[class*="st-key-hyacct_"]{background:#fff;border:1px solid #E3EEF5;border-radius:16px;padding:.9rem 1.05rem .55rem!important;
 box-shadow:0 1px 2px rgba(16,42,84,.04);margin-bottom:.5rem}
.hy-ah{display:flex;justify-content:space-between;align-items:center;gap:.8rem;flex-wrap:wrap;margin-bottom:.35rem}
.hy-an{font-weight:800;color:#0B2545;font-size:1.05rem}
.hy-links{display:flex;gap:.4rem;flex-wrap:wrap}
.hy-l{font-size:.74rem;font-weight:600;color:#0F3F8C!important;text-decoration:none!important;border:1px solid #CFE0FB;border-radius:999px;
 padding:.18rem .6rem;background:#fff}
.hy-l:hover{background:#F3F8FF}
.hy-l.none{color:#8A5300!important;border-color:#F0B35A;background:#FFF6E8}
.hy-tag{display:inline-block;font-size:.7rem;font-weight:700;border-radius:8px;padding:.22rem .5rem;white-space:nowrap;margin-top:.55rem}
.hy-tag.comment{background:#EAF2FF;color:#0F3F8C}.hy-tag.case{background:#E7F6EC;color:#1D6B3E}.hy-tag.account{background:#F1EBFF;color:#6B3FD1}
.hy-off textarea{opacity:.45;text-decoration:line-through}
.hy-empty{background:#fff;border:1px dashed #CFE3F0;border-radius:16px;padding:1.2rem;color:#6B7F92;text-align:center}
</style>"""


def render_review(st, accts, key):
    """Editable list of every change the prompt will ask Raven to make. Returns the edits for text_from_items."""
    st.markdown(REVIEW_CSS, unsafe_allow_html=True)
    n_c = sum(it["kind"] == "comment" for a in accts for it in a["items"])
    n_u = sum(it["kind"] == "case" for a in accts for it in a["items"])
    n_a = sum(it["kind"] == "account" for a in accts for it in a["items"])
    st.markdown('<div class="hy-strip">' + "".join(
        f'<span class="hy-chip" style="--c:{c}"><b>{v}</b>{k}</span>' for k, v, c in (
            ("accounts", len(accts), "#1F6FEB"), ("SE comment lines", n_c, "#0B2545"),
            ("new use cases to check", n_u, "#2E9E5B"), ("new accounts", n_a, "#6B3FD1"))) + "</div>",
        unsafe_allow_html=True)
    st.markdown('<div class="hy-step"><span class="n">1</span>Review this week\'s updates'
                '<span class="h">· edit any line, or untick it to leave it out</span></div>', unsafe_allow_html=True)
    edits = {}
    if not accts:
        st.markdown('<div class="hy-empty">Nothing to update in Salesforce this week.</div>', unsafe_allow_html=True)
        return edits
    for acc in accts:
        with st.container(key=f"hyacct_{key}_{acc['aid']}"):
            sf = acc["sf"]
            links = f'<a class="hy-l" href="{SF}/Account/{acc["aid"]}/view" target="_blank">Account ↗</a>'
            links += (f'<a class="hy-l" href="{SF}/Use_Case__c/{sf.get("USE_CASE_ID")}/view" target="_blank">'
                      f'{_esc(sf.get("USE_CASE_NUMBER"))} ↗</a>' if sf is not None
                      else '<span class="hy-l none">No suggested use case</span>')
            st.markdown(f'<div class="hy-ah"><span class="hy-an">{_esc(acc["name"])}</span>'
                        f'<span class="hy-links">{links}</span></div>', unsafe_allow_html=True)
            for i, it in enumerate(acc["items"]):
                k = f"hy_{key}_{acc['aid']}_{i}"
                c0, c1, c2 = st.columns([0.35, 1.25, 7], vertical_alignment="top")
                keep = c0.checkbox("Include", value=True, key=f"{k}_on", label_visibility="collapsed")
                c1.markdown(f'<span class="hy-tag {it["kind"]}">{_esc(it["tag"])}</span>', unsafe_allow_html=True)
                with c2.container(key=f"{k}_box"):
                    text = st.text_area("Line", value=it["text"], key=f"{k}_txt", label_visibility="collapsed",
                                        height="content", disabled=not keep)
                edits[(acc["aid"], i)] = (keep, text)
    return edits


def _esc(v):
    import html
    return html.escape(str(v if v is not None else ""))


CSS = """<style>
.hy-sub{color:#5b6b82;font-size:.92rem;margin:-.2rem 0 1rem}
.hy-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.85rem;margin:.2rem 0 1rem}
.hy-k{background:#fff;border:1px solid #e3e9f2;border-left:4px solid var(--c);border-radius:14px;padding:.75rem .95rem}
.hy-k .k{font-size:.68rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:#5b6b82}
.hy-k .v{font-size:1.5rem;font-weight:800;color:#0b2545;margin-top:.15rem}
.hy-wk{font-weight:700;color:#0b2545;font-size:1.05rem;margin:.4rem 0 .5rem}
.hy-copy{display:flex;align-items:center;gap:.7rem;background:linear-gradient(135deg,#e8f3ff,#f3f9ff);
  border:1.5px solid #29B5E8;border-radius:12px;padding:.7rem 1rem;margin:.2rem 0 .6rem;color:#0b2545;font-size:.95rem}
.hy-copy .ic{flex:none;width:30px;height:30px;border-radius:8px;background:#11567F;color:#fff;display:flex;
  align-items:center;justify-content:center;font-size:1rem}
.hy-copy b{color:#11567F}
[data-testid="stCode"] [data-testid="stCodeCopyButton"],[data-testid="stCode"] button{opacity:1!important;visibility:visible!important;
  background:#11567F!important;color:#fff!important;border-radius:8px!important;width:2.3rem!important;height:2.3rem!important;
  box-shadow:0 2px 8px rgba(17,86,127,.35)!important}
[data-testid="stCode"] [data-testid="stCodeCopyButton"] svg,[data-testid="stCode"] button svg{color:#fff!important;fill:none}
</style>"""


def render(st, q, table, accounts, owner_name, email, resolve_sf):
    st.title("Salesforce Hygiene")
    st.markdown(CSS, unsafe_allow_html=True)
    st.info("**What's included:** Gong calls, Gong-synced emails, and meetings you add in the app with "
            "**＋ Add meeting**.\n\n"
            "**What's not:** anything else, such as unrecorded calls, in-person meetings, Slack or phone conversations. "
            "Add those with **＋ Add meeting** first so they show up here, or update Salesforce yourself.",
            icon="ℹ️")
    end = week_end_for(today_local())
    oldest = end - timedelta(days=7 * WEEKS_SHOWN - 1)
    meetings, cases, first = load(q, table, oldest)
    for i in range(WEEKS_SHOWN):
        w_end = end - timedelta(days=7 * i)
        w_start = w_end - timedelta(days=6)
        upd = week_updates(accounts, meetings, cases, first, w_start, w_end)
        text = build_text(upd, accounts, resolve_sf, owner_name, email, w_start, w_end)
        n_lines = sum(len(u["meetings"]) + len(u["emails"]) for u in upd.values())
        n_cases = sum(len(u["cases"]) for u in upd.values())
        n_new = sum(u["new"] for u in upd.values())
        label = f"{_dmy(w_start)} – {_dmy(w_end)}"
        if i == 0:
            st.markdown(f'<div class="hy-wk">This week · {label}</div>', unsafe_allow_html=True)
            ini = initials(owner_name)
            accts = build_items(upd, accounts, resolve_sf, ini)
            edits = render_review(st, accts, w_end.isoformat())
            text = text_from_items(PROMPT.format(name=owner_name, ini=ini, start=_dmy(w_start), end=_dmy(w_end)),
                                   accts, edits)
            st.markdown('<div class="hy-step"><span class="n">2</span>Copy the prompt into Raven'
                        '<span class="h">· it already includes your edits</span></div>', unsafe_allow_html=True)
            st.markdown('<div class="hy-copy"><span class="ic">⧉</span><span><b>Copy the whole prompt and paste it into Raven.</b></span></div>',
                        unsafe_allow_html=True)
            st.code(text, language=None, wrap_lines=True)
            if WEEKS_SHOWN > 1:
                st.markdown('<div class="hy-wk" style="margin-top:1.2rem">Previous weeks</div>', unsafe_allow_html=True)
        else:
            summary = (f"{len(upd)} accounts · {n_lines} comment lines · {n_cases} new use cases"
                       if upd else "no updates")
            with st.expander(f"{label} · {summary}"):
                st.code(text, language=None, wrap_lines=True)
    st.caption("New accounts are those whose activation start (or first tracked meeting) falls in the week. "
               "Comment lines come from tracker meeting and email summaries.")


# ---------------------------------------------------------------------------------------------- reminder
def _dismissed(session, base_table, viewer, week_end):
    """Uncached read, so a dismissal is seen immediately in every tab and session."""
    try:
        rows = session.sql(f"SELECT 1 FROM {base_table('HYGIENE_REMINDER')} WHERE viewer = ? AND week_end = ? LIMIT 1",
                           params=[viewer, week_end.isoformat()]).collect()
    except Exception:
        return True  # never nag when the check itself fails
    return bool(rows)


def friday_reminder(st, q, session, base_table, viewer, open_page):
    """On Fridays, pop up once until this viewer dismisses it; it then stays gone until next Friday."""
    day = today_local()
    if day.weekday() != 4 or not viewer or st.session_state.get("_hygiene_dismissed") == day.isoformat():
        return
    if st.session_state.get("_hygiene_popped") == day.isoformat():
        return  # already shown this session; don't re-query on every rerun
    if _dismissed(session, base_table, viewer, day):
        st.session_state["_hygiene_popped"] = day.isoformat()
        return

    def dismiss():
        session.sql(f"INSERT INTO {base_table('HYGIENE_REMINDER')} (viewer, week_end) SELECT ?, ?::DATE",
                    params=[viewer, day.isoformat()]).collect()
        st.session_state["_hygiene_dismissed"] = day.isoformat()

    @st.dialog("Salesforce hygiene reminder")
    def _pop():
        st.markdown("It's Friday. Do your weekly **Salesforce hygiene via Raven**: open Salesforce Hygiene, copy "
                    "this week's prompt and paste it into Raven.")
        c1, c2 = st.columns(2)
        if c1.button("Open Salesforce Hygiene", type="primary", use_container_width=True, key="hyg_open"):
            dismiss()
            open_page()
            st.rerun()
        if c2.button("Dismiss", use_container_width=True, key="hyg_dismiss"):
            dismiss()
            st.rerun()

    if st.session_state.get("_hygiene_popped") != day.isoformat():
        st.session_state["_hygiene_popped"] = day.isoformat()
        _pop()
