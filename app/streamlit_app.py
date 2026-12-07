import streamlit as st
import i18n
import live_data
import live_cache
import hygiene
import pandas as pd
from datetime import date
import json
import re
import altair as alt
from weekly_pulse import render_weekly_pulse, WP_CSS
from tracker_views import engagement_label, portfolio_insights, consumption_view, actions_view, account_consumption_tab, journey_signals, _h, _section, money, PULSE_CSS, CONS_CSS, TIER_COLOUR
from enrichment import (
    norm_direction, norm_status,
    SOURCE_SECTIONS, as_object,
    group_use_cases, short_description, text, display_text,
    derive_checks, NOT_DELIVERED, summarize_step,
)

st.set_page_config(page_title="Activation Tracker", page_icon="📈", layout="wide")
GLOBAL_CSS = """<style>
[data-testid="stHeaderActionElements"]{display:none!important}
[data-testid="stAppViewContainer"]{background:linear-gradient(180deg,#F3F8FC 0,#FFFFFF 520px)}
[data-testid="stMainBlockContainer"]{padding-top:2.4rem;padding-bottom:4rem;max-width:1440px}
[data-testid="stMain"] h1{color:#0B3C5D!important;font-weight:700!important;letter-spacing:-.02em!important}
[data-testid="stMain"] [data-testid="stHeadingWithActionElements"] h1:after{content:"";display:block;width:56px;height:4px;border-radius:4px;
 margin-top:.7rem;background:linear-gradient(90deg,#29B5E8,#11567F)}
[data-testid="stMain"] h2,[data-testid="stMain"] h3{color:#0B3C5D!important;letter-spacing:-.01em}
[data-testid="stMain"] h4{color:#11567F!important}
[data-testid="stMain"] h5{color:#0B3C5D!important;font-weight:700!important;font-size:1.02rem!important;letter-spacing:.01em;padding-top:.5rem!important}
[data-testid="stMain"] [data-testid="stCaptionContainer"]{color:#6B7F92!important}
[data-testid="stMain"] hr{border-color:#E3EEF5!important;margin:1.6rem 0!important}
[data-testid="stMain"] [data-testid="stBaseButton-secondary"]{border:1px solid #D6EAF5;background:#fff;color:#11567F;font-weight:600;border-radius:10px;
 box-shadow:0 1px 2px rgba(11,60,93,.06);transition:all .15s}
[data-testid="stMain"] [data-testid="stBaseButton-secondary"]:hover{border-color:#29B5E8;background:#F2F9FD;color:#0B3C5D;transform:translateY(-1px)}
[data-testid="stMain"] [data-testid="stBaseButton-primary"]{background:linear-gradient(135deg,#11567F,#29B5E8);border:none;color:#fff;font-weight:700;
 border-radius:10px;box-shadow:0 8px 18px -10px rgba(17,86,127,.7)}
[data-testid="stMain"] [data-testid="stBaseButton-primary"]:hover{filter:brightness(1.06);transform:translateY(-1px)}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#0B3C5D 0%,#11567F 100%)!important}
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]{background:transparent;border:1px solid transparent;color:rgba(255,255,255,.88);
 justify-content:flex-start;text-align:left;font-weight:500;border-radius:10px;transition:background .15s}
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover{background:rgba(255,255,255,.09);border-color:rgba(255,255,255,.14);color:#fff}
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"]{background:rgba(41,181,232,.22);border:1px solid rgba(41,181,232,.55);color:#fff;
 font-weight:700;justify-content:flex-start;text-align:left;border-radius:10px;box-shadow:inset 3px 0 0 #29B5E8}
[data-testid="stSidebar"] .st-key-nav_home [data-testid="stBaseButton-secondary"],[data-testid="stSidebar"] .st-key-add_acc_btn_sidebar [data-testid="stBaseButton-secondary"],[data-testid="stSidebar"] .st-key-add_mtg_btn_sidebar [data-testid="stBaseButton-secondary"]{
 justify-content:center;border:1px solid rgba(255,255,255,.28);background:rgba(255,255,255,.06);font-weight:600}
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] > div,[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] > div{width:100%;justify-content:flex-start}
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] p,[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] p{text-align:left;width:100%}
[data-testid="stSidebar"] .st-key-nav_home p,[data-testid="stSidebar"] .st-key-add_acc_btn_sidebar p,[data-testid="stSidebar"] .st-key-add_mtg_btn_sidebar p{text-align:center}
[data-testid="stSidebar"] .st-key-nav_home button > div,[data-testid="stSidebar"] .st-key-add_acc_btn_sidebar button > div,[data-testid="stSidebar"] .st-key-add_mtg_btn_sidebar button > div{justify-content:center}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] strong{font-size:.72rem;letter-spacing:.16em;text-transform:uppercase;color:#9FE0FF}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"]{color:rgba(255,255,255,.62)!important;font-size:.72rem;letter-spacing:.06em}
[data-testid="stMain"] [data-testid="stExpander"]{border:1px solid #D6EAF5!important;border-radius:14px!important;background:#fff;
 box-shadow:0 8px 22px -20px rgba(11,60,93,.5);overflow:hidden}
[data-testid="stMain"] [data-testid="stExpander"] summary{font-weight:600;color:#0B3C5D}
[data-testid="stMain"] [data-testid="stExpander"] summary:hover{background:#F2F9FD}
[data-testid="stMain"] [role=tablist]{gap:.3rem!important;background:#EEF5FA;padding:.35rem!important;border-radius:14px;border:none!important;width:fit-content;max-width:100%}
[data-testid="stMain"] [role=tab]{border-radius:10px!important;padding:.4rem .62rem!important;font-weight:600;color:#47647A!important;white-space:nowrap}
[data-testid="stMain"] [role=tab] p{font-size:.84rem!important;letter-spacing:-.005em}
[data-testid="stMain"] h1 .stMarkdownBadge{float:right;margin-top:.45rem;font-size:.95rem!important;font-weight:700!important;padding:.28rem .8rem!important;border-radius:999px!important;vertical-align:middle;letter-spacing:0}
@media (max-width:1500px){[data-testid="stMain"] [role=tablist]{flex-wrap:wrap!important;overflow:visible!important;row-gap:.2rem!important}[data-testid="stMain"] [data-testid=stTabsScrollLeft],[data-testid="stMain"] [data-testid=stTabsScrollRight]{display:none!important}}
[data-testid="stMain"] [role=tab][aria-selected=true]{background:#fff!important;color:#0B3C5D!important;box-shadow:0 2px 10px rgba(11,60,93,.18)}
[data-testid="stMain"] [role=tablist]>:not([role=tab]){display:none!important}
[data-testid="stMain"] [data-testid="stDataFrame"]{border-radius:14px;overflow:hidden;border:1px solid #D6EAF5;box-shadow:0 10px 26px -24px rgba(11,60,93,.6)}
[data-testid="stMain"] [data-testid="stMetricLabel"],[data-testid="stMain"] [data-testid="stMetricLabel"] *{white-space:normal!important;overflow:visible!important;text-overflow:clip!important}
[data-testid="stMain"] [data-testid="stMetricLabel"] p{font-size:.72rem!important;letter-spacing:.12em;text-transform:uppercase;font-weight:700;color:#6B7F92!important}
[data-testid="stMain"] [data-testid="stMetricValue"]{color:#0B3C5D!important;font-weight:700}
[data-testid="stMain"] [data-testid="stMetricValue"],[data-testid="stMain"] [data-testid="stMetricValue"] *{font-size:clamp(1.3rem,2vw,1.85rem)!important;white-space:normal!important;overflow-wrap:break-word;text-overflow:clip!important;overflow:hidden!important;line-height:1.2!important;height:auto!important}
[data-testid="stMain"] [data-testid="stAlert"]{border-radius:12px}
[data-testid="stMain"] [data-testid="stProgress"] div[role=progressbar]>div>div{background:linear-gradient(90deg,#29B5E8,#11567F)!important}
</style>"""
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

session = st.connection("snowflake").session()

# Viewer's own identity (created first: its token is short-lived). The app's service role sees no rows
# in most SALES.RAVEN views and has no access to SNOW_CERTIFIED credits, so those reads run as the viewer.
# Never falls back to the service identity.
from sar_streamlit import is_deployed  # noqa: E402
_CALLERS = "snowflake-restricted-callers-rights" if is_deployed() else "snowflake"


def cq(sql: str, params=None, cache=True) -> pd.DataFrame:
    """Read a protected source (SALES.RAVEN / SNOW_CERTIFIED) as the signed-in viewer.
    Served from AT_LIVE_CACHE when this query already ran today (see live_cache.py); cache=False for searches."""
    if cache:
        try:
            hit = _LC.get(sql, params)
        except Exception:
            hit = None
        if hit is not None:
            return hit
    df, ok = _cq_live(sql, params)
    if cache and ok:  # a failed read is never stored
        try:
            _LC.put(sql, params, df)
        except Exception:
            pass
    return df


def _cq_live(sql, params):
    try:
        # Resolve the caller's-rights connection per call: it belongs to this viewer's session, and
        # live_data / weekly_pulse are shared modules, so a stored connection would leak across browser tabs.
        return st.connection(_CALLERS).query(sql, params=params, ttl=1800), True  # sources refresh daily
    except Exception as e:
        st.warning(f"Query issue: {e}")
        return pd.DataFrame(), False


live_data.PROTECTED_READ = cq


def _detect_signed_in_user() -> str:
    """Snowflake login of the person viewing the app, used only to pre-fill the name picker (never for data)."""
    try:
        from sar_streamlit import is_deployed
        conn = st.connection("snowflake-restricted-callers-rights" if is_deployed() else "snowflake")
        row = conn.query("SELECT CURRENT_USER() AS U", ttl=0)
        return str(row.iloc[0, 0]).upper() if not row.empty else ""
    except Exception:
        return ""


if "_detected_user" not in st.session_state:
    st.session_state["_detected_user"] = _detect_signed_in_user()
DB = "TEMP"
SCHEMA = "CSHEATS_SALES_MONITORING"
TABLE_PREFIX = "AT_"
DAILY_SKILL = "activation-tracker-team-v2"

# The portfolio owner currently being viewed (a Snowflake login from AT_TRACKER_USER) and whether the
# viewer is that owner. Set by the landing-page / sidebar picker before any portfolio query runs.
OWNER = None
CAN_EDIT = True
_OWNER_RE = re.compile(r"^[A-Z0-9_.$@-]+$")

# The ACE engagement clock (sidebar buckets) is 90 days; the refresh skills keep advancing journey,
# architecture, roadmap and pipeline for any account whose engagement started within this many days.
REFRESH_WINDOW_DAYS = 365

STAGES = ["Kickoff", "Foundations", "Use-Case Build", "Go-Live", "Adoption/Expansion"]
STAGE_DEFS = {
    "Kickoff": "Pre-activation and the initial kickoff meeting.",
    "Foundations": "Ready phase of the build: security set up, no data ingested yet.",
    "Use-Case Build": "Run phase of the build: ingestion, data and workloads.",
    "Go-Live": "Refine phase of the build: use case essentially built; rolling out to test users.",
    "Adoption/Expansion": "Live in production and rolled out across the company.",
}
from tracker_views import STAGE_LABEL  # noqa: E402  display names only; stored stage values stay unchanged


def health_icon(pct):
    """Dot next to each account = healthy-consumption pace: green 100%+, orange 75-99%, red below 75%, white = no target."""
    band = live_data.healthy_band(None if pct is None or pd.isna(pct) else float(pct))
    return {"green": "🟢", "amber": "🟠", "red": "🔴"}.get(band, "⚪")


@st.cache_data(ttl=300)
def q(sql: str, params=None) -> pd.DataFrame:
    try:
        return session.sql(sql, params=params).to_pandas()
    except Exception as e:  # table may be empty / not yet populated
        st.warning(f"Query issue: {e}")
        return pd.DataFrame()


def base_table(name: str) -> str:
    """Fully qualified physical table. Use only for writes, which must filter on TRACKER_OWNER."""
    return f"{DB}.{SCHEMA}.{TABLE_PREFIX}{name}"


def table(name: str) -> str:
    """Owner-scoped read source: every portfolio query only ever sees the selected owner's rows."""
    if not OWNER or not _OWNER_RE.match(OWNER):
        raise RuntimeError("No valid tracker owner selected")
    return f"(SELECT * FROM {base_table(name)} WHERE TRACKER_OWNER = '{OWNER}')"


i18n.install(session, base_table)
live_cache.TABLE = base_table("LIVE_CACHE")
live_cache.WRITE_SESSION = session


@st.cache_data(ttl=300, show_spinner=False)
def _lc_index(owner):
    """Every stored live result for one tracker that is still fresh, in one read: {cache_key: (refreshed_at, json)}."""
    try:
        rows = session.sql(
            f"SELECT cache_key, refreshed_at, result::STRING AS r FROM {base_table('LIVE_CACHE')} "
            f"WHERE tracker_owner = ? AND refreshed_at > DATEADD(hour, -{live_cache.MAX_AGE_HOURS}, CURRENT_TIMESTAMP())",
            params=[owner]).collect()
    except Exception:
        return {}
    return {r["CACHE_KEY"]: (r["REFRESHED_AT"], r["R"]) for r in rows}


@st.cache_data(ttl=86400, max_entries=3000, show_spinner=False)
def _lc_frame(key, refreshed_at, _payload):
    return live_cache.decode(_payload)


_LC = live_cache.Cache(st, _lc_index, _lc_frame)
st.session_state.pop("_lc_asof", None)  # oldest stored result used on this run only
live_data.SNAPSHOT_TABLE = base_table("INSIGHT_SNAPSHOT")
live_data.SAVED_HEALTHY_TABLE = base_table("HEALTHY_CONSUMPTION")
i18n.init_state()


def viewer_login() -> str:
    """Snowflake username of the person viewing the app (not the app owner)."""
    if st.session_state.get("_detected_user"):
        return st.session_state["_detected_user"]
    for attr in ("user", "experimental_user"):
        u = getattr(st, attr, None)
        if u is None:
            continue
        for getter in (lambda o: getattr(o, "user_name", None), lambda o: o["user_name"]):
            try:
                name = getter(u)
            except Exception:
                name = None
            if name:
                return str(name).upper()
    return "UNKNOWN"


def val(x, dash="—"):
    return x if pd.notna(x) else dash


def fmt_date(x, dash="—"):
    d = pd.to_datetime(x, errors="coerce")
    return dash if pd.isna(d) else d.strftime("%Y-%m-%d")


def _known_ids():
    """Internal action / use-case IDs for the selected owner, so they never leak into displayed prose."""
    ids = set()
    for sql, col in [(f"SELECT DISTINCT step_id FROM {table('NEXT_STEP')}", "STEP_ID"),
                     (f"SELECT DISTINCT use_case_id FROM {table('USE_CASE')}", "USE_CASE_ID")]:
        frame = q(sql)
        if col in frame.columns:
            ids.update(str(v) for v in frame[col].dropna())
    return tuple(ids)


def clean(value, dash=""):
    """Display-ready text: no meeting/email/action IDs or extraction markers; dates kept."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return dash
    return display_text(str(value), _known_ids()) or dash


def human(value, dash="—"):
    """snake_case status values -> 'Sentence case'."""
    s = text(value if isinstance(value, str) else None).replace("_", " ")
    return s[:1].upper() + s[1:] if s else dash


def _bullets(items):
    items = [i for i in (items or []) if i]
    if items:
        st.markdown("\n".join(f"- {i}" for i in items))


def _change_bullets(text):
    """Turn a free-form refresh digest into scannable bullets.

    Strips long conversation IDs, splits into sentences, and bolds each
    bullet's lead phrase (up to the first ':', '(' or ' - ')."""
    txt = clean(re.sub(r"\s*\(\d{6,}\)", "", str(text)))
    lines = []
    for part in re.split(r"\.\s+", txt):
        p = part.strip().rstrip(".").strip()
        if not p:
            continue
        for delim in (": ", " (", " - "):
            i = p.find(delim)
            if 0 < i <= 55:
                p = f"**{p[:i]}**{p[i:]}"
                break
        lines.append(f"- {p}.")
    return "\n".join(lines)


# Areas the account team needs before handover, with the question to ask when evidence is missing.
HANDOVER_READINESS = (
    ("outcomes", "Success criteria", "What does success look like in 6 months, and how will you measure it?"),
    ("stakeholders", "Owner & stakeholders", "Who owns this once it is live, and who signs off on go-live?"),
    ("timelines", "Timeline", "What date are you working towards, and what is driving it?"),
    ("data_sources", "Source data readiness", "Is all the source data available, and who owns each source?"),
    ("architecture", "Architecture", "Which tools will build, run and consume this, and is that agreed?"),
    ("risks", "Risks & blockers", "What could stop or delay this, and who can unblock it?"),
    ("decisions", "Key decisions", "Which design choices are still open, and who decides?"),
)
FUTURE_QUESTIONS = {
    "outcomes": "What business problem would this solve, and who benefits?",
    "stakeholders": "Who would sponsor this and who would build it?",
    "timelines": "When would you want to start this, and what has to happen first?",
}


def fact_texts(facts, limit=None):
    """Plain fact texts (no evidence), skipping superseded facts."""
    if isinstance(facts, str):
        return [clean(facts)] if clean(facts) else []
    out = []
    for fact in facts or []:
        if isinstance(fact, dict):
            if fact.get("superseded_by"):
                continue
            t = clean(fact.get("text"))
        else:
            t = clean(fact)
        if t and t not in out:
            out.append(t)
    return out[:limit] if limit else out


def bullet_list(items, empty=None):
    if items:
        st.markdown("\n".join(f"- {i}" for i in items))
    elif empty:
        st.caption(empty)


USECASE_CSS = """<style>
.uc-sf{background:linear-gradient(180deg,#f5f9ff,#fff);border:1px solid #cfe0fb;border-radius:12px;padding:.8rem 1rem;margin:-.3rem 0 .9rem}
.uc-sf-h{display:flex;align-items:center;gap:.5rem;flex-wrap:wrap;margin-bottom:.55rem}
.uc-sf-h .lb{font-size:.64rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#1f6feb}
.uc-sf-h a{font-weight:700;color:#0b2545;text-decoration:none;font-size:.92rem}.uc-sf-h a:hover{text-decoration:underline}
.uc-sf-h .no{font-size:.72rem;font-weight:700;background:#eaf2ff;color:#0f3f8c;border-radius:999px;padding:.08rem .55rem}
.uc-sf-g{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:.6rem}
.uc-sf-g .k{font-size:.62rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:#6b7b92}
.uc-sf-g .v{font-size:.9rem;font-weight:700;color:#0b2545;margin-top:.1rem;line-height:1.3}
.uc-sf-f{font-size:.8rem;color:#4a5b72;margin-top:.55rem;line-height:1.45}
.uc-sf-none{font-size:.82rem;color:#6b7b92;margin:-.3rem 0 .9rem}
.uc-card{background:#fff;border:1px solid #e3e9f2;border-radius:14px;padding:1rem 1.15rem;box-shadow:0 1px 2px rgba(16,42,84,.04);margin-bottom:.8rem}
.uc-card.cur{border-top:3px solid #1f6feb}.uc-card.live{border-top:3px solid #2e9e5b}
.uc-top{display:flex;justify-content:space-between;gap:.8rem;align-items:flex-start}
.uc-nm{font-weight:700;color:#0b2545;font-size:1.05rem;line-height:1.3}
.uc-goal{font-size:.88rem;color:#334a68;line-height:1.5;margin:.45rem 0 .2rem}
.uc-cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1.1rem;margin-top:.7rem}
.uc-cols.two{grid-template-columns:repeat(2,minmax(0,1fr))}
.uc-col .mt-lb{margin-top:0}
.uc-st{flex:none;font-size:.7rem;font-weight:700;border-radius:999px;padding:.2rem .7rem;white-space:nowrap}
.uc-sum{background:#fff;border:1px solid #e3e9f2;border-left:4px solid #1f6feb;border-radius:14px;padding:.85rem 1.1rem;font-size:.92rem;line-height:1.55;color:#1f2f46;margin-bottom:1rem}
.uc-meta{font-size:.74rem;color:#8a99ad;margin-top:.7rem}
.uc-rd{display:grid;grid-template-columns:1fr 1fr;gap:.9rem}
.uc-bar{height:10px;border-radius:10px;background:#eef2f7;overflow:hidden;margin:.5rem 0 .3rem}
.uc-bar i{display:block;height:100%;background:linear-gradient(90deg,#34c27a,#1d9a5c)}
@media (max-width:1000px){.uc-cols,.uc-rd{grid-template-columns:1fr}}
</style>"""


def _ul(items, empty):
    if not items:
        return f'<div class="wp-empty">{_h(empty)}</div>'
    return "".join(f'<div class="mt-tp"><i></i><div>{_h(i)}</div></div>' for i in items)


def _when(d):
    d = pd.to_datetime(d, errors="coerce")
    if pd.isna(d):
        return None
    days = (d.normalize() - pd.Timestamp.today().normalize()).days
    return f"{d:%d %b %Y}" + (f" · in {days} days" if days > 0 else " · today" if days == 0 else f" · {-days} days ago")


def sf_use_cases(aid):
    """Salesforce use cases for the account (active first)."""
    return cq("SELECT use_case_id, use_case_number, use_case_name, use_case_stage, use_case_status, use_case_acv, "
             "go_live_date, health_status, days_in_stage, use_case_lead_se_name, is_active_use_case, "
             "last_modified_date, next_steps FROM SALES.RAVEN.SDA_USE_CASE_VIEW WHERE salesforce_account_id=? "
             "ORDER BY is_active_use_case DESC, created_date DESC", params=[aid])


def sf_links(aid):
    df = q(f"SELECT use_case_id, sf_use_case_id FROM {table('USE_CASE_SF_LINK')} WHERE account_id=?", params=[aid])
    return dict(zip(df["USE_CASE_ID"], df["SF_USE_CASE_ID"])) if not df.empty else {}


def set_sf_link(aid, use_case_id, sf_id, sf_number):
    if not CAN_EDIT:
        return
    t = base_table("USE_CASE_SF_LINK")
    session.sql(f"DELETE FROM {t} WHERE tracker_owner=? AND account_id=? AND use_case_id=?",
                params=[OWNER, aid, use_case_id]).collect()
    session.sql(f"INSERT INTO {t} (tracker_owner,account_id,use_case_id,sf_use_case_id,sf_use_case_number,linked_by,link_source) "
                "VALUES (?,?,?,?,?,?,'manual')", params=[OWNER, aid, use_case_id, sf_id, sf_number, viewer_login()]).collect()
    q.clear()


def clear_sf_link(aid, use_case_id):
    if not CAN_EDIT:
        return
    session.sql(f"DELETE FROM {base_table('USE_CASE_SF_LINK')} WHERE tracker_owner=? AND account_id=? AND use_case_id=?",
                params=[OWNER, aid, use_case_id]).collect()
    q.clear()


_UMBRELLA = re.compile(r"platform|migration|moderni[sz]|unification|foundation|data (lake|warehouse|model)|consolidat", re.I)


def _words(t):
    return {w for w in re.findall(r"[a-z0-9]+", str(t).lower()) if len(w) > 3}


def auto_match_sf(u, sf):
    """Best-fit umbrella Salesforce use case for the tracker's primary use case, or None."""
    if sf.empty:
        return None
    active = sf[sf["IS_ACTIVE_USE_CASE"].map(lambda x: str(x).lower() == "true")]
    pool = active if not active.empty else sf
    if len(pool) == 1:
        return pool.iloc[0]
    mine = _words(f"{u.get('USE_CASE_NAME', '')} {u.get('DESCRIPTION', '')}")

    def score(r):
        stage = re.match(r"\s*(\d+)", str(r.get("USE_CASE_STAGE") or ""))
        acv = r.get("USE_CASE_ACV")
        return (len(mine & _words(r["USE_CASE_NAME"])) * 10 + (3 if _UMBRELLA.search(str(r["USE_CASE_NAME"])) else 0)
                + (int(stage.group(1)) if stage else 0) + (float(acv) / 1e5 if pd.notna(acv) else 0))
    return max((r for _, r in pool.iterrows()), key=score)


def primary_build(builds):
    """The main use case being delivered: most recently evidenced current build."""
    return max(builds, key=lambda u: (str(u.get("LAST_EVIDENCE_ON") or ""), str(u.get("FIRST_IDENTIFIED_ON") or "")), default=None)


def sf_link_block(aid, u, sf, links, primary=False):
    """Salesforce strip under a build card. The primary build auto-matches the umbrella Salesforce use case;
    a manual link always wins, and any build can be linked by hand."""
    uid = u["USE_CASE_ID"]
    linked = links.get(uid)
    row = sf[sf["USE_CASE_ID"] == linked] if linked and not sf.empty else sf.iloc[0:0]
    r, how = (row.iloc[0], "Linked manually") if not row.empty else (None, "")
    if r is None and primary:
        r = auto_match_sf(u, sf)
        how = "Auto-matched" if r is not None else ""
    if r is not None:
        url = f"https://snowforce.lightning.force.com/lightning/r/Use_Case__c/{r['USE_CASE_ID']}/view"
        acv, days = r.get("USE_CASE_ACV"), r.get("DAYS_IN_STAGE")
        facts = [("Stage", text(r.get("USE_CASE_STAGE")) or "—"), ("Status", text(r.get("USE_CASE_STATUS")) or "—"),
                 ("eACV", money(float(acv)) if pd.notna(acv) and acv else "—"),
                 ("Go-live", fmt_date(r.get("GO_LIVE_DATE"), "—")), ("Health", text(r.get("HEALTH_STATUS")) or "—"),
                 ("In stage", f"{int(days)} days" if pd.notna(days) else "—")]
        foot = " · ".join(x for x in (f"SE {text(r.get('USE_CASE_LEAD_SE_NAME'))}" if text(r.get("USE_CASE_LEAD_SE_NAME")) else "",
                                      f"Updated {fmt_date(r.get('LAST_MODIFIED_DATE'), '')}" if pd.notna(r.get("LAST_MODIFIED_DATE")) else "") if x)
        nxt = short_description(clean(r.get("NEXT_STEPS"))) if pd.notna(r.get("NEXT_STEPS")) else ""
        st.markdown(
            f'<div class="uc-sf"><div class="uc-sf-h"><span class="lb">Salesforce</span>'
            f'<a href="{url}" target="_blank" rel="noopener">{_h(r["USE_CASE_NAME"])}</a>'
            f'<span class="no">{_h(r["USE_CASE_NUMBER"])}</span><span class="no" style="background:#eef3fb;color:#334a68">{how}</span></div>'
            '<div class="uc-sf-g">' + "".join(f'<div><div class="k">{k}</div><div class="v">{_h(v)}</div></div>' for k, v in facts) + '</div>'
            + (f'<div class="uc-sf-f"><b>Next steps:</b> {_h(nxt)}</div>' if nxt else "")
            + (f'<div class="uc-sf-f">{_h(foot)}</div>' if foot else "") + '</div>', unsafe_allow_html=True)
    elif sf.empty:
        if primary:
            st.markdown('<div class="uc-sf-none">No Salesforce use case found for this account.</div>', unsafe_allow_html=True)
        return
    if not CAN_EDIT or sf.empty:
        return
    labels = [f"{x['USE_CASE_NUMBER']} · {x['USE_CASE_NAME']} · {text(x['USE_CASE_STAGE'])}" for _, x in sf.iterrows()]
    cur = next((i for i, x in enumerate(sf["USE_CASE_ID"]) if r is not None and x == r["USE_CASE_ID"]), 0)
    with st.expander("Change Salesforce link" if r is not None else "Link to Salesforce"):
        c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
        pick = c1.selectbox("Salesforce use case", labels, index=cur, key=f"sfpick_{uid}")
        if c2.button("Link", key=f"sflinkbtn_{uid}", type="primary", use_container_width=True):
            x = sf.iloc[labels.index(pick)]
            set_sf_link(aid, uid, x["USE_CASE_ID"], x["USE_CASE_NUMBER"])
            st.rerun()
        if linked and st.button("Reset to auto-match" if primary else "Unlink", key=f"sfun_{uid}", type="tertiary"):
            clear_sf_link(aid, uid)
            st.rerun()


def main_build(aid):
    """The tracker's primary use case for the account (most recently evidenced current or live build), or None."""
    uc = q(f"SELECT * FROM {table('USE_CASE')} WHERE account_id=? ORDER BY use_case_name", [aid])
    groups = group_use_cases(uc.to_dict('records'))
    return primary_build(groups["current"] or groups["live"])


def resolve_sf_use_case(aid):
    """The Salesforce use case linked (or auto-matched) to the account's primary build, or None."""
    sf = sf_use_cases(aid)
    if sf.empty:
        return None
    main = main_build(aid)
    linked = sf_links(aid).get(main["USE_CASE_ID"]) if main else None
    row = sf[sf["USE_CASE_ID"] == linked] if linked else sf.iloc[0:0]
    return row.iloc[0] if not row.empty else auto_match_sf(main or {}, sf)


def salesforce_links(aid, uc=None):
    """Quick links to the Salesforce account and its linked use case."""
    base = "https://snowforce.lightning.force.com/lightning/r"
    arrow = '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M7 17 17 7M8 7h9v9"/></svg>'
    pill = lambda href, label, sub="": (f'<a class="sfq" href="{href}" target="_blank" rel="noopener"><span class="sfq-l">{_h(label)}</span>'
                                         + (f'<span class="sfq-s">{_h(sub)}</span>' if sub else "") + arrow + '</a>')
    account_ok = bool(re.fullmatch(r"001[A-Za-z0-9]{12}([A-Za-z0-9]{3})?", str(aid or "")))
    if uc is None and account_ok:
        uc = resolve_sf_use_case(aid)
    html = pill(f"{base}/Account/{aid}/view", "Salesforce account") if account_ok else ""
    if uc is not None:
        html += pill(f"{base}/Use_Case__c/{uc['USE_CASE_ID']}/view", "Salesforce use case", uc["USE_CASE_NUMBER"])
    st.markdown('<style>.sfq-w{display:flex;flex-wrap:wrap;gap:.5rem;margin:.1rem 0 .9rem}'
                '.sfq{display:inline-flex;align-items:center;gap:.45rem;background:#fff;border:1px solid #cfe0fb;border-radius:999px;'
                'padding:.3rem .8rem;font-size:.8rem;font-weight:600;color:#0f3f8c!important;text-decoration:none!important;'
                'box-shadow:0 1px 2px rgba(16,42,84,.04);transition:background .15s,box-shadow .15s}'
                '.sfq:hover{background:#f3f8ff;box-shadow:0 4px 12px rgba(31,111,235,.15)}'
                '.sfq-s{background:#eaf2ff;border-radius:999px;padding:.02rem .45rem;font-size:.7rem;color:#0f3f8c}</style>'
                f'<div class="sfq-w">{html}</div>' if html else "", unsafe_allow_html=True)
    if account_ok and uc is not None:
        return
    st.markdown('<style>[class*="st-key-sfadd_"]{margin:-.5rem 0 .9rem}'
                '[class*="st-key-sfadd_"] button{background:#fff6e8!important;border:1px solid #f0b35a!important;'
                'color:#8a4b00!important;border-radius:999px!important;font-weight:600!important;font-size:.8rem!important;'
                'padding:.25rem .85rem!important;min-height:0!important}'
                '[class*="st-key-sfadd_"] button:hover{background:#ffedd2!important;border-color:#e39b21!important}</style>',
                unsafe_allow_html=True)
    with st.container(key=f"sfadd_{aid}"):
        if not account_ok:
            with st.popover("⚠ No Salesforce account linked · Add"):
                st.markdown("This account isn't linked to a Salesforce account record, so the Salesforce links, "
                            "use cases and consumption figures can't load.")
                st.caption("Find the account in Salesforce, then add it again with **＋ Add account** (search by name) "
                           "and remove this entry.")
                st.link_button("Open Salesforce accounts", f"{base.rsplit('/r', 1)[0]}/o/Account/home",
                               use_container_width=True)
            return
        with st.popover("⚠ No Salesforce use case linked · Add"):
            sf = sf_use_cases(aid)
            main = main_build(aid)
            if not sf.empty and main:
                st.markdown(f"Link a Salesforce use case to **{_h(text(main.get('USE_CASE_NAME')))}**, the main use case "
                            "the tracker is following.")
                opts = sf.to_dict("records")
                pick = st.selectbox("Salesforce use case", range(len(opts)), key=f"sfadd_pick_{aid}",
                                    format_func=lambda i: f"{opts[i]['USE_CASE_NUMBER']} · {opts[i]['USE_CASE_NAME']}"
                                    + (f" · {opts[i]['USE_CASE_STAGE']}" if pd.notna(opts[i].get('USE_CASE_STAGE')) else ""))
                if st.button("Link use case", type="primary", use_container_width=True, key=f"sfadd_go_{aid}",
                             disabled=not CAN_EDIT):
                    r = opts[pick]
                    set_sf_link(aid, main["USE_CASE_ID"], r["USE_CASE_ID"], r["USE_CASE_NUMBER"])
                    st.toast(f"Linked {r['USE_CASE_NUMBER']}.", icon="✅")
                    st.rerun()
                st.caption("Not in the list? Create it in Salesforce, then link it here.")
            elif not sf.empty:
                st.markdown("Salesforce has use cases for this account, but the tracker hasn't identified a current "
                            "build to link them to yet. It links automatically once one is recorded.")
            else:
                st.markdown("Salesforce has no use case for this account yet. Create one, and it will link here "
                            "automatically after the next refresh.")
            st.link_button("Create a use case in Salesforce", f"{base.rsplit('/r', 1)[0]}/o/Use_Case__c/new",
                           use_container_width=True)


def add_pipeline_use_case(aid, name, desc, area, eacv, timeframe, confirmed):
    """Manually add a future use case to the account's pipeline (delivery_state future_opportunity)."""
    import uuid
    handover = {"timelines": [{"text": timeframe, "source": "manual"}]} if timeframe else None
    session.sql(
        f"""INSERT INTO {base_table('USE_CASE')} (tracker_owner, account_id, use_case_id, use_case_name, status, description,
              short_description, product_area, eacv, delivery_state, discovery_origin, validation_state, handover,
              first_identified_on, last_evidence_on, update_source, last_updated_at)
            SELECT ?, ?, ?, ?, 'Identified', ?, ?, ?, ?, 'future_opportunity', 'explicit', ?, PARSE_JSON(?),
              CURRENT_DATE(), CURRENT_DATE(), 'manual', CURRENT_TIMESTAMP()""",
        params=[OWNER, aid, f"manual-{uuid.uuid4().hex[:12]}", name, desc or None, desc or None, area or None,
                float(eacv) if eacv else None, "customer_confirmed" if confirmed else "unvalidated",
                json.dumps(handover) if handover else None]).collect()
    q.clear()


@st.dialog("Add a use case to the pipeline", width="large")
def _pipeline_dialog(aid, existing_names):
    i18n.ensure(["Add a use case to the pipeline", "Use case name", "What is it? (optional)", "Product area (optional)",
                 "Estimated ACV (optional)", "Timeframe (optional)", "The customer has confirmed this",
                 "Add to pipeline", "Cancel", "This account already has a use case with that name."])
    name = st.text_input("Use case name", key=f"pl_name_{aid}", placeholder="e.g. Member churn prediction").strip()
    desc = st.text_area("What is it? (optional)", key=f"pl_desc_{aid}", height=90,
                        placeholder="One or two sentences on the problem it solves and the data involved.").strip()
    c1, c2, c3 = st.columns(3)
    area = c1.selectbox("Product area (optional)", ["", "Data Engineering", "Analytics", "AI / ML", "Applications",
                        "Data Sharing & Collaboration", "Cortex Code", "Security & Governance", "Other"], key=f"pl_area_{aid}")
    eacv = c2.number_input("Estimated ACV (optional)", min_value=0, step=5000, value=None, key=f"pl_eacv_{aid}", format="%d")
    when = c3.text_input("Timeframe (optional)", key=f"pl_when_{aid}", placeholder="e.g. Q2 FY27").strip()
    confirmed = st.checkbox("The customer has confirmed this", key=f"pl_conf_{aid}",
                            help="Leave unticked if it's an idea or was only discussed.")
    dup = bool(name) and name.lower() in {n.strip().lower() for n in existing_names}
    if dup:
        st.warning("This account already has a use case with that name.")
    b1, b2 = st.columns(2)
    if b1.button("Add to pipeline", type="primary", use_container_width=True, key=f"pl_ok_{aid}",
                 disabled=not CAN_EDIT or not name or dup):
        add_pipeline_use_case(aid, name, desc, area, eacv, when, confirmed)
        st.toast(f"{name} added to the pipeline.", icon="✅")
        st.rerun()
    if b2.button("Cancel", use_container_width=True, key=f"pl_cancel_{aid}"):
        st.rerun()


def _pipeline_add_button(aid, names):
    if st.button("＋ Add use case to pipeline", key=f"pl_add_{aid}", disabled=not CAN_EDIT):
        _pipeline_dialog(aid, names)


def render_use_cases(aid, case_groups, acct=None):
    st.markdown((PULSE_CSS + MEETING_CSS + USECASE_CSS).replace("</style><style>", "\n"), unsafe_allow_html=True)
    current, live, future = case_groups["current"], case_groups["live"], case_groups["future"]
    unclassified = case_groups.get("unclassified", [])
    allc = current + live + future + unclassified
    summary = clean(acct.get("USE_CASE_SUMMARY")) if acct is not None and pd.notna(acct.get("USE_CASE_SUMMARY")) else ""
    summary = re.sub(r"(?m)^\s*[-•]\s*", "", summary).replace("\n", " ").strip()
    if summary:
        st.markdown(f'<div class="uc-sum"><div class="mt-lb" style="margin-top:0">What they are building</div>{_h(summary)}</div>', unsafe_allow_html=True)
    names = [str(u.get("USE_CASE_NAME") or "") for u in allc]
    if not allc:
        st.info("No use cases classified yet. Ask: *Which use case are we taking to production first, and by when?*")
        _pipeline_add_button(aid, names)
        return
    acv = sum(float(u["EACV"]) for u in allc if pd.notna(u.get("EACV")))
    confirmed = sum(1 for u in future if text(u.get("VALIDATION_STATE")) == "customer_confirmed")
    builds = current + live
    covered, gaps = [], []
    for key, label, question in HANDOVER_READINESS:
        has = any(fact_texts(as_object(u.get("HANDOVER")).get(key)) for u in builds)
        (covered if has else gaps).append((label, question))
    journey = q(f"SELECT step_order, step, status FROM {table('CUSTOMER_JOURNEY_STEP')} "
                f"WHERE account_id=? AND step_order BETWEEN 21 AND 24 ORDER BY step_order", [aid])
    handoff_done = int((journey["STATUS"] == "Done").sum()) if not journey.empty else 0
    score = (len(covered) + handoff_done) / (len(HANDOVER_READINESS) + 4)
    tiles = [
        ("Use cases", len(allc), f"{len(current)} building · {len(live)} live · {len(future)} pipeline" + (f" · {len(unclassified)} unclassified" if unclassified else ""), "#0b2545"),
        ("Delivering now", len(current), "in build", "#1f6feb"),
        ("Live", len(live), "in production", TIER_COLOUR["green"]),
        ("Pipeline", len(future), f"{confirmed} customer-confirmed", "#6b3fd1"),
        ("Estimated ACV", money(acv) if acv else "—", "across use cases", "#5b6b82"),
        ("Handover ready", f"{round(score * 100)}%", f"{len(covered)}/{len(HANDOVER_READINESS)} areas evidenced", TIER_COLOUR["amber"]),
    ]
    st.markdown('<div class="wp-kpis">' + "".join(
        f'<div class="pl-kpi" style="--c:{c}"><div class="k">{_h(k)}</div><div class="v">{_h(v)}</div><div class="s">{_h(s)}</div></div>'
        for k, v, s, c in tiles) + "</div>", unsafe_allow_html=True)

    # 1. Delivering now and live
    if builds:
        st.markdown(_section("In build and live", "#1f6feb", len(builds)), unsafe_allow_html=True)
        sf_rows, sf_map, main_build = sf_use_cases(aid), sf_links(aid), primary_build(current or live)
    for u in builds:
        h = as_object(u.get("HANDOVER"))
        is_live = u in live
        go = _when(u.get("GO_LIVE_DATE"))
        chips = "".join(f'<span class="mt-c">{_h(x)}</span>' for x in (
            human(u.get("STATUS"), ""), text(u.get("PRODUCT_AREA")), text(u.get("STAGE")),
            f"eACV {money(u['EACV'])}" if pd.notna(u.get("EACV")) else "",
            f"Go-live {go}" if go else "No go-live date") if x)
        desc = short_description(clean(u.get("DESCRIPTION") or u.get("SHORT_DESCRIPTION") or ""))
        goal = (fact_texts(h.get("outcomes"), 1) or [""])[0]
        stak = fact_texts(h.get("stakeholders"), 3)
        meta = " · ".join(x for x in (
            f"First identified {fmt_date(u.get('FIRST_IDENTIFIED_ON'))}" if pd.notna(u.get("FIRST_IDENTIFIED_ON")) else "",
            f"Evidence updated {fmt_date(u.get('LAST_EVIDENCE_ON'))}" if pd.notna(u.get("LAST_EVIDENCE_ON")) else "") if x)
        cols = [
            ("Next milestones", _ul(fact_texts(h.get("timelines"), 4) or fact_texts(h.get("next_steps"), 3), "None dated yet.")),
            ("Blockers & dependencies", _ul(fact_texts(h.get("risks"), 3) + fact_texts(h.get("dependencies"), 2), "None recorded.")),
            ("Open questions", _ul(fact_texts(h.get("open_questions"), 4), "None open.")),
        ]
        body = "".join(f'<div class="uc-col"><div class="mt-lb">{k}</div>{v}</div>' for k, v in cols)
        extra = (f'<div class="uc-cols two"><div class="uc-col"><div class="mt-lb">Stakeholders</div>{_ul(stak, "")}</div>'
                 f'<div class="uc-col"><div class="mt-lb">Decisions</div>{_ul(fact_texts(h.get("decisions"), 3), "None recorded.")}</div></div>') if stak or h.get("decisions") else ""
        st.markdown(
            f'<div class="uc-card {"live" if is_live else "cur"}"><div class="uc-top"><div><div class="uc-nm">{_h(u["USE_CASE_NAME"])}</div>'
            f'<div class="mt-ch" style="margin-top:.4rem">{chips}</div></div>'
            + ('<span class="uc-st" style="background:#e7f6ec;color:#1d6b3e">Live</span>' if is_live
               else '<span class="uc-st" style="background:#eaf2ff;color:#0f3f8c">Delivering now</span>')
            + '</div>' + (f'<div class="uc-goal">{_h(desc)}</div>' if desc else "")
            + (f'<div class="uc-goal" style="margin-top:.1rem"><b>Goal:</b> {_h(goal)}</div>' if goal and goal != desc else "")
            + f'<div class="uc-cols">{body}</div>{extra}' + (f'<div class="uc-meta">{_h(meta)}</div>' if meta else "") + '</div>',
            unsafe_allow_html=True)
        sf_link_block(aid, u, sf_rows, sf_map, primary=u is main_build)
    if not builds:
        st.info("No current build classified yet. Ask: *Which use case are we taking to production first, and by when?*")

    # 2. Handover readiness
    st.markdown(_section("Handover readiness", TIER_COLOUR["green"], hint=f"{round(score * 100)}% ready · {handoff_done}/4 handoff steps done"), unsafe_allow_html=True)
    ev = [f"✓ {label}" for label, _ in covered]
    if not journey.empty:
        ev += [("✓ " if r["STATUS"] == "Done" else "○ ") + r["STEP"] for _, r in journey.iterrows()]
    st.markdown(
        f'<div class="wp-card"><div class="uc-bar"><i style="width:{score * 100:.0f}%"></i></div><div class="uc-rd" style="margin-top:.8rem">'
        f'<div><div class="mt-lb" style="margin-top:0">Evidenced</div>{_ul(ev, "Nothing evidenced yet.")}</div>'
        f'<div><div class="mt-lb" style="margin-top:0">Questions to ask</div>{_ul([f"{label}: {question}" for label, question in gaps], "No gaps. Ready to brief the account team.")}</div>'
        '</div></div>', unsafe_allow_html=True)

    # 3. Pipeline
    st.markdown(_section("Pipeline", "#6b3fd1", len(future), "Future use cases for the account team"), unsafe_allow_html=True)
    _pipeline_add_button(aid, names)
    if not future:
        st.info("No future use cases yet. Ask: *Once this is live, what is the next problem you want Snowflake to solve?*")
    rank = lambda r: (0 if text(r.get("VALIDATION_STATE")) == "customer_confirmed" else 1 if text(r.get("DISCOVERY_ORIGIN")).lower() != "inferred" else 2, r["USE_CASE_NAME"])
    for i, r in enumerate(sorted(future, key=rank)):
        h = as_object(r.get("HANDOVER"))
        inferred = text(r.get("DISCOVERY_ORIGIN")).lower() == "inferred"
        is_conf = text(r.get("VALIDATION_STATE")) == "customer_confirmed"
        manual = str(r.get("USE_CASE_ID") or "").startswith("manual-")
        word, bg, fg = (("AI-inferred", "#f1ebff", "#6b3fd1") if inferred else
                        ("Added manually · confirmed" if is_conf else "Added manually", "#fff4e0", "#8a5300") if manual else
                        ("Customer confirmed", "#e7f6ec", "#1d6b3e") if is_conf else ("Discussed", "#eaf2ff", "#0f3f8c"))
        when = (fact_texts(h.get("timelines"), 1) or ["No timeframe yet"])[0]
        state = text(r.get("DELIVERY_STATE"))
        chips = "".join(f'<span class="mt-c">{_h(x)}</span>' for x in (
            human(state) if state in ("deferred", "rejected") else "", text(r.get("PRODUCT_AREA")), f"eACV {money(r['EACV'])}" if pd.notna(r.get("EACV")) else "", when) if x)
        desc = short_description(clean(r.get("SHORT_DESCRIPTION") or r.get("DESCRIPTION") or ""))
        with st.container(key=f"mtg_uc_{i}"):
            st.markdown(
                f'<div class="uc-top"><div><div class="uc-nm">{_h(r["USE_CASE_NAME"])}</div><div class="mt-ch" style="margin-top:.4rem">{chips}</div></div>'
                f'<span class="uc-st" style="background:{bg};color:{fg}">{word}</span></div>'
                + (f'<div class="uc-goal">{_h(desc)}</div>' if desc else ""), unsafe_allow_html=True)
            with st.expander("Details"):
                asks = fact_texts(h.get("open_questions"), 3)
                asks += [qn for key, qn in FUTURE_QUESTIONS.items() if not fact_texts(h.get(key))]
                if inferred:
                    asks.insert(0, "Raise this idea with the customer: is it a real need?")
                deps = fact_texts(h.get("dependencies"), 2) + fact_texts(h.get("risks"), 1)
                st.markdown(
                    '<div class="uc-cols two"><div class="uc-col">'
                    f'<div class="mt-lb">Why it matters</div>{_ul(fact_texts(h.get("outcomes"), 2) or fact_texts(h.get("business_context"), 2), "Value not yet stated.")}'
                    f'<div class="mt-lb">Next step to validate</div>{_ul(fact_texts(h.get("next_steps"), 2), "Not yet defined.")}</div>'
                    f'<div class="uc-col"><div class="mt-lb">Questions to ask</div>{_ul(asks[:5], "None.")}'
                    + (f'<div class="mt-lb">Depends on</div>{_ul(deps, "")}' if deps else "") + '</div></div>', unsafe_allow_html=True)

    if unclassified:
        with st.expander(f"Awaiting classification ({len(unclassified)})"):
            st.markdown("".join(
                f'<div class="mt-tp"><i></i><div><b>{_h(i["USE_CASE_NAME"])}</b>'
                + (f' · {_h(human(i.get("STATUS"), ""))}' if human(i.get("STATUS"), "") else "")
                + (f'<div class="wp-empty" style="font-style:normal">{_h(short_description(clean(i.get("DESCRIPTION"))))}</div>' if i.get("DESCRIPTION") else "")
                + '</div></div>' for i in unclassified), unsafe_allow_html=True)


JOURNEY_TONE = {"Done": ("green", "Done", "✅"), "In Progress": ("orange", "In progress", "🟡"),
                "Not Started": ("gray", "Not started", "⬜"), "Not Planned": ("gray", "Not planned", "🚫")}
PHASE_SHORT = {1: "Kickoff", 2: "READY · Security & setup", 3: "RUN · Ingest & transform",
               4: "REFINE · Advanced & go-live", 5: "Handoff"}


def progress_bar(done, active, total, height=10):
    """Stacked bar: green = done sub-steps, orange = remaining sub-steps of In Progress steps."""
    if not total:
        return
    g, o = done / total * 100, active / total * 100
    st.markdown(
        f"<div style='display:flex;height:{height}px;border-radius:{height}px;overflow:hidden;background:#E4E7EC;margin:4px 0'>"
        f"<div style='width:{g:.1f}%;background:#2E7D32'></div><div style='width:{o:.1f}%;background:#F59E0B'></div></div>",
        unsafe_allow_html=True)


def note_lines(notes):
    """Split long notes into readable sentences for bullet display."""
    parts = [p.strip(" ;") for p in re.split(r"(?<=[.!?])\s+(?=[A-Z(])|;\s+(?=[A-Z])", notes) if p.strip(" ;")]
    return parts


def step_progress(row, signals):
    """(done, total) derived checks for a step; Not Planned steps return (0, 0)."""
    if row["STATUS"] == "Not Planned":
        return 0, 0
    subs = derive_checks(row["STEP_ORDER"], signals, row["STATUS"])
    if not subs:
        return (1 if row["STATUS"] == "Done" else 0), 1
    return sum(x["done"] for x in subs), len(subs)


STEP_RANK = {"Not Started": 0, "In Progress": 1, "Done": 2}


def derived_status(row, signals):
    """Status from checks, forward-only: every check met -> Done; any met -> In Progress; never lower than stored.
    A manual change (tick/untick) sticks until new evidence arrives, i.e. more checks are met than when it was set."""
    status = row["STATUS"]
    if status == "Not Planned":
        return status
    checks = derive_checks(row["STEP_ORDER"], signals, status)
    met = sum(c["done"] for c in checks)
    auto = "Done" if checks and met == len(checks) else ("In Progress" if met else "Not Started")
    base = row.get("MANUAL_CHECKS_MET")
    if row.get("UPDATE_SOURCE") == "manual" and base is not None and not pd.isna(base) and met <= int(base):
        return status
    return auto if STEP_RANK.get(auto, 0) > STEP_RANK.get(status, 0) else status


def set_step_status(aid, step_order, done, checks_met):
    """Manual tick / untick: can move a step forwards or backwards. Unticking goes to In Progress if any check is met."""
    if not CAN_EDIT:
        return
    new = "Done" if done else ("In Progress" if checks_met else "Not Started")
    session.sql(
        f"""UPDATE {base_table('CUSTOMER_JOURNEY_STEP')} SET status = ?, update_source = 'manual', manual_checks_met = ?,
              manual_by = ?, updated_at = CURRENT_TIMESTAMP()
            WHERE tracker_owner = ? AND account_id = ? AND step_order = ?""",
        params=[new, int(checks_met), viewer_login(), OWNER, aid, int(step_order)]).collect()
    q.clear()


def _on_step_toggle(aid, step_order, key, checks_met):
    set_step_status(aid, step_order, bool(st.session_state.get(key)), checks_met)


def confirmed_steps(js):
    """Steps recorded Done whose decision does not read as agreed/planned-only."""
    out = set()
    for _, r in js.iterrows():
        text = f"{r.get('DECISION') or ''} {r.get('NOTES') or ''}"
        if r["STATUS"] == "Done" and not NOT_DELIVERED.search(text):
            out.add(int(r["STEP_ORDER"]))
    return out


def render_step_summary(r, compact=False):
    summary = summarize_step(strip_markers(r.get("DECISION")), strip_markers(r.get("NOTES")))
    updated = fmt_date(r.get("UPDATED_AT"), dash="")
    if compact:
        return summary["stand"]
    lines = []
    if summary["stand"]:
        lines.append(f"**Where it stands:** {summary['stand']}." + (f" :gray[({updated})]" if updated else ""))
    if summary["next"]:
        lines.append(f"**Next:** {summary['next']}.")
    if summary["owner"]:
        lines.append(f"**Owner:** {summary['owner']}")
    if lines:
        st.markdown("  \n".join(lines))


JOURNEY_CSS = """<style>
.jr-hero{display:grid;grid-template-columns:auto 1fr minmax(220px,.8fr);gap:1.6rem;align-items:center;background:linear-gradient(135deg,#0b2545,#13407a);border-radius:18px;padding:1.4rem 1.6rem;color:#fff;box-shadow:0 6px 18px rgba(11,37,69,.18);margin-bottom:1rem}
.jr-big .n{font-size:3rem;font-weight:800;line-height:1;letter-spacing:-.02em}
.jr-big .l{display:block;font-size:.82rem;color:#b9cdea;margin-top:.35rem}
.jr-bar{display:flex;height:12px;border-radius:12px;overflow:hidden;background:rgba(255,255,255,.18)}
.jr-bar i{display:block;height:100%}
.jr-leg{display:flex;gap:1rem;font-size:.74rem;color:#b9cdea;margin-top:.55rem;flex-wrap:wrap}
.jr-leg b{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:.35rem}
.jr-focus{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);border-radius:14px;padding:.8rem 1rem}
.jr-focus .k{font-size:.66rem;letter-spacing:.08em;text-transform:uppercase;color:#8fb3e6;font-weight:700}
.jr-focus .v{font-size:1rem;font-weight:700;margin-top:.2rem;line-height:1.3}
.jr-focus .s{font-size:.76rem;color:#b9cdea;margin-top:.2rem}
.jr-steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.7rem;margin-bottom:1.4rem}
.jr-ph{background:#fff;border:1px solid #e3e9f2;border-radius:14px;padding:.8rem .9rem;position:relative}
.jr-ph.cur{border-color:#1f6feb;box-shadow:0 0 0 3px rgba(31,111,235,.12)}
.jr-ph .top{display:flex;align-items:center;gap:.55rem}
.jr-ph .dot{flex:none;width:26px;height:26px;border-radius:50%;background:#eef2f7;color:#5b6b82;font-size:.78rem;font-weight:700;display:flex;align-items:center;justify-content:center}
.jr-ph.done .dot{background:linear-gradient(135deg,#34c27a,#1d9a5c);color:#fff}
.jr-ph.cur .dot{background:#1f6feb;color:#fff}
.jr-ph .nm{font-weight:700;color:#0b2545;font-size:.85rem;line-height:1.2}
.jr-ph .bar{display:flex;height:6px;border-radius:6px;overflow:hidden;background:#eef2f7;margin:.6rem 0 .3rem}
.jr-ph .bar i{display:block;height:100%}
.jr-ph .ct{font-size:.74rem;color:#5b6b82}
.jr-row{display:flex;gap:.8rem;align-items:flex-start;padding:.6rem .2rem}
.jr-row+.jr-row{border-top:1px solid #f0f3f8}
.jr-ic{flex:none;width:24px;height:24px;border-radius:50%;display:flex;align-items:center;justify-content:center;margin-top:.05rem}
.jr-ic svg{width:13px;height:13px}
.jr-ic.done{background:linear-gradient(135deg,#34c27a,#1d9a5c)}
.jr-ic.prog{background:#fff4e0;border:2px solid #e39b21}
.jr-ic.prog:after{content:"";width:8px;height:8px;border-radius:50%;background:#e39b21}
.jr-ic.todo{background:#fff;border:2px solid #d5dce8}
.jr-ic.skip{background:#f3f5f9;border:2px dashed #cdd5e2}
.jr-tx{flex:1;min-width:0}
.jr-tt{font-size:.9rem;color:#0b2545;font-weight:600;line-height:1.35}
.jr-row.done .jr-tt{color:#33465f;font-weight:500}
.jr-row.todo .jr-tt,.jr-row.skip .jr-tt{color:#5b6b82;font-weight:500}
.jr-g{font-size:.8rem;color:#5b6b82;margin-top:.12rem;line-height:1.4}
.jr-cardp{background:#fffaf0;border:1px solid #f6dfb2;border-radius:12px;padding:.75rem .9rem;margin:.2rem 0}
.jr-cardp .hd{display:flex;justify-content:space-between;gap:.6rem;align-items:center}
.jr-pill{font-size:.68rem;font-weight:700;border-radius:999px;padding:.12rem .55rem;background:#fff4e0;color:#8a5300;white-space:nowrap}
.jr-chk{display:flex;flex-wrap:wrap;gap:.35rem;margin:.55rem 0 .4rem}
.jr-c{font-size:.76rem;border-radius:8px;padding:.22rem .55rem;line-height:1.3}
.jr-c.y{background:#e7f6ec;color:#1d6b3e}
.jr-c.n{background:#fff;border:1px solid #e3e9f2;color:#5b6b82}
.jr-c.u{background:#f3f5f9;color:#8a99ad;font-style:italic}
.jr-kv{font-size:.82rem;color:#1f2f46;line-height:1.45;margin-top:.2rem}
.jr-kv b{color:#0b2545}
@media (max-width:900px){.jr-hero{grid-template-columns:1fr}}
</style>"""

_TICK = ('<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3.4" stroke-linecap="round" '
         'stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>')


def _step_line(aid, r, html, checks_met):
    """One journey step: tickbox (manual done / not done) beside the step's card or line."""
    key = f"jstep_{aid}_{int(r['STEP_ORDER'])}"
    st.session_state[key] = r["STATUS"] == "Done"
    c1, c2 = st.columns([0.05, 0.95], vertical_alignment="top", gap="small")
    c1.checkbox("Done", key=key, label_visibility="collapsed", disabled=not CAN_EDIT,
                on_change=_on_step_toggle, args=(aid, r["STEP_ORDER"], key, checks_met),
                help="Tick to mark done, untick to move it back")
    manual = r.get("UPDATE_SOURCE") == "manual"
    c2.markdown("".join(html) + ('<div class="jr-g" style="margin:-.35rem 0 .2rem 2.1rem;font-style:italic">Set manually'
                                 + (f' by {_h(r.get("MANUAL_BY"))}' if r.get("MANUAL_BY") else '') + '</div>' if manual else ''),
                unsafe_allow_html=True)


def _select_phase(sel_key, porder):
    st.session_state[sel_key] = porder
    st.session_state[sel_key + "_n"] = st.session_state.get(sel_key + "_n", 0) + 1


def render_journey(aid, js, signals):
    js = js.copy()
    signals = {**signals, "confirmed": confirmed_steps(js)}
    js["STATUS"] = js.apply(lambda r: derived_status(r, signals), axis=1)
    js = js.sort_values(["PHASE_ORDER", "STEP_ORDER"])
    planned = js[js["STATUS"] != "Not Planned"]
    done, active, total = int((planned["STATUS"] == "Done").sum()), int((planned["STATUS"] == "In Progress").sum()), len(planned)
    phases = [(po, g.iloc[0]["PHASE"], g) for po, g in js.groupby("PHASE_ORDER", sort=True)]
    counts = lambda g: (int((g["STATUS"] == "Done").sum()), int((g["STATUS"] == "In Progress").sum()),
                        int((g["STATUS"] != "Not Planned").sum()))
    current = next((p for p in phases if counts(p[2])[0] < counts(p[2])[2]), phases[-1])
    open_steps = planned[planned["STATUS"] != "Done"]
    nxt = open_steps[open_steps["STATUS"] == "In Progress"]
    nxt = (nxt if not nxt.empty else open_steps).head(1)
    short = lambda po, ph: PHASE_SHORT.get(int(po), ph)

    st.markdown(PULSE_CSS + JOURNEY_CSS, unsafe_allow_html=True)

    # 1. Hero: progress, bar, focus now
    pct = round(done / total * 100) if total else 0
    g_w, o_w = (done / total * 100, active / total * 100) if total else (0, 0)
    if nxt.empty:
        focus_v, focus_s = "All steps complete", ""
    else:
        row = nxt.iloc[0]
        checks = derive_checks(row["STEP_ORDER"], signals, row["STATUS"])
        met = sum(c["done"] for c in checks)
        focus_v = f"{row['STEP_ORDER']}. {row['STEP']}"
        focus_s = short(row["PHASE_ORDER"], row["PHASE"]).split(" · ")[0] + (f" · {met}/{len(checks)} checks" if checks else "")
    st.markdown(
        f'<div class="jr-hero"><div class="jr-big"><span class="n">{pct}%</span>'
        f'<span class="l">{done} of {total} steps complete</span></div>'
        f'<div><div class="jr-bar"><i style="width:{g_w:.1f}%;background:#34c27a"></i>'
        f'<i style="width:{o_w:.1f}%;background:#f5b041"></i></div>'
        f'<div class="jr-leg"><span><b style="background:#34c27a"></b>{done} done</span>'
        f'<span><b style="background:#f5b041"></b>{active} in progress</span>'
        f'<span><b style="background:rgba(255,255,255,.35)"></b>{total - done - active} not started</span></div></div>'
        f'<div class="jr-focus"><div class="k">Focus now</div><div class="v">{_h(focus_v)}</div>'
        f'<div class="s">{_h(focus_s)}</div></div></div>', unsafe_allow_html=True)

    # 2. Phase stepper: click a card to open that phase below (and close the others)
    sel_key = f"jphase_{aid}"
    selected = st.session_state.get(sel_key, int(current[0]))
    st.markdown("""<style>
[class*="st-key-jph_"]{position:relative}
[class*="st-key-jph_"] [data-testid="stButton"]{position:absolute;inset:0;margin:0;z-index:2}
[class*="st-key-jph_"] [data-testid="stButton"] button{width:100%;height:100%;opacity:0;cursor:pointer}
[class*="st-key-jph_"]:hover .jr-ph{border-color:#9cc2f5;box-shadow:0 0 0 3px rgba(31,111,235,.08)}
.jr-ph.sel{border-color:#1f6feb;box-shadow:0 0 0 3px rgba(31,111,235,.18)}
</style>""", unsafe_allow_html=True)
    cols = st.columns(len(phases))
    for col, (porder, phase, pj) in zip(cols, phases):
        pdone, pactive, ptotal = counts(pj)
        complete = bool(ptotal) and pdone == ptotal
        state = "done" if complete else ("cur" if porder == current[0] else "")
        gw = pdone / ptotal * 100 if ptotal else 0
        ow = pactive / ptotal * 100 if ptotal else 0
        dot = _TICK if complete else str(int(porder))
        with col.container(key=f"jph_{aid}_{int(porder)}"):
            st.markdown(
                f'<div class="jr-ph {state}{" sel" if int(porder) == selected else ""}" style="margin-bottom:1.1rem">'
                f'<div class="top"><div class="dot">{dot}</div>'
                f'<div class="nm">{_h(short(porder, phase))}</div></div>'
                f'<div class="bar"><i style="width:{gw:.0f}%;background:#34c27a"></i><i style="width:{ow:.0f}%;background:#f5b041"></i></div>'
                f'<div class="ct">{pdone}/{ptotal} steps' + (f' · {pactive} active' if pactive else '') + '</div></div>',
                unsafe_allow_html=True)
            st.button("Open", key=f"jphb_{aid}_{int(porder)}", on_click=_select_phase, args=(sel_key, int(porder)))
    # A changed label remounts the expanders, so `expanded` is applied again after a card click.
    bump = "\u200b" * (st.session_state.get(sel_key + "_n", 0) % 2)

    # 3. Phases: in-progress steps get a card, everything else one line
    for porder, phase, pj in phases:
        pdone, pactive, ptotal = counts(pj)
        complete = bool(ptotal) and pdone == ptotal
        tag = " · Complete" if complete else (" · Current" if porder == current[0] else "")
        with st.expander(f"**{phase}** · {pdone}/{ptotal} steps{tag}{bump}", expanded=int(porder) == selected):
            for _, r in pj.iterrows():
                out = []
                checks = derive_checks(r["STEP_ORDER"], signals, r["STATUS"])
                title = f"{r['STEP_ORDER']}. {r['STEP']}"
                if r["STATUS"] == "In Progress":
                    summary = summarize_step(strip_markers(r.get("DECISION")), strip_markers(r.get("NOTES")))
                    met = sum(c["done"] for c in checks)
                    chips = "".join(
                        f'<span class="jr-c {"y" if c["done"] else ("n" if c["known"] else "u")}">'
                        f'{"✓ " if c["done"] else ""}{_h(c["label"])}{"" if c["known"] else " · no data yet"}</span>' for c in checks)
                    kv = ""
                    if summary["stand"]:
                        upd = fmt_date(r.get("UPDATED_AT"), dash="")
                        kv += f'<div class="jr-kv"><b>Where it stands:</b> {_h(summary["stand"])}.' + (f' <span style="color:#8a99ad">({_h(upd)})</span>' if upd else '') + '</div>'
                    if summary["next"]:
                        kv += f'<div class="jr-kv"><b>Next:</b> {_h(summary["next"])}.</div>'
                    if summary["owner"]:
                        kv += f'<div class="jr-kv"><b>Owner:</b> {_h(summary["owner"])}</div>'
                    out.append(
                        f'<div class="jr-row"><div class="jr-ic prog"></div><div class="jr-tx"><div class="jr-cardp">'
                        f'<div class="hd"><div class="jr-tt">{_h(title)}</div>'
                        f'<span class="jr-pill">In progress' + (f' · {met}/{len(checks)}' if checks else '') + '</span></div>'
                        f'<div class="jr-chk">{chips}</div>{kv}</div></div></div>')
                    _step_line(aid, r, out, sum(c["done"] for c in checks))
                    continue
                gist = render_step_summary(r, compact=True)
                if r["STATUS"] == "Done":
                    kind, extra, ic = "done", gist, _TICK
                elif r["STATUS"] == "Not Planned":
                    kind, extra, ic = "skip", "Not planned", ""
                else:
                    todo = [c["label"] for c in checks if not c["done"]]
                    needs = f"Needs: {todo[0].lower()}{' +' + str(len(todo) - 1) if len(todo) > 1 else ''}" if todo else ""
                    kind, extra, ic = "todo", gist or needs, ""
                g = f'<div class="jr-g">{_h(extra)}</div>' if extra else ""
                out.append(f'<div class="jr-row {kind}"><div class="jr-ic {kind}">{ic}</div>'
                           f'<div class="jr-tx"><div class="jr-tt">{_h(title)}</div>{g}</div></div>')
                _step_line(aid, r, out, sum(c["done"] for c in checks))
    st.caption("Steps tick automatically from meetings, contacts, use cases, data, WAF and usage, and only ever move forwards on their own. "
               "Tick or untick a step to move it forwards or backwards yourself; your change sticks until new evidence arrives.")


def render_facts(facts):
    if isinstance(facts, str):
        st.markdown(clean(facts))
        return
    if not isinstance(facts, list):
        return
    for fact in facts:
        if not isinstance(fact, dict):
            st.markdown(f"- {clean(fact)}")
            continue
        kind = text(fact.get("kind"), "unknown")
        prefix = "Superseded: " if fact.get("superseded_by") else ""
        st.markdown(f"- **{prefix}{kind.capitalize()}:** {clean(fact.get('text'))}")
        for evidence in fact.get("evidence") or []:
            if isinstance(evidence, dict):
                source = "Email" if str(evidence.get("meeting_id", "")).startswith("email:") else "Call"
                speaker = text(evidence.get("speaker"))
                excerpt = clean(evidence.get("excerpt"))
                quote = f"{speaker}: \u201c{excerpt}\u201d" if speaker and excerpt else (excerpt or speaker)
                st.caption(" · ".join(x for x in [f"{source} {fmt_date(evidence.get('date'), dash='')}".strip(), quote] if x))


def contact_note(note):
    """First sentence of a contact note with run markers / evidence references removed."""
    note = re.sub(r"\[[^\]]*\]|\((?:call|email|meeting)[^)]*\)", "", clean(note) or "")
    note = re.sub(r"\s+", " ", note).strip(" .;")
    first = re.split(r"(?<=[.!?])\s", note, maxsplit=1)[0].strip()
    return first if first and first.lower() != "primary contact" else ""


def render_source_profiles(frame):
    for _, source in frame.iterrows():
        profile = as_object(source.get("PROFILE"))
        if not profile:
            continue
        with st.expander(f"{source['SOURCE_NAME']} - data contents and readiness"):
            for key, label in SOURCE_SECTIONS:
                if profile.get(key):
                    st.markdown(f"**{label}**")
                    render_facts(profile[key])


def architecture_gap(acct, account_id):
    """Why an account has no architecture yet, plus the CoCo prompt that populates and keeps it refreshed."""
    name = acct["ACCOUNT_NAME"]
    days = acct.get("DAYS_ELAPSED")
    meetings = q(f"SELECT meeting_id FROM {table('MEETING')} WHERE account_id=?", [account_id])
    read = q(f"SELECT meeting_id FROM {table('TRANSCRIPT_EXTRACTION')} "
             "WHERE account_id=? AND status='applied'", [account_id])
    if meetings.empty:
        reason = (f"No Gong calls with {OWNER_NAME} matched this account, so there was nothing to build "
                  "a diagram from.")
    elif read.empty:
        reason = ("Meetings are logged, but none had a usable Gong transcript when the tracker last ran "
                  "(calendar-only meetings, or Gong had not processed the recording yet).")
    elif pd.notna(days) and days >= REFRESH_WINDOW_DAYS:
        reason = (f"Transcripts have been read, but the engagement started {int(days)} days ago, outside "
                  f"the {REFRESH_WINDOW_DAYS}-day refresh window.")
    else:
        reason = ("Transcripts have been read, but no diagram was drawn yet: "
                  "a diagram is drawn once a data source or pipeline layer has been found. "
                  "The next daily refresh will catch this account up.")
    prompt = (f"Using the {DAILY_SKILL} skill, populate the architecture for {name} in my v2 team activation "
              "tracker from its Gong transcripts and data sources, and keep it updated in my daily refresh. "
              "If there are no usable transcripts, ask me for the architecture details.")
    if pd.notna(days) and days >= REFRESH_WINDOW_DAYS:
        prompt += " Set kickoff_date if the real engagement start is more recent."
    return reason, prompt


def mark_commitment_done(account_id, step_id):
    if not CAN_EDIT:
        return
    session.sql(
        f"UPDATE {base_table('NEXT_STEP')} SET status='done', updated_at=CURRENT_TIMESTAMP(), "
        "updated_by=? WHERE tracker_owner=? AND account_id=? AND step_id=? "
        "AND COALESCE(status, 'open') NOT IN ('done', 'cancelled')",
        params=[viewer_login(), OWNER, account_id, step_id],
    ).collect()
    q.clear()
    st.session_state["_pending_sync"] = True


def _end_pause(owner, account_id):
    """Bank any running pause (used when the account is handed over) so it never resumes as Paused."""
    session.sql(f"UPDATE {base_table('ACCOUNT')} SET paused_days=COALESCE(paused_days,0) + DATEDIFF('day', paused_at, CURRENT_DATE()), "
                "paused_at=NULL, status_reason=IFF(status_reason LIKE 'Paused%', NULL, status_reason) "
                "WHERE tracker_owner=? AND account_id=? AND paused_at IS NOT NULL", params=[owner, account_id]).collect()


def set_handed_over(account_id, handed_date):
    """A date = handed over on that date (post activation); None = back to active engagement."""
    if not CAN_EDIT:
        return
    session.sql(
        f"UPDATE {base_table('ACCOUNT')} SET handed_over_date=TRY_TO_DATE(?), "
        "last_updated_at=CURRENT_TIMESTAMP(), last_updated_by=? WHERE tracker_owner=? AND account_id=?",
        params=[handed_date.isoformat() if handed_date else None, viewer_login(), OWNER, account_id],
    ).collect()
    if handed_date:
        _end_pause(OWNER, account_id)
    q.clear()
    st.session_state["_pending_sync"] = True


def set_stage(account_id, stage):
    """Manual move of an account to a stage (any direction). Automatic refreshes may later move it forward only."""
    if not CAN_EDIT or stage not in STAGES:
        return
    me = viewer_login()
    session.sql(f"UPDATE {base_table('STAGE_HISTORY')} SET exited_at=CURRENT_TIMESTAMP() "
                "WHERE tracker_owner=? AND account_id=? AND exited_at IS NULL AND stage IS DISTINCT FROM ?",
                params=[OWNER, account_id, stage]).collect()
    session.sql(f"INSERT INTO {base_table('STAGE_HISTORY')} (tracker_owner,history_id,account_id,stage,entered_at) "
                "SELECT ?, ABS(HASH(? || '|' || ? || '|' || ? || '|' || CURRENT_TIMESTAMP()::STRING)), ?, ?, CURRENT_TIMESTAMP() "
                f"WHERE (SELECT COUNT(*) FROM {base_table('ACCOUNT')} WHERE tracker_owner=? AND account_id=? "
                "AND COALESCE(current_stage,'') IS DISTINCT FROM ?) > 0",
                params=[OWNER, OWNER, account_id, stage, account_id, stage, OWNER, account_id, stage]).collect()
    session.sql(f"UPDATE {base_table('ACCOUNT')} SET current_stage=?, "
                "stage_entered_date=IFF(current_stage IS DISTINCT FROM ?, CURRENT_DATE(), stage_entered_date), "
                "last_updated_at=CURRENT_TIMESTAMP(), last_updated_by=? WHERE tracker_owner=? AND account_id=?",
                params=[stage, stage, me, OWNER, account_id]).collect()
    q.clear()
    st.session_state["_pending_sync"] = True


def last_meeting_date(account_id):
    """Latest meeting that has already happened (default handover date); None if there is none."""
    rows = q(f"SELECT MAX(meeting_date) AS d FROM {table('MEETING')} WHERE account_id = ? AND meeting_date <= CURRENT_DATE()",
             params=[account_id])
    d = pd.to_datetime(rows["D"].iloc[0], errors="coerce") if not rows.empty and "D" in rows.columns else pd.NaT
    return None if pd.isna(d) else d.date()


STATUS_TONE = {"live": ("green", "Live"), "planned": ("orange", "Planned"), "discussed": ("blue", "Discussed"),
               "discovered": ("gray", "Discovered"),
               "in progress": ("violet", "In Progress"), "abandoned": ("red", "Abandoned")}


def strip_markers(value):
    """Remove run markers such as [v2 2026-09-22 ...] / [six-call-v2] from display text."""
    text_value = re.sub(r"\[(?:v\d|six-call)[^\]]*\]", "", clean(value) or "")
    return re.sub(r"\s+", " ", text_value).strip()


def split_decision(text_value):
    """Return (group, text): implemented, open or past, from a leading [state; state] tag."""
    m = re.match(r"\s*\[([^\]]+)\]\s*(.*)", text_value or "", re.S)
    tag, body = (m.group(1).lower(), m.group(2)) if m else ("", text_value or "")
    if any(w in tag for w in ("deprecated", "historical", "rejected", "superseded")):
        return "past", body
    if any(w in tag for w in ("undecided", "proposed", "open")):
        return "open", body
    return "now", body


ARCH_CSS = """<style>
.ar-sum{background:#fff;border:1px solid #e3e9f2;border-left:4px solid #1f6feb;border-radius:14px;padding:.9rem 1.15rem;font-size:.95rem;line-height:1.55;color:#1f2f46;margin-bottom:1rem;box-shadow:0 1px 2px rgba(16,42,84,.04)}
.ar-flow{display:grid;grid-template-columns:minmax(0,1.15fr) 34px minmax(0,1fr) 34px minmax(0,.95fr);align-items:stretch;gap:.4rem;margin-bottom:1.2rem}
.ar-col{background:#fff;border:1px solid #e3e9f2;border-radius:14px;padding:.9rem 1rem;box-shadow:0 1px 2px rgba(16,42,84,.04)}
.ar-col.mid{background:linear-gradient(180deg,#eef6ff,#f7fbff);border-color:#cfe2fb}
.ar-h{display:flex;justify-content:space-between;align-items:center;font-size:.7rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:#5b6b82;margin-bottom:.6rem}
.ar-h .n{background:#eef2f7;color:#334a68;border-radius:999px;padding:.08rem .5rem;font-size:.72rem}
.ar-arr{display:flex;align-items:center;justify-content:center;color:#9db3d4;font-size:1.4rem;font-weight:700}
.ar-it{padding:.5rem 0}
.ar-it+.ar-it{border-top:1px solid #f0f3f8}
.ar-it .r{display:flex;justify-content:space-between;align-items:center;gap:.5rem}
.ar-it .nm{font-weight:600;color:#0b2545;font-size:.88rem;line-height:1.3}
.ar-it .s{font-size:.77rem;color:#5b6b82;margin-top:.15rem;line-height:1.4}
.ar-bd{font-size:.66rem;font-weight:700;border-radius:999px;padding:.12rem .5rem;white-space:nowrap}
.ar-ly{display:flex;gap:.7rem;align-items:flex-start;padding:.5rem 0}
.ar-ly+.ar-ly{border-top:1px solid #dbe8f8}
.ar-ly .num{flex:none;width:24px;height:24px;border-radius:50%;background:#1f6feb;color:#fff;font-size:.75rem;font-weight:700;display:flex;align-items:center;justify-content:center}
.ar-ly .nm{font-weight:600;color:#0b2545;font-size:.88rem;line-height:1.3}
.ar-ly .s{font-size:.77rem;color:#5b6b82;margin-top:.12rem;line-height:1.4}
.ar-empty{font-size:.8rem;color:#8a99ad;font-style:italic}
.ar-dec{display:grid;grid-template-columns:1fr 1fr;gap:.85rem;margin-bottom:.6rem}
.ar-dc{background:#fff;border:1px solid #e3e9f2;border-top:3px solid var(--c);border-radius:14px;padding:.9rem 1rem}
.ar-dc .ar-h{color:var(--c)}
.ar-di{font-size:.84rem;color:#1f2f46;line-height:1.45;padding:.4rem 0}
.ar-di+.ar-di{border-top:1px solid #f0f3f8}
.ar-di .d{color:#8a99ad;font-size:.74rem;margin-left:.3rem}
[class*="st-key-ar_diagram"]{background:#fff;border:1px solid #e3e9f2!important;border-radius:14px!important;padding:1rem!important;box-shadow:0 1px 2px rgba(16,42,84,.04);margin-bottom:1rem}
@media (max-width:900px){.ar-flow{grid-template-columns:1fr}.ar-arr{display:none}.ar-dec{grid-template-columns:1fr}}
</style>"""

TONE_COLOURS = {"green": ("#e7f6ec", "#1d6b3e"), "orange": ("#fff4e0", "#8a5300"), "blue": ("#eaf2ff", "#0f3f8c"),
                "red": ("#fdecec", "#a61b1b"), "violet": ("#f1ebff", "#6b3fd1"), "gray": ("#eef2f7", "#5b6b82")}


DIAGRAM_MODEL = "claude-sonnet-4-5"
DIAGRAM_STAGE = "@TEMP.CSHEATS_SALES_MONITORING.AT_DIAGRAM_UPLOADS"
DIAGRAM_STYLE = """digraph G { rankdir=LR; graph[fontname="Helvetica"];
  node[shape=box style="rounded,filled" fillcolor="#EAF2F8" color="#2E86C1" fontname="Helvetica"]; edge[color="#5D6D7E"];
  subgraph cluster_src { label="Sources"; style="rounded"; a[label="Source system\nwhat it holds"]; }
  subgraph cluster_sf { label="Snowflake"; style="rounded"; b[label="RAW → CURATED"]; }
  planned[label="Planned item" fillcolor="#FADBD8" color="#C0392B" style="rounded,filled,dashed"];
  a -> b; }"""


def _extract_dot(raw):
    """Pull a Graphviz digraph out of a model reply; None if it isn't one."""
    t = str(raw or "")
    try:
        t = json.loads(t) if t.startswith('"') else t
    except Exception:
        pass
    t = re.sub(r"^```[a-z]*\s*|\s*```$", "", t.strip(), flags=re.I)
    i, j = t.find("digraph"), t.rfind("}")
    if i < 0 or j < i:
        return None
    dot = t[i:j + 1]
    bare = re.sub(r'"(?:[^"\\]|\\.)*"', '""', dot)  # ignore braces inside quoted labels
    return dot if bare.count("{") == bare.count("}") else None


def generate_diagram(account_name, current_dot, description, image=None):
    """Draw (or redraw) the architecture as Graphviz DOT with Cortex AI, from a description and/or a photo of a drawing."""
    style = current_dot or DIAGRAM_STYLE
    task = ("Convert the hand-drawn architecture diagram in the attached image into a Graphviz DOT diagram. "
            "Keep every box, label and arrow you can read; do not invent components that are not in the drawing."
            if image is not None else
            "Draw the customer's data architecture as a Graphviz DOT diagram from the description below.")
    prompt = (f"{task}\nCustomer: {account_name}.\n"
              + (f"Extra instructions from the user: {description.strip()}\n" if description and description.strip() else "")
              + ("If there is a current diagram, apply the user's changes to it and keep everything else.\n" if current_dot else "")
              + "Match this visual style exactly (rankdir=LR, rounded filled boxes, clusters for Sources / Ingestion / "
                "Snowflake layers / Consumers, planned or not-yet-built items in red with a dashed border):\n"
              + style + "\nReply with ONLY the DOT code, starting with 'digraph' and nothing after the final '}'.")
    if image is None:
        rows = session.sql("SELECT AI_COMPLETE(?, ?) AS R", params=[DIAGRAM_MODEL, prompt]).collect()
    else:
        import io
        import uuid
        ext = (image.name.rsplit(".", 1)[-1] if "." in image.name else "png").lower()
        ext = ext if ext in {"png", "jpg", "jpeg", "webp", "gif"} else "png"
        rel = f"{OWNER}/{uuid.uuid4().hex}.{ext}"
        session.file.put_stream(io.BytesIO(image.getvalue()), f"{DIAGRAM_STAGE}/{rel}", auto_compress=False, overwrite=True)
        session.sql(f"ALTER STAGE {DIAGRAM_STAGE[1:]} REFRESH").collect()
        rows = session.sql("SELECT AI_COMPLETE(?, ?, TO_FILE(?, ?)) AS R",
                           params=[DIAGRAM_MODEL, prompt, DIAGRAM_STAGE, rel]).collect()
    return _extract_dot(rows[0]["R"] if rows else None)


def save_diagram(account_id, dot):
    """Save a new diagram; the previous one is kept in DIAGRAM_DOT_PREV so it can be restored."""
    session.sql(
        f"""MERGE INTO {base_table('ARCHITECTURE')} t USING (SELECT ? o, ? a, ? d) s
            ON t.tracker_owner = s.o AND t.account_id = s.a
            WHEN MATCHED THEN UPDATE SET diagram_dot_prev = t.diagram_dot, diagram_prev_generated_at = t.diagram_generated_at,
              diagram_dot = s.d, diagram_generated_at = CURRENT_TIMESTAMP(), update_source = 'manual', last_updated_at = CURRENT_TIMESTAMP()
            WHEN NOT MATCHED THEN INSERT (tracker_owner, account_id, diagram_dot, diagram_generated_at, update_source, last_updated_at)
              VALUES (s.o, s.a, s.d, CURRENT_TIMESTAMP(), 'manual', CURRENT_TIMESTAMP())""",
        params=[OWNER, account_id, dot]).collect()
    q.clear()


def restore_diagram(account_id):
    session.sql(
        f"""UPDATE {base_table('ARCHITECTURE')} SET diagram_dot = diagram_dot_prev, diagram_dot_prev = diagram_dot,
              diagram_generated_at = diagram_prev_generated_at, diagram_prev_generated_at = diagram_generated_at,
              update_source = 'manual', last_updated_at = CURRENT_TIMESTAMP()
            WHERE tracker_owner = ? AND account_id = ? AND diagram_dot_prev IS NOT NULL""",
        params=[OWNER, account_id]).collect()
    q.clear()


@st.dialog("Edit architecture diagram", width="large")
def _diagram_dialog(account_id, account_name, current_dot, has_prev):
    i18n.ensure(["Edit architecture diagram", "Describe it", "Upload a drawing", "Describe the architecture or the changes you want",
                 "Photo of a drawn diagram", "Anything to add or fix? (optional)", "Generate preview", "Save diagram", "Cancel",
                 "Restore previous diagram", "Preview", "Drawing the diagram…", "Couldn't turn that into a diagram. Try adding more detail.",
                 "Cortex AI draws the diagram; check the preview before saving. The current diagram is kept so you can restore it."])
    key = f"diag_prev_{account_id}"
    how = st.segmented_control("How", ["Describe it", "Upload a drawing"], default="Describe it", key=f"diag_how_{account_id}",
                               label_visibility="collapsed") or "Describe it"
    image = None
    if how == "Describe it":
        desc = st.text_area("Describe the architecture or the changes you want", key=f"diag_desc_{account_id}", height=160,
                            placeholder="e.g. Salesforce and Genesys load into Snowflake via Fivetran; dbt builds RAW → CURATED → MART; "
                                        "Power BI and a Streamlit app read the marts. Add Kafka as a planned source.")
    else:
        image = st.file_uploader("Photo of a drawn diagram", type=["png", "jpg", "jpeg", "webp", "gif"], key=f"diag_img_{account_id}")
        if image is not None:
            st.image(image, width=360)
        desc = st.text_input("Anything to add or fix? (optional)", key=f"diag_note_{account_id}",
                             placeholder="e.g. the box on the right is Power BI")
    st.caption("Cortex AI draws the diagram; check the preview before saving. The current diagram is kept so you can restore it.")
    ready = bool(image is not None or (desc or "").strip())
    if st.button("Generate preview", type="primary", disabled=not ready or not CAN_EDIT, key=f"diag_gen_{account_id}"):
        with st.spinner("Drawing the diagram…"):
            try:
                dot = generate_diagram(account_name, current_dot, desc, image)
            except Exception as e:
                dot = None
                print(f"diagram generation failed: {e}")
        if dot:
            st.session_state[key] = dot
        else:
            st.session_state.pop(key, None)
            st.error("Couldn't turn that into a diagram. Try adding more detail.")
    dot = st.session_state.get(key)
    if dot:
        st.markdown("**Preview**")
        st.graphviz_chart(dot, use_container_width=True)
    b1, b2, b3 = st.columns(3)
    if b1.button("Save diagram", type="primary", use_container_width=True, disabled=not dot or not CAN_EDIT, key=f"diag_save_{account_id}"):
        save_diagram(account_id, dot)
        st.session_state.pop(key, None)
        st.toast("Diagram saved.", icon="✅")
        st.rerun()
    if has_prev and b2.button("Restore previous diagram", use_container_width=True, disabled=not CAN_EDIT, key=f"diag_restore_{account_id}"):
        restore_diagram(account_id)
        st.session_state.pop(key, None)
        st.toast("Previous diagram restored.", icon="↩️")
        st.rerun()
    if b3.button("Cancel", use_container_width=True, key=f"diag_cancel_{account_id}"):
        st.session_state.pop(key, None)
        st.rerun()


def diagram_edit_button(account_id, account_name, current_dot, has_prev):
    if st.button("✏️ Edit diagram", key=f"diag_edit_{account_id}", disabled=not CAN_EDIT):
        st.session_state.pop(f"diag_prev_{account_id}", None)
        _diagram_dialog(account_id, account_name, current_dot or None, has_prev)


def render_architecture_details(row, src_all, pl, dec):
    st.markdown(PULSE_CSS + ARCH_CSS, unsafe_allow_html=True)
    summary = strip_markers(row.get("SUMMARY"))
    src_all = src_all.assign(DIRECTION=src_all["DIRECTION"].map(norm_direction),
                             STATUS=src_all["STATUS"].map(norm_status)) if not src_all.empty else src_all
    inbound = src_all[src_all["DIRECTION"].isin(["Inbound", "Bidirectional"])] if not src_all.empty else src_all
    outbound = src_all[src_all["DIRECTION"].isin(["Outbound", "Bidirectional"])] if not src_all.empty else src_all
    live = lambda f: int((f["STATUS"].map(lambda v: text(v).lower()) == "live").sum()) if not f.empty else 0

    groups = {"now": [], "open": [], "past": []}
    for _, d in dec.iterrows():
        group, body = split_decision(strip_markers(d["DECISION"]))
        groups[group].append((pd.to_datetime(d.get("DECIDED_ON"), errors="coerce"), body))

    # 1. Headline numbers
    tiles = [
        ("Sources in", len(inbound), f"{live(inbound)} live", "#1f6feb"),
        ("Consumers out", len(outbound), f"{live(outbound)} live", "#6b3fd1"),
        ("Pipeline layers", len(pl), "inside Snowflake", "#0b2545"),
        ("Decisions in place", len(groups["now"]), "agreed approach", TIER_COLOUR["green"]),
        ("Still to decide", len(groups["open"]), "open questions", TIER_COLOUR["amber"]),
    ]
    st.markdown('<div class="pl-kpis">' + "".join(
        f'<div class="pl-kpi" style="--c:{c}"><div class="k">{_h(k)}</div><div class="v">{_h(v)}</div>'
        f'<div class="s">{_h(s)}</div></div>' for k, v, s, c in tiles) + "</div>", unsafe_allow_html=True)

    # 2. Summary
    if summary:
        parts = re.split(r"(?<=[.!?])\s+", summary)
        st.markdown(f'<div class="ar-sum">{_h(" ".join(parts[:2]))}</div>', unsafe_allow_html=True)
        if len(parts) > 2:
            with st.expander("Full architecture summary"):
                st.markdown(" ".join(parts[2:]))

    # 3. Diagram
    dot, path = row.get("DIAGRAM_DOT"), row.get("DIAGRAM_STAGE_PATH")
    diagram_edit_button(row.get("_AID"), row.get("_NAME") or "", dot, bool(row.get("DIAGRAM_DOT_PREV")))
    if dot or path:
        with st.container(key="ar_diagram"):
            if dot:
                st.graphviz_chart(dot, use_container_width=True)
                updated = f" · Updated {fmt_date(row['DIAGRAM_GENERATED_AT'])}" if pd.notna(row.get("DIAGRAM_GENERATED_AT")) else ""
                st.caption("Dashed / red = planned, not yet implemented." + updated)
            if path:
                try:
                    st.image(session.file.get_stream(path).read())
                except Exception:
                    if not dot:
                        st.caption("The architecture image could not be loaded in this session.")

    # 4. How data flows
    def source_items(frame, empty):
        if frame.empty:
            return f'<div class="ar-empty">{empty}</div>'
        order = {"live": 0, "in progress": 1, "planned": 2, "discussed": 3, "discovered": 4, "abandoned": 6}
        frame = frame.assign(_o=frame["STATUS"].map(lambda v: order.get(text(v).lower(), 4))).sort_values(["_o", "SOURCE_NAME"])
        out = []
        for _, r in frame.iterrows():
            tone, word = STATUS_TONE.get(text(r.get("STATUS")).lower(), ("gray", human(r.get("STATUS"), "Unknown")))
            bg, fg = TONE_COLOURS.get(tone, TONE_COLOURS["gray"])
            how = human(r.get("INGESTION_PATTERN"), "")
            how = "" if how.upper().startswith("TBD") and len(how) <= 4 else how
            out.append(f'<div class="ar-it"><div class="r"><span class="nm">{_h(r["SOURCE_NAME"])}</span>'
                       f'<span class="ar-bd" style="background:{bg};color:{fg}">{_h(word)}</span></div>'
                       + (f'<div class="s">{_h(how)}</div>' if how else "") + "</div>")
        return "".join(out)

    layers = ""
    for i, (_, r) in enumerate(pl.iterrows(), 1):
        tool = strip_markers(r.get("TOOLING")) if pd.notna(r.get("TOOLING")) else ""
        purpose = strip_markers(r.get("PURPOSE")) or ""
        sub = " · ".join(x for x in (purpose, tool) if x)
        layers += (f'<div class="ar-ly"><div class="num">{i}</div><div><div class="nm">{_h(r["LAYER"])}</div>'
                   + (f'<div class="s">{_h(sub)}</div>' if sub else "") + "</div></div>")
    layers = layers or '<div class="ar-empty">No transformation layers captured yet.</div>'
    st.markdown(_section("How data flows", "#1f6feb"), unsafe_allow_html=True)
    st.markdown(
        '<div class="ar-flow">'
        f'<div class="ar-col"><div class="ar-h">Sources in<span class="n">{len(inbound)}</span></div>'
        f'{source_items(inbound, "No inbound sources captured yet.")}</div><div class="ar-arr">›</div>'
        f'<div class="ar-col mid"><div class="ar-h">Inside Snowflake<span class="n">{len(pl)}</span></div>{layers}</div>'
        '<div class="ar-arr">›</div>'
        f'<div class="ar-col"><div class="ar-h">Consumers out<span class="n">{len(outbound)}</span></div>'
        f'{source_items(outbound, "No consumers captured yet.")}</div></div>', unsafe_allow_html=True)

    # 5. Decisions
    if not dec.empty:
        st.markdown(_section("Architecture decisions", "#1f6feb"), unsafe_allow_html=True)

        def items(group, empty):
            if not group:
                return f'<div class="ar-empty">{empty}</div>'
            return "".join(f'<div class="ar-di">{_h(body)}' + (f'<span class="d">{when:%d %b}</span>' if pd.notna(when) else "")
                           + "</div>" for when, body in group)
        st.markdown(
            '<div class="ar-dec">'
            f'<div class="ar-dc" style="--c:{TIER_COLOUR["green"]}"><div class="ar-h">In place<span class="n">{len(groups["now"])}</span></div>{items(groups["now"], "None recorded.")}</div>'
            f'<div class="ar-dc" style="--c:{TIER_COLOUR["amber"]}"><div class="ar-h">Still to decide<span class="n">{len(groups["open"])}</span></div>{items(groups["open"], "Nothing open.")}</div>'
            "</div>", unsafe_allow_html=True)
        if groups["past"]:
            with st.expander(f"Earlier approaches, no longer used ({len(groups['past'])})"):
                for when, body in groups["past"]:
                    st.markdown(f"- {body}" + (f" :gray[({when:%d %b})]" if pd.notna(when) else ""))

    # 6. Source details
    profiled = [r for _, r in src_all.iterrows() if as_object(r.get("PROFILE"))] if not src_all.empty else []
    if profiled:
        st.markdown(_section("Source details", "#1f6feb"), unsafe_allow_html=True)
        names = [r["SOURCE_NAME"] for r in profiled]
        pick = st.selectbox("Pick a source to see its data contents and readiness", names,
                            key=f"src_profile_{row.get('_AID', '')}")
        profile = as_object(next(r for r in profiled if r["SOURCE_NAME"] == pick).get("PROFILE"))
        with st.container(border=True):
            for key, label in SOURCE_SECTIONS:
                if profile.get(key):
                    st.markdown(f"**{label}**")
                    render_facts(profile[key])


def render_decisions(frame):
    _bullets(
        (f"**{fmt_date(d.get('DECIDED_ON'))}** — " if pd.notna(d.get("DECIDED_ON")) else "") + clean(d["DECISION"])
        for _, d in frame.iterrows()
    )


def source_table(frame):
    out = frame.drop(columns=["PROFILE"], errors="ignore").copy()
    for col in ("DATA_TYPE", "DIRECTION", "INGESTION_PATTERN", "STATUS"):
        if col in out.columns:
            out[col] = out[col].map(lambda v: human(v, ""))
    if "NOTES" in out.columns:
        out["NOTES"] = out["NOTES"].map(clean)
    return out


def source_columns(name_label, pattern_label):
    return {
        "SOURCE_NAME": st.column_config.TextColumn(name_label),
        "DATA_TYPE": st.column_config.TextColumn("Data type"),
        "DIRECTION": st.column_config.TextColumn("Direction"),
        "INGESTION_PATTERN": st.column_config.TextColumn(pattern_label),
        "STATUS": st.column_config.TextColumn("Status"),
        "NOTES": st.column_config.TextColumn("Notes", width="large"),
    }


def render_key_dates(meeting_id):
    dates = q(f"SELECT date_value, date_label FROM {table('MEETING_KEY_DATE')} "
              "WHERE meeting_id=? ORDER BY date_value", [meeting_id])
    if not dates.empty:
        st.markdown("**Key dates**")
        _bullets(f"**{fmt_date(d['DATE_VALUE'])}** — {clean(d['DATE_LABEL'])}" for _, d in dates.iterrows())


MEETING_CSS = """<style>
.mt-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.85rem;margin:.2rem 0 1.2rem}
.mt-mo{font-size:.7rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#5b6b82;margin:1.2rem 0 .6rem}
[class*="st-key-mtg_"]{background:#fff;border:1px solid #e3e9f2!important;border-radius:14px!important;box-shadow:0 1px 2px rgba(16,42,84,.04);padding:1rem 1.1rem!important;margin-bottom:.4rem}
.mt-hd{display:flex;gap:.95rem;align-items:flex-start}
.mt-date{flex:none;width:54px;text-align:center;border-radius:12px;background:linear-gradient(135deg,#0b2545,#13407a);color:#fff;padding:.4rem 0}
.mt-date .d{font-size:1.3rem;font-weight:800;line-height:1.1}
.mt-date .m{font-size:.62rem;font-weight:700;letter-spacing:.08em;color:#b9cdea}
.mt-tt{flex:1;min-width:0}
.mt-tt .t{font-weight:700;color:#0b2545;font-size:1.02rem;line-height:1.3}
.mt-ch{display:flex;flex-wrap:wrap;gap:.35rem;margin-top:.4rem}
.mt-c{font-size:.7rem;font-weight:600;border-radius:999px;padding:.12rem .55rem;background:#eef2f7;color:#334a68}
.mt-c.sf{background:#eaf2ff;color:#0f3f8c}
.mt-c.cu{background:#f3f5f9;color:#5b6b82}
.mt-sum{font-size:.9rem;line-height:1.55;color:#1f2f46;margin:.7rem 0 .3rem}
.mt-tp{display:flex;gap:.6rem;padding:.4rem 0;font-size:.86rem;line-height:1.45;color:#1f2f46}
.mt-tp+.mt-tp{border-top:1px solid #f0f3f8}
.mt-tp b{color:#0b2545}
.mt-tp i{flex:none;width:7px;height:7px;border-radius:50%;background:#1f6feb;margin-top:.5rem}
.mt-lb{font-size:.68rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:#5b6b82;margin:.8rem 0 .3rem}
@media (max-width:900px){.mt-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>"""


def _meeting_payload(r):
    nr = r.get("NOTES_RICH")
    if nr is not None and (isinstance(nr, dict) or (isinstance(nr, str) and nr.strip())):
        try:
            return nr if isinstance(nr, dict) else json.loads(nr)
        except Exception:
            return None
    return None


def render_meetings_tab(mtg, aid):
    st.markdown(PULSE_CSS + MEETING_CSS, unsafe_allow_html=True)
    is_manual = mtg["MEETING_ID"].astype(str).str.startswith("manual:")  # added in the app (skill rows may also say source='manual')
    n_manual = int(is_manual.sum())
    att = q(f"SELECT attachment_id, meeting_id, kind, name, url, mime, content_b64 FROM {table('MEETING_ATTACHMENT')} "
            "WHERE account_id = ? ORDER BY added_at", [aid]) if n_manual else pd.DataFrame()
    att_by = {}
    for a in (att.to_dict("records") if not att.empty else []):
        att_by.setdefault(a["MEETING_ID"], []).append(a)
    dates = pd.to_datetime(mtg["MEETING_DATE"], errors="coerce")
    today = pd.Timestamp.today().normalize()
    valid = dates.dropna().sort_values()
    last = valid.max() if len(valid) else None
    gaps = valid.diff().dt.days.dropna() if len(valid) > 1 else []
    tiles = [
        ("Meetings", len(mtg), (f"{n_manual} added manually" if n_manual else "captured from Gong"), "#0b2545"),
        ("Last 30 days", int((dates >= today - pd.Timedelta(days=30)).sum()), "meetings held", "#1f6feb"),
        ("Last meeting", f"{last:%d %b}" if last is not None else "—",
         f"{(today - last).days} days ago" if last is not None else "", "#6b3fd1"),
        ("Typical cadence", f"{gaps.mean():.0f} days" if len(gaps) else "—", "between meetings", "#5b6b82"),
    ]
    st.markdown('<div class="mt-kpis">' + "".join(
        f'<div class="pl-kpi" style="--c:{c}"><div class="k">{_h(k)}</div><div class="v">{_h(v)}</div>'
        f'<div class="s">{_h(s)}</div></div>' for k, v, s, c in tiles) + "</div>", unsafe_allow_html=True)

    if st.button("＋ Add meeting", key=f"add_mtg_btn_{aid}", disabled=not CAN_EDIT):
        _add_meeting_dialog(aid)

    month = None
    for idx, (_, r) in enumerate(mtg.iterrows()):
        when = pd.to_datetime(r["MEETING_DATE"], errors="coerce")
        if pd.notna(when) and when.strftime("%B %Y") != month:
            month = when.strftime("%B %Y")
            st.markdown(f'<div class="mt-mo">{month}</div>', unsafe_allow_html=True)
        data = _meeting_payload(r)
        v1 = bool(data and data.get("schema") == "meeting_gong_v1")
        att = (data.get("attendees") or {}) if v1 else {}
        sf, cust = list(att.get("snowflake", []) or []), list(att.get("customer", []) or [])
        manual = str(r["MEETING_ID"]).startswith("manual:")
        files = att_by.get(r["MEETING_ID"], [])
        chips = '<span class="mt-c">Manual</span>' if manual else ""
        if manual and (data or {}).get("recorded_in_gong"):
            chips += '<span class="mt-c">Recorded by Gong</span>'
        if files:
            chips += f'<span class="mt-c">{len(files)} attachment{"s" if len(files) != 1 else ""}</span>'
        if v1 and data.get("duration_min"):
            chips += f'<span class="mt-c">{_h(data["duration_min"])} min</span>'
        chips += "".join(f'<span class="mt-c sf">{_h(n)}</span>' for n in sf[:3]) + (f'<span class="mt-c sf">+{len(sf) - 3}</span>' if len(sf) > 3 else "")
        chips += "".join(f'<span class="mt-c cu">{_h(n)}</span>' for n in cust[:4]) + (f'<span class="mt-c cu">+{len(cust) - 4}</span>' if len(cust) > 4 else "")
        if v1:
            summ = data.get("summary")
            text = clean(summ) if isinstance(summ, str) else " ".join(clean(s) for s in (summ or []))
        else:
            text = clean(r.get("SHORT_SUMMARY") or "")
        if manual:
            text = str(r.get("SHORT_SUMMARY") or "")
        parts = re.split(r"(?<=[.!?])\s+", text.strip()) if text and not manual else []
        preview, rest = " ".join(parts[:2]), " ".join(parts[2:])
        day, mon = (f"{when:%d}", f"{when:%b}".upper()) if pd.notna(when) else ("—", "")
        with st.container(key=f"mtg_{r['MEETING_ID']}"):
            st.markdown(
                f'<div class="mt-hd"><div class="mt-date"><div class="d">{day}</div><div class="m">{mon}</div></div>'
                f'<div class="mt-tt"><div class="t">{_h(r["TITLE"] or "Meeting")}</div><div class="mt-ch">{chips}</div></div></div>'
                + (f'<div class="mt-sum">{_h(preview)}</div>' if preview else ""), unsafe_allow_html=True)
            if manual:
                with st.expander("Notes" + (f" · {len(files)} attachment{'s' if len(files) != 1 else ''}" if files else ""), expanded=(idx == 0)):
                    if text.strip():
                        st.text(text)
                    render_attachments(files)
                continue
            topics = (data.get("topics") or []) if v1 else []
            steps = (data.get("my_next_steps") or []) if v1 else []
            dm = q(f"SELECT decision, decided_on FROM {table('ARCHITECTURE_DECISION')} WHERE source_meeting_id=? ORDER BY decided_on", [r["MEETING_ID"]])
            bits = [f"{len(topics)} topic{'s' if len(topics) != 1 else ''}" if topics else "",
                    f"{len(steps)} next step{'s' if len(steps) != 1 else ''}" if steps else "",
                    f"{len(dm)} decision{'s' if len(dm) != 1 else ''}" if not dm.empty else ""]
            label = "Details" + (" · " + " · ".join(b for b in bits if b) if any(bits) else "")
            kd = q(f"SELECT 1 FROM {table('MEETING_KEY_DATE')} WHERE meeting_id=? LIMIT 1", [r["MEETING_ID"]])
            if rest or topics or steps or not dm.empty or not kd.empty or (not v1 and (r.get("PROGRESSION_UPDATE") or r.get("IMPLEMENTATION_NOTES"))):
                with st.expander(label, expanded=(idx == 0)):
                    if rest:
                        st.markdown(f'<div class="mt-sum" style="margin-top:0">{_h(rest)}</div>', unsafe_allow_html=True)
                    if topics:
                        rows = ""
                        for t in topics:
                            t = clean(t)
                            if not t:
                                continue
                            head, body = (t.split(": ", 1) if ": " in t else ("", t))
                            rows += f'<div class="mt-tp"><i></i><div>{"<b>" + _h(head) + "</b> — " if head else ""}{_h(body)}</div></div>'
                        st.markdown('<div class="mt-lb">Topics discussed</div>' + rows, unsafe_allow_html=True)
                    if steps:
                        st.markdown('<div class="mt-lb">My next steps</div>', unsafe_allow_html=True)
                        _render_step_checklist(r["MEETING_ID"], steps, "mtg")
                    if not v1:
                        for key, lab in (("PROGRESSION_UPDATE", "Progression update"), ("IMPLEMENTATION_NOTES", "Implementation notes")):
                            if r.get(key):
                                st.markdown(f'<div class="mt-lb">{lab}</div>', unsafe_allow_html=True)
                                st.markdown(clean(r[key]))
                    render_key_dates(r["MEETING_ID"])
                    if not dm.empty:
                        st.markdown('<div class="mt-lb">Architecture decisions from this meeting</div>', unsafe_allow_html=True)
                        render_decisions(dm)


EMAIL_DIRECTION = {"sent_by_owner": ("Sent by you", "sf"), "snowflake_colleague": ("Snowflake colleague", "sf"),
                   "customer_or_partner": ("Customer / partner", "cu")}


def render_emails_tab(rows, closed):
    st.markdown(PULSE_CSS + MEETING_CSS, unsafe_allow_html=True)
    today = pd.Timestamp.today().normalize()
    parsed = []
    for sent, mid, syn, src in rows:
        when = pd.to_datetime(sent or (src.get("email") or {}).get("sent_at") or src.get("meeting_date"), errors="coerce", utc=True)
        parsed.append(when.tz_localize(None) if pd.notna(when) else pd.NaT)
    items = []
    for (sent, mid, syn, src), when in zip(rows, parsed):
        info = src.get("email") or {}
        done = [clean(a["RECOMMENDATION"]) for _, a in closed.iterrows()
                if any(isinstance(e, dict) and e.get("meeting_id") == mid for e in as_object(a["SOURCE_SIGNALS"]).get("evidence", []))]
        commits = [c for c in syn.get("commitments", []) if isinstance(c, dict) and OWNER_NAME.lower() in str(c.get("owner_name") or "").lower()]
        items.append((when, mid, info, done, commits))
    dates = pd.Series([i[0] for i in items])
    sent_by_you = sum(1 for i in items if i[2].get("direction") == "sent_by_owner")
    tiles = [
        ("Emails", len(items), "captured from Gong", "#0b2545"),
        ("Last 30 days", int((dates >= today - pd.Timedelta(days=30)).sum()), "emails", "#1f6feb"),
        ("Sent by you", sent_by_you, f"{len(items) - sent_by_you} from others", "#6b3fd1"),
        ("Actions closed", sum(len(i[3]) for i in items), "completed by email", TIER_COLOUR["green"]),
    ]
    st.markdown('<div class="mt-kpis">' + "".join(
        f'<div class="pl-kpi" style="--c:{c}"><div class="k">{_h(k)}</div><div class="v">{_h(v)}</div>'
        f'<div class="s">{_h(s)}</div></div>' for k, v, s, c in tiles) + "</div>", unsafe_allow_html=True)

    month = None
    for idx, (when, mid, info, done, commits) in enumerate(items):
        if pd.notna(when) and when.strftime("%B %Y") != month:
            month = when.strftime("%B %Y")
            st.markdown(f'<div class="mt-mo">{month}</div>', unsafe_allow_html=True)
        dlabel, tone = EMAIL_DIRECTION.get(info.get("direction"), ("Unknown direction", "cu"))
        parts = re.split(r"(?<=[.!?])\s+", clean(info.get("recap") or "").strip()) if info.get("recap") else []
        preview, rest = " ".join(parts[:2]), " ".join(parts[2:])
        chips = f'<span class="mt-c {tone}">{_h(dlabel)}</span><span class="mt-c">{_h(info.get("sender") or "unknown sender")}</span>'
        if done:
            chips += f'<span class="mt-c" style="background:#e7f6ec;color:#1d6b3e">✓ {len(done)} action{"s" if len(done) != 1 else ""} closed</span>'
        if commits:
            chips += f'<span class="mt-c" style="background:#fff4e0;color:#8a5300">{len(commits)} follow-up{"s" if len(commits) != 1 else ""}</span>'
        day, mon = (f"{when:%d}", f"{when:%b}".upper()) if pd.notna(when) else ("—", "")
        with st.container(key=f"mtg_email_{idx}"):
            st.markdown(
                f'<div class="mt-hd"><div class="mt-date"><div class="d">{day}</div><div class="m">{mon}</div></div>'
                f'<div class="mt-tt"><div class="t">{_h(info.get("subject") or "Email")}</div><div class="mt-ch">{chips}</div></div></div>'
                + (f'<div class="mt-sum">{_h(preview)}</div>' if preview else ""), unsafe_allow_html=True)
            if rest or done or commits:
                bits = [f"{len(done)} closed" if done else "", f"{len(commits)} follow-up{'s' if len(commits) != 1 else ''}" if commits else ""]
                with st.expander("Details" + (" · " + " · ".join(b for b in bits if b) if any(bits) else ""), expanded=(idx == 0)):
                    if rest:
                        st.markdown(f'<div class="mt-sum" style="margin-top:0">{_h(rest)}</div>', unsafe_allow_html=True)
                    if done:
                        st.markdown('<div class="mt-lb">Action items completed by this email</div>' + "".join(
                            f'<div class="mt-tp"><i style="background:#2e9e5b"></i><div>{_h(t)}</div></div>' for t in done), unsafe_allow_html=True)
                    if commits:
                        st.markdown(f'<div class="mt-lb">Follow-ups for {_h(OWNER_NAME)}</div>' + "".join(
                            f'<div class="mt-tp"><i style="background:#e39b21"></i><div>{_h(clean(c.get("text", "")))}</div></div>' for c in commits),
                            unsafe_allow_html=True)


def patch_label(t):
    """Salesforce territory (e.g. AUAcq_SouthENT_P2) -> 'AU · Enterprise · P2'."""
    if not isinstance(t, str) or not t.strip():
        return None
    low = t.lower()
    seg = ("PubSec" if "pubsec" in low else "Majors" if "strategic" in low
           else "Enterprise" if re.search(r"ent(_|$)", low) else "Commercial" if "cml" in low else "")
    pr = re.search(r"_P(\d+)", t, re.I)
    return " · ".join(x for x in (t[:2].upper(), seg, f"P{pr.group(1)}" if pr else "") if x) or t


STAGE_COLOURS = ["#8aa4c8", "#5b8def", "#1f6feb", "#6b3fd1", "#2e9e5b"]
PF_CSS = """<style>
[class*="st-key-pf_chart"],[class*="st-key-pf_grid"]{background:#fff;border:1px solid #e3e9f2;border-radius:16px;padding:1rem 1.1rem;box-shadow:0 1px 2px rgba(16,42,84,.04),0 8px 24px rgba(16,42,84,.05)}
.pf-stages{margin-bottom:2rem}
.pf-cap{font-size:.7rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#5b6b82;margin:1.3rem 0 .6rem}
.pf-stages{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:.8rem}
.pf-st{background:#fff;border:1px solid #e3e9f2;border-top:4px solid var(--c);border-radius:14px;padding:.85rem .95rem;box-shadow:0 1px 2px rgba(16,42,84,.04)}
.pf-top{display:flex;align-items:center;justify-content:space-between;margin-bottom:.45rem}
.pf-h{display:flex;align-items:center;gap:.4rem;color:#0b2545;font-size:.95rem;white-space:nowrap}
.pf-n{flex:none;width:22px;height:22px;border-radius:50%;background:var(--c);color:#fff;font-size:.72rem;font-weight:700;display:flex;align-items:center;justify-content:center}
.pf-ar{color:#9aa8bd}
.pf-ct{background:#eef3fb;color:#0b2545;font-weight:700;font-size:.76rem;border-radius:999px;padding:.05rem .5rem}
.pf-d{font-size:.76rem;line-height:1.4;color:#5b6b82;margin:.4rem 0 .6rem;padding-bottom:.6rem;border-bottom:1px solid #eef2f8}
.pf-m{font-size:.84rem;line-height:1.35;color:#1f2f46;padding:.22rem 0}
.pf-m.none{color:#98a2b3}
@media (max-width:1100px){.pf-stages{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>"""


_BOARD_CSS = PF_CSS.replace("<style>", "").replace("</style>", "") + """
.pf-board{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:.8rem;font-family:inherit}
.pf-st{transition:box-shadow .15s,background .15s}
.pf-st.over{background:#f3f8ff;box-shadow:0 0 0 2px var(--c),0 8px 24px rgba(16,42,84,.12)}
.pf-list{min-height:56px}
.pf-m{border-radius:8px;padding:.3rem .45rem;margin:0 -.45rem}
.pf-m.can{cursor:grab}
.pf-m.can:hover{background:#eef3fb}
.pf-m.drag{opacity:.4}
.pf-hint{font-size:.7rem;color:#8a97ab;margin-top:.5rem}
@media (max-width:1100px){.pf-board{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""
_BOARD_JS = """
export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector('.pf-board');
  root.innerHTML = '';
  let from = null;
  data.stages.forEach((s, i) => {
    const card = document.createElement('div');
    card.className = 'pf-st';
    card.style.setProperty('--c', s.colour);
    card.innerHTML = '<div class="pf-top"><span class="pf-n"></span><span class="pf-ct"></span></div>'
      + '<div class="pf-h"><b></b><span class="pf-ar"></span></div><div class="pf-d"></div><div class="pf-list"></div>';
    card.querySelector('.pf-n').textContent = i + 1;
    card.querySelector('.pf-ct').textContent = s.members.length;
    card.querySelector('b').textContent = s.name;
    card.querySelector('.pf-ar').textContent = i < data.stages.length - 1 ? '→' : '';
    card.querySelector('.pf-d').textContent = s.definition;
    const list = card.querySelector('.pf-list');
    const fill = () => {
      if (!list.children.length) {
        const e = document.createElement('div'); e.className = 'pf-m none pf-empty'; e.textContent = '—'; list.appendChild(e);
      }
      card.querySelector('.pf-ct').textContent = list.querySelectorAll('.pf-m:not(.pf-empty)').length;
    };
    s.members.forEach((m) => {
      const chip = document.createElement('div');
      chip.className = 'pf-m' + (data.can_edit ? ' can' : '');
      chip.dataset.id = m.id;
      chip.textContent = m.icon + ' ' + m.name;
      if (data.can_edit) {
        chip.draggable = true;
        chip.addEventListener('dragstart', (e) => { from = { id: m.id, card, chip }; e.dataTransfer.setData('text/plain', m.id); e.dataTransfer.effectAllowed = 'move'; setTimeout(() => chip.classList.add('drag'), 0); });
        chip.addEventListener('dragend', () => chip.classList.remove('drag'));
      }
      list.appendChild(chip);
    });
    fill();
    if (data.can_edit) {
      card.addEventListener('dragover', (e) => { e.preventDefault(); card.classList.add('over'); });
      card.addEventListener('dragleave', (e) => { if (!card.contains(e.relatedTarget)) card.classList.remove('over'); });
      card.addEventListener('drop', (e) => {
        e.preventDefault(); card.classList.remove('over');
        if (!from || from.card === card) return;
        const empty = list.querySelector('.pf-empty'); if (empty) empty.remove();
        const oldList = from.card.querySelector('.pf-list');
        list.appendChild(from.chip);
        fill();
        from.card.querySelector('.pf-ct').textContent = oldList.querySelectorAll('.pf-m:not(.pf-empty)').length;
        if (!oldList.children.length) { const e2 = document.createElement('div'); e2.className = 'pf-m none pf-empty'; e2.textContent = '—'; oldList.appendChild(e2); }
        setTriggerValue('moved', { account_id: from.id, stage: s.key, n: Date.now() });
        from = null;
      });
    }
    root.appendChild(card);
  });
}
"""
stage_board = st.components.v2.component("stage_board", html='<div class="pf-board"></div>', css=_BOARD_CSS, js=_BOARD_JS)



OVERVIEW_CSS = """<style>
.ov-facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.7rem;margin:.2rem 0 1.1rem}
.ov-f{background:#fff;border:1px solid #e3e9f2;border-radius:12px;padding:.65rem .85rem}
.ov-f .k{font-size:.64rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:#5b6b82}
.ov-f .v{font-size:1rem;font-weight:700;color:#0b2545;margin-top:.15rem;line-height:1.3}
.ov-about{background:#fff;border:1px solid #e3e9f2;border-left:4px solid #1f6feb;border-radius:14px;padding:.95rem 1.15rem;font-size:.93rem;line-height:1.6;color:#1f2f46}
.ov-cg{display:grid;grid-template-columns:repeat(auto-fill,minmax(310px,1fr));gap:.8rem}
.ov-c{display:flex;gap:.8rem;align-items:flex-start;background:#fff;border:1px solid #e3e9f2;border-radius:14px;padding:.85rem 1rem;box-shadow:0 1px 2px rgba(16,42,84,.04)}
.ov-c.p{border-color:#b7d0fb;background:linear-gradient(180deg,#f5f9ff,#fff)}
.ov-av{flex:none;width:40px;height:40px;border-radius:50%;background:linear-gradient(135deg,#13407a,#1f6feb);color:#fff;font-weight:700;font-size:.85rem;display:flex;align-items:center;justify-content:center}
.ov-c .n{font-weight:700;color:#0b2545;font-size:.95rem;line-height:1.3}
.ov-c .r{font-size:.84rem;color:#334a68;margin-top:.1rem;line-height:1.35}
.ov-c .t{font-size:.78rem;color:#6b7b92;margin-top:.35rem;line-height:1.4}
</style>"""


_EMAIL_RE = re.compile(r"[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']+")


def save_contact(aid, name, role, email, notes, primary, old_name=None):
    """Add or edit one key contact (manual). Renaming keeps the same row. Only one primary sponsor per account."""
    me = viewer_login()
    if primary:
        session.sql(f"UPDATE {base_table('CONTACT')} SET is_primary = FALSE WHERE tracker_owner = ? AND account_id = ? AND name <> ?",
                    params=[OWNER, aid, name]).collect()
    session.sql(
        f"""MERGE INTO {base_table('CONTACT')} t USING (SELECT ? o, ? a, ? old, ? n) s
            ON t.tracker_owner = s.o AND t.account_id = s.a AND t.name = COALESCE(s.old, s.n)
            WHEN MATCHED THEN UPDATE SET name = s.n, role = ?, email = ?, email_source = IFF(? IS NULL, NULL, 'manual'), notes = ?,
              is_primary = ?, update_source = 'manual', last_updated_at = CURRENT_TIMESTAMP()
            WHEN NOT MATCHED THEN INSERT (tracker_owner, account_id, name, role, email, email_source, notes, is_primary, update_source, last_updated_at)
              VALUES (s.o, s.a, s.n, ?, ?, IFF(? IS NULL, NULL, 'manual'), ?, ?, 'manual', CURRENT_TIMESTAMP())""",
        params=[OWNER, aid, old_name, name, role, email, email, notes, bool(primary),
                role, email, email, notes, bool(primary)]).collect()
    q.clear()
    return me


def delete_contact(aid, name):
    session.sql(f"DELETE FROM {base_table('CONTACT')} WHERE tracker_owner = ? AND account_id = ? AND name = ?",
                params=[OWNER, aid, name]).collect()
    q.clear()


@st.dialog("Key contact", width="large")
def _contact_dialog(aid, contacts, editing=False):
    i18n.ensure(["Key contact", "Contact to edit", "Name", "Role / title", "Email (optional)", "Notes (optional)",
                 "Primary sponsor", "Save contact", "Delete contact", "Cancel", "That doesn't look like an email address.",
                 "A contact with that name already exists on this account.", "Only add an email you know is correct."])
    rows = contacts.to_dict("records") if contacts is not None and not contacts.empty else []
    cur = {}
    if editing and rows:
        names = [r["NAME"] for r in rows]
        pick = st.selectbox("Contact to edit", names, key=f"ct_pick_{aid}")
        cur = next(r for r in rows if r["NAME"] == pick)
    k = f"{aid}_{cur.get('NAME', '__new__')}"
    val = lambda c: "" if cur.get(c) is None or (not isinstance(cur.get(c), str) and pd.isna(cur.get(c))) else str(cur.get(c))
    name = st.text_input("Name", value=val("NAME"), key=f"ct_name_{k}").strip()
    c1, c2 = st.columns(2)
    role = c1.text_input("Role / title", value=val("ROLE"), key=f"ct_role_{k}").strip()
    email = c2.text_input("Email (optional)", value=val("EMAIL"), key=f"ct_email_{k}", help="Only add an email you know is correct.").strip().lower()
    notes = st.text_area("Notes (optional)", value=val("NOTES"), key=f"ct_notes_{k}", height=90).strip()
    primary = st.checkbox("Primary sponsor", value=bool(cur.get("IS_PRIMARY")), key=f"ct_pri_{k}")
    bad_email = bool(email) and not _EMAIL_RE.fullmatch(email)
    clash = bool(name) and name != cur.get("NAME") and any(r["NAME"].strip().lower() == name.lower() for r in rows)
    if bad_email:
        st.warning("That doesn't look like an email address.")
    if clash:
        st.warning("A contact with that name already exists on this account.")
    b1, b2, b3 = st.columns(3)
    if b1.button("Save contact", type="primary", use_container_width=True, key=f"ct_save_{k}",
                 disabled=not CAN_EDIT or not name or bad_email or clash):
        save_contact(aid, name, role or None, email or None, notes or None, primary, cur.get("NAME"))
        st.toast(f"{name} saved.", icon="✅")
        st.rerun()
    if cur and b2.button("Delete contact", use_container_width=True, key=f"ct_del_{k}", disabled=not CAN_EDIT):
        delete_contact(aid, cur["NAME"])
        st.toast(f"{cur['NAME']} removed.", icon="🗑️")
        st.rerun()
    if b3.button("Cancel", use_container_width=True, key=f"ct_cancel_{k}"):
        st.rerun()


def render_account_overview(acct, aid):
    st.markdown((PULSE_CSS + MEETING_CSS + OVERVIEW_CSS).replace("</style><style>", "\n"), unsafe_allow_html=True)
    ok = lambda x: pd.notna(x) and str(x).strip() not in ("", "None")
    where = " · ".join(str(x) for x in (acct.get("REGION"), acct.get("COUNTRY")) if ok(x))
    edition = " ".join(str(x) for x in (acct.get("SNOWFLAKE_EDITION"), acct.get("SNOWFLAKE_VERSION")) if ok(x))
    acv = acct.get("CAP1_CONTRACT_ACV")
    facts = [("Industry", acct.get("INDUSTRY") if ok(acct.get("INDUSTRY")) else ""),
             ("Region", where),
             ("Snowflake edition", edition),
             ("Contract ACV", money(float(acv)) if ok(acv) else ""),
             ("First contract", fmt_date(acct.get("FIRST_CONTRACT_START"), "")),
             ("Contract start", "" if ok(acct.get("FIRST_CONTRACT_START")) else fmt_date(acct.get("CONTRACT_START"), "")),
             ("Kickoff", fmt_date(acct.get("KICKOFF_DATE"), "")),
             ("Target go-live", fmt_date(acct.get("TARGET_GO_LIVE_DATE"), ""))]
    facts = [(k, v) for k, v in facts if v]
    if facts:
        st.markdown('<div class="ov-facts">' + "".join(
            f'<div class="ov-f"><div class="k">{_h(k)}</div><div class="v">{_h(v)}</div></div>' for k, v in facts) + "</div>", unsafe_allow_html=True)

    st.markdown(_section("About the company", "#1f6feb"), unsafe_allow_html=True)
    about = clean(acct.get("BUSINESS_DESCRIPTION"))
    st.markdown(f'<div class="ov-about">{_h(about)}</div>' if about else '<div class="wp-empty">Not described yet.</div>', unsafe_allow_html=True)

    contacts = q(f"SELECT * FROM {table('CONTACT')} "
                 f"WHERE account_id=? ORDER BY is_primary DESC, name", [aid])
    st.markdown(_section("Key contacts", "#6b3fd1", len(contacts) if not contacts.empty else None), unsafe_allow_html=True)
    a1, a2, _ = st.columns([1, 1, 4])
    if a1.button("＋ Add contact", key=f"ct_add_{aid}", disabled=not CAN_EDIT, use_container_width=True):
        _contact_dialog(aid, contacts, editing=False)
    if not contacts.empty and a2.button("✏️ Edit contacts", key=f"ct_edit_{aid}", disabled=not CAN_EDIT, use_container_width=True):
        _contact_dialog(aid, contacts, editing=True)
    if contacts.empty:
        st.markdown('<div class="wp-empty">No contacts captured yet.</div>', unsafe_allow_html=True)
        return
    cards = ""
    for _, c in contacts.iterrows():
        name = str(c["NAME"] or "")
        initials = "".join(w[0] for w in re.findall(r"[A-Za-z]+", name)[:2]).upper() or "?"
        primary = bool(c.get("IS_PRIMARY"))
        em = str(c.get("EMAIL") or "").strip() if pd.notna(c.get("EMAIL")) else ""
        em = em if re.fullmatch(r"[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']+", em) else ""
        note = contact_note(c.get("NOTES")) if pd.notna(c.get("NOTES")) else ""
        cards += (f'<div class="ov-c{" p" if primary else ""}"><div class="ov-av">{_h(initials)}</div><div><div class="n">{_h(name)}'
                  + (' <span class="mt-c sf" style="margin-left:.3rem">Primary sponsor</span>' if primary else "")
                  + f'</div><div class="r">{_h(val(c.get("ROLE"), ""))}</div>'
                  + (f'<div class="r"><a href="mailto:{_h(em)}" style="color:#11567F">{_h(em)}</a></div>' if em else "")
                  + (f'<div class="t">{_h(note)}</div>' if note else "") + "</div></div>")
    st.markdown(f'<div class="ov-cg">{cards}</div>', unsafe_allow_html=True)


def render_meeting(r, data):
    """Render a meeting_gong_v1 payload: Summary, Topics discussed, My next steps."""
    dur = data.get("duration_min")
    att = data.get("attendees") or {}
    sf = ", ".join(att.get("snowflake", []) or [])
    cust = ", ".join(att.get("customer", []) or [])
    meta = []
    if dur:
        meta.append(f"{dur} min")
    if sf:
        meta.append(f"Snowflake: {sf}")
    if cust:
        meta.append(f"Customer: {cust}")
    if meta:
        st.caption(" · ".join(meta))

    summ = data.get("summary")
    if summ:
        st.markdown("**Summary**")
        st.markdown(clean(summ) if isinstance(summ, str) else "\n".join(f"- {clean(s)}" for s in summ))

    topics = data.get("topics") or []
    if topics:
        st.markdown("**Topics discussed**")
        lines = []
        for t in topics:
            t = clean(t)
            if ": " in t:
                label, rest = t.split(": ", 1)
                lines.append(f"- **{label}** — {rest}")
            elif t:
                lines.append(f"- {t}")
        st.markdown("\n".join(lines))

    steps = data.get("my_next_steps") or []
    if steps:
        st.markdown("**My next steps**")
        _render_step_checklist(r["MEETING_ID"], steps, "mtg")
    render_key_dates(r["MEETING_ID"])


def render_meeting_legacy(r):
    if r.get("SHORT_SUMMARY"):
        st.markdown("**Summary**")
        st.markdown(clean(r["SHORT_SUMMARY"]))
    if r.get("PROGRESSION_UPDATE"):
        st.markdown("**Progression update**")
        st.markdown(clean(r["PROGRESSION_UPDATE"]))
    if r.get("IMPLEMENTATION_NOTES"):
        st.markdown("**Implementation notes**")
        st.markdown(clean(r["IMPLEMENTATION_NOTES"]))
    render_key_dates(r["MEETING_ID"])


def _mark_step_done(meeting_id: str, step_index: int):
    """One-way write-back: mark a single next-step done in MEETING.notes_rich."""
    if not CAN_EDIT:
        return
    fresh = session.sql(
        f"SELECT notes_rich FROM {table('MEETING')} WHERE meeting_id = ?", params=[meeting_id]
    ).to_pandas()
    if fresh.empty:
        return
    nr = fresh.iloc[0]["NOTES_RICH"]
    try:
        d = nr if isinstance(nr, dict) else json.loads(nr)
    except Exception:
        return
    steps = d.get("my_next_steps") or []
    if step_index >= len(steps):
        return
    s = steps[step_index]
    if isinstance(s, dict):
        if s.get("done"):
            return  # already done — one-way lock, no-op
        s["done"] = True
    else:
        steps[step_index] = {"text": s, "done": True}  # upgrade legacy plain-string entries
    d["my_next_steps"] = steps
    session.sql(
        f"UPDATE {base_table('MEETING')} SET notes_rich = PARSE_JSON(?) WHERE tracker_owner = ? AND meeting_id = ?",
        params=[json.dumps(d), OWNER, meeting_id],
    ).collect()
    q.clear()
    st.session_state["_pending_sync"] = True


def _render_step_checklist(meeting_id, steps, key_prefix):
    for i, s in enumerate(steps):
        if isinstance(s, dict) and s.get('action_id'):
            if key_prefix == 'mtg':
                canonical = q(f"SELECT account_id, recommendation, status FROM {table('NEXT_STEP')} "
                              "WHERE step_id=? AND account_id IN "
                              f"(SELECT account_id FROM {table('MEETING')} WHERE meeting_id=?)",
                              [s['action_id'], meeting_id])
                if not canonical.empty:
                    action = canonical.iloc[0]
                    closed = action['STATUS'] in ('done', 'cancelled')
                    st.checkbox(clean(action['RECOMMENDATION']), value=action['STATUS'] == 'done',
                                disabled=closed or not CAN_EDIT,
                                key=f"mtg_action_{meeting_id}_{s['action_id']}",
                                on_change=mark_commitment_done, args=(action['ACCOUNT_ID'], s['action_id']))
                else:
                    st.checkbox(clean(s.get('text', '')), value=bool(s.get('done')), disabled=True,
                                key=f"mtg_pending_{meeting_id}_{i}")
            continue  # canonical commitments render once, on Action Items
        text = clean(s.get("text", "") if isinstance(s, dict) else str(s))
        done = bool(s.get("done")) if isinstance(s, dict) else False
        if key_prefix == 'ai' and done:
            continue
        st.checkbox(
            text, value=done, disabled=done or not CAN_EDIT,
            key=f"{key_prefix}_{meeting_id}_{i}",
            on_change=_mark_step_done, args=(meeting_id, i),
        )


WAF_CSS = """<style>
.wf-hero{display:grid;grid-template-columns:auto 1fr;gap:1.4rem;align-items:center;background:linear-gradient(135deg,#0b2545,#13407a);border-radius:18px;padding:1.3rem 1.6rem;color:#fff;box-shadow:0 6px 18px rgba(11,37,69,.18);margin-bottom:1rem}
.wf-ov{display:flex;align-items:center;gap:.9rem}
.wf-dot{width:54px;height:54px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:1.6rem;background:rgba(255,255,255,.14);border:2px solid var(--c)}
.wf-ov .t{font-size:1.5rem;font-weight:800;line-height:1.1}
.wf-ov .s{font-size:.8rem;color:#b9cdea;margin-top:.2rem}
.wf-sum{font-size:.88rem;line-height:1.55;color:#e6eefb}
.wf-sum div{padding:.15rem 0}
.wf-pl{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.7rem;margin-bottom:1rem}
.wf-pc{background:#fff;border:1px solid #e3e9f2;border-top:3px solid var(--c);border-radius:14px;padding:.8rem .95rem}
.wf-pc .n{font-size:.7rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#5b6b82}
.wf-pc .v{font-size:1.15rem;font-weight:800;color:var(--c);margin-top:.2rem}
.wf-pc .g{font-size:.74rem;color:#5b6b82;margin-top:.1rem}
.wf-tl{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:.6rem;margin-bottom:.4rem}
.wf-t{background:#fff;border:1px solid #e3e9f2;border-radius:12px;padding:.6rem .8rem}
.wf-t .k{font-size:.64rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#5b6b82}
.wf-t .v{font-size:1.3rem;font-weight:800;color:#0b2545;line-height:1.2}
.wf-t.r .v{color:#d64545}.wf-t.a .v{color:#c27d0e}.wf-t.g .v{color:#1d9a5c}
.wf-bl{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:.85rem}
.wf-bc{background:#fff;border:1px solid #e3e9f2;border-top:3px solid var(--c);border-radius:14px;padding:.9rem 1rem}
.wf-bc .h{display:flex;justify-content:space-between;font-size:.7rem;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--c);margin-bottom:.4rem}
.wf-bi{font-size:.85rem;line-height:1.45;color:#1f2f46;padding:.4rem 0}
.wf-bi+.wf-bi{border-top:1px solid #f0f3f8}
.wf-row{display:flex;gap:.8rem;align-items:flex-start;padding:.6rem 0}
.wf-row+.wf-row{border-top:1px solid #f0f3f8}
.wf-rd{flex:none;width:12px;height:12px;border-radius:50%;margin-top:.3rem;background:var(--c)}
.wf-rn{flex:none;width:140px;font-weight:600;color:#0b2545;font-size:.86rem}
.wf-rf{flex:1;font-size:.84rem;color:#1f2f46;line-height:1.5}
.wf-src{font-size:.62rem;font-weight:700;border-radius:6px;padding:.05rem .35rem;margin-right:.35rem;background:#eaf2ff;color:#0f3f8c}
.wf-src.s{background:#f3f5f9;color:#5b6b82}
.wf-note{color:#5b6b82;font-size:.78rem;line-height:1.5;margin-top:.8rem}
@media (max-width:900px){.wf-hero{grid-template-columns:1fr}.wf-rn{width:100px}}
</style>"""

WAF_RATING = {"🔴": ("#d64545", "Gap", "At risk"), "🟡": ("#e39b21", "Watch", "Needs work"), "🟢": ("#2e9e5b", "Good", "Healthy")}


def _waf_r(value):
    value = str(value or "")
    for emoji, info in WAF_RATING.items():
        if emoji in value:
            return emoji, info
    return "", ("#8a99ad", "—", "Not rated")


def _waf_text(value):
    value = _h(str(value or ""))
    value = value.replace("🔹", '<span class="wf-src">Telemetry</span>').replace("🔸", '<span class="wf-src s">Self-reported</span>')
    return value


def render_waf_rich(account_name, w, data):
    st.markdown((PULSE_CSS + WAF_CSS).replace("</style><style>", "\n"), unsafe_allow_html=True)
    h = data.get("header") or {}
    pillars = [p for p in (data.get("pillars") or []) if isinstance(p, dict)]
    emoji, (colour, word, verdict) = _waf_r(w.get("OVERALL_RATING"))
    run = pd.to_datetime(w.get("RUN_DATE"), errors="coerce")
    age = f" · {(pd.Timestamp.today().normalize() - run.normalize()).days} days ago" if pd.notna(run) else ""
    sub = " · ".join(x for x in [f"Run {fmt_date(w.get('RUN_DATE'))}{age}", h.get("scope")] if x)
    es = [str(b) for b in (data.get("executive_summary") or [])]
    st.markdown(
        f'<div class="wf-hero"><div class="wf-ov"><div class="wf-dot" style="--c:{colour}">{emoji or "•"}</div>'
        f'<div><div class="t">{verdict}</div><div class="s">{_h(sub)}</div></div></div>'
        f'<div class="wf-sum">{"".join(f"<div>{_h(b)}</div>" for b in es[:3])}</div></div>', unsafe_allow_html=True)

    # pillar tiles
    if pillars:
        cards = ""
        for p in pillars:
            pe, (pc, pw, _) = _waf_r(p.get("rating"))
            rows = [r for r in (p.get("rows") or []) if isinstance(r, dict)]
            gaps = sum("🔴" in (r.get("rating") or "") for r in rows)
            watch = sum("🟡" in (r.get("rating") or "") for r in rows)
            detail = " · ".join(x for x in [f"{gaps} gap{'s' if gaps != 1 else ''}" if gaps else "", f"{watch} to watch" if watch else ""] if x) or f"{len(rows)} area{'s' if len(rows) != 1 else ''} OK"
            cards += f'<div class="wf-pc" style="--c:{pc}"><div class="n">{_h(p.get("pillar", "Pillar"))}</div><div class="v">{pe} {pw}</div><div class="g">{_h(detail)}</div></div>'
        st.markdown(f'<div class="wf-pl">{cards}</div>', unsafe_allow_html=True)

    # telemetry facts
    tel = h.get("telemetry") if isinstance(h.get("telemetry"), dict) else {}
    if tel:
        n = lambda k: tel.get(k)
        facts = [("Active users", n("user_total"), ""),
                 ("With MFA", n("mfa"), "g" if n("mfa") and n("mfa") == n("user_total") else ""),
                 ("Password, no MFA", n("pwd_no_mfa"), "r" if n("pwd_no_mfa") else "g"),
                 ("ACCOUNTADMIN grants", n("aa"), "a" if (n("aa") or 0) > 3 else ""),
                 ("Network policies", n("net"), "r" if n("net") == 0 else ""),
                 ("Masking policies", n("mask"), "a" if n("mask") == 0 else "g"),
                 ("Row access policies", n("row"), ""),
                 ("Resource monitors", n("rm"), "a" if n("rm") == 0 else "g")]
        facts = [(k, v, c) for k, v, c in facts if v is not None]
        st.markdown(_section("Account telemetry", "#1f6feb"), unsafe_allow_html=True)
        st.markdown('<div class="wf-tl">' + "".join(
            f'<div class="wf-t {c}"><div class="k">{_h(k)}</div><div class="v">{_h(v)}</div></div>' for k, v, c in facts) + "</div>", unsafe_allow_html=True)

    # what to fix
    tiers = [t for t in (data.get("backlog") or []) if isinstance(t, dict) and t.get("items")]
    if tiers:
        st.markdown(_section("What to fix", TIER_COLOUR["red"]), unsafe_allow_html=True)
        tone = {"now": TIER_COLOUR["red"], "priority fixes": TIER_COLOUR["red"], "next": TIER_COLOUR["amber"], "later": "#1f6feb"}
        st.markdown('<div class="wf-bl">' + "".join(
            f'<div class="wf-bc" style="--c:{tone.get(str(t.get("label", "")).lower(), "#5b6b82")}"><div class="h"><span>{_h(t.get("label") or "")}</span><span>{len(t["items"])}</span></div>'
            + "".join(f'<div class="wf-bi">{_h(it)}</div>' for it in t["items"]) + "</div>" for t in tiers) + "</div>", unsafe_allow_html=True)

    # findings
    if pillars:
        st.markdown(_section("Findings by pillar", "#1f6feb"), unsafe_allow_html=True)
        for p in pillars:
            rows = [r for r in (p.get("rows") or []) if isinstance(r, dict)]
            pe, (pc, pw, _) = _waf_r(p.get("rating"))
            gaps = sum("🔴" in (r.get("rating") or "") for r in rows)
            with st.expander(f"{pe} **{p.get('pillar') or 'Pillar'}** · {len(rows)} area{'s' if len(rows) != 1 else ''}" + (f" · {gaps} gap{'s' if gaps != 1 else ''}" if gaps else ""),
                             expanded="🔴" in (p.get("rating") or "")):
                st.markdown("".join(
                    f'<div class="wf-row"><div class="wf-rd" style="--c:{_waf_r(r.get("rating"))[1][0]}"></div><div class="wf-rn">{_h(r.get("domain") or "")}</div>'
                    f'<div class="wf-rf">{_waf_text(r.get("finding"))}</div></div>' for r in rows), unsafe_allow_html=True)
    if data.get("closing_note"):
        st.markdown(f'<div class="wf-note">{_h(data["closing_note"])}</div>', unsafe_allow_html=True)


def render_waf_legacy(w, data):
    st.markdown((PULSE_CSS + WAF_CSS).replace("</style><style>", "\n"), unsafe_allow_html=True)
    emoji, (colour, word, verdict) = _waf_r(w.get("OVERALL_RATING"))
    run = pd.to_datetime(w.get("RUN_DATE"), errors="coerce")
    age = f" · {(pd.Timestamp.today().normalize() - run.normalize()).days} days ago" if pd.notna(run) else ""
    st.markdown(f'<div class="wf-hero"><div class="wf-ov"><div class="wf-dot" style="--c:{colour}">{emoji or "•"}</div>'
                f'<div><div class="t">{verdict}</div><div class="s">Run {_h(fmt_date(w.get("RUN_DATE")))}{age}</div></div></div><div></div></div>', unsafe_allow_html=True)
    names = ["Security & Governance", "Reliability", "Performance Efficiency", "Cost Optimization", "Operational Excellence"]
    vals = [w.get("PILLAR_SECURITY"), w.get("PILLAR_RELIABILITY"), w.get("PILLAR_PERFORMANCE"), w.get("PILLAR_COST"), w.get("PILLAR_OPS")]
    cards = ""
    for n, v in zip(names, vals):
        pe, (pc, pw, _) = _waf_r(v)
        cards += f'<div class="wf-pc" style="--c:{pc}"><div class="n">{n}</div><div class="v">{pe} {pw}</div></div>'
    st.markdown(f'<div class="wf-pl">{cards}</div>', unsafe_allow_html=True)
    if data and data.get("pillars"):
        for p in data["pillars"]:
            pe, _ = _waf_r(p.get("rating"))
            with st.expander(f"{pe} **{p.get('pillar', 'Pillar')}**", expanded="🔴" in str(p.get("rating"))):
                items = [("Finding", f) for f in p.get("findings") or []] + [("Suggestion", s) for s in p.get("suggestions") or []]
                st.markdown("".join(f'<div class="wf-row"><div class="wf-rn">{k}</div><div class="wf-rf">{_h(t)}</div></div>' for k, t in items), unsafe_allow_html=True)
    else:
        st.caption("No detailed findings captured.")


STATUS_OPTIONS = ["Pre Activation", "Active", "Paused", "Post Activation"]


def plan_status_change(old: str, new: str) -> str:
    """What a Status dropdown change means. Pre Activation is derived (no kickoff / no contract), never written."""
    if old == new:
        return "none"
    if new == "Post Activation":
        return "set_handover"
    if new == "Active" and old == "Post Activation":
        return "clear_handover"
    return "blocked"


def set_handover_for(owner, account_id, handed_date):
    """Write (date) or clear (None) HANDED_OVER_DATE on one account row of one owner."""
    if not owner or not _OWNER_RE.match(str(owner)):
        raise RuntimeError("Invalid tracker owner")
    session.sql(
        f"UPDATE {base_table('ACCOUNT')} SET handed_over_date=TRY_TO_DATE(?), "
        "last_updated_at=CURRENT_TIMESTAMP(), last_updated_by=? WHERE tracker_owner=? AND account_id=?",
        params=[handed_date.isoformat() if handed_date else None, viewer_login(), owner, account_id],
    ).collect()
    if handed_date:
        _end_pause(owner, account_id)
    q.clear()


def _reset_status_editor():
    st.session_state["status_editor_nonce"] = st.session_state.get("status_editor_nonce", 0) + 1
    st.session_state.pop("_status_change", None)


def _last_meeting_for(owner, account_id):
    rows = q(f"SELECT MAX(meeting_date) AS d FROM {base_table('MEETING')} "
             "WHERE tracker_owner = ? AND account_id = ? AND meeting_date <= CURRENT_DATE()",
             params=[owner, account_id])
    d = rows.iloc[0]["D"] if not rows.empty else None
    return pd.to_datetime(d).date() if pd.notna(d) else date.today()


@st.dialog("Move to Post Activation", on_dismiss=_reset_status_editor)
def _handover_dialog(change):
    i18n.ensure(["Handover date", "The account moves to Post Activation from this date. Defaults to the last meeting.",
                 "Confirm", "Cancel", "Move to Post Activation"])
    st.write(f"**{change['name']}** ({change['ace']})")
    picked = st.date_input("Handover date", value=_last_meeting_for(change["owner"], change["account_id"]),
                           max_value=date.today(), key="status_handover_date")
    st.caption("The account moves to Post Activation from this date. Defaults to the last meeting.")
    c1, c2 = st.columns(2)
    if c1.button("Confirm", type="primary", use_container_width=True, key="status_handover_ok"):
        set_handover_for(change["owner"], change["account_id"], picked)
        _reset_status_editor()
        st.toast(f"{change['name']} moved to Post Activation.", icon="✅")
        st.rerun()
    if c2.button("Cancel", use_container_width=True, key="status_handover_cancel"):
        _reset_status_editor()
        st.rerun()


@st.dialog("Move back to Active", on_dismiss=_reset_status_editor)
def _clear_handover_dialog(change):
    i18n.ensure(["This clears the handover date and returns the account to active engagement.", "Confirm", "Cancel",
                 "Move back to Active"])
    st.write(f"**{change['name']}** ({change['ace']})")
    st.caption("This clears the handover date and returns the account to active engagement.")
    c1, c2 = st.columns(2)
    if c1.button("Confirm", type="primary", use_container_width=True, key="status_clear_ok"):
        set_handover_for(change["owner"], change["account_id"], None)
        _reset_status_editor()
        st.toast(f"{change['name']} moved back to Active.", icon="✅")
        st.rerun()
    if c2.button("Cancel", use_container_width=True, key="status_clear_cancel"):
        _reset_status_editor()
        st.rerun()


def _handle_status_edit(editor_key, grid):
    """Turn a Status dropdown edit into a confirm dialog; nothing is written until confirmed."""
    edits = (st.session_state.get(editor_key) or {}).get("edited_rows", {})
    for idx, changed in edits.items():
        new = changed.get("ACTIVE_FLAG")
        if new is None or int(idx) >= len(grid):
            continue
        row = grid.iloc[int(idx)]
        old = row["ACTIVE_FLAG"]
        plan = plan_status_change(old, new)
        if plan == "none":
            continue
        change = {"owner": row["TRACKER_OWNER"], "account_id": row["ACCOUNT_ID"],
                  "name": row["ACCOUNT_NAME"], "ace": row.get("ACE", row["TRACKER_OWNER"])}
        if plan == "set_handover":
            _handover_dialog(change)
        elif plan == "clear_handover":
            _clear_handover_dialog(change)
        else:
            st.warning(f"{change['name']}: Pre Activation and Paused can't be set or changed to {new} here. "
                       "Choose Post Activation to set a handover date, or open the account and use "
                       "**Pause engagement** / **Resume engagement** or **Reset engagement**.")
            if st.button("Undo", key=f"status_blocked_undo_{editor_key}"):
                _reset_status_editor()
                st.rerun()
        return


def _add_account_row_button(key_prefix, add_owner):
    """Dashed 'add row' button shown directly under an accounts table."""
    with st.container(key=f"addrow_{key_prefix}"):
        if st.button("＋ Add account", key=f"add_acc_btn_bottom_{key_prefix}", use_container_width=True):
            _add_account_dialog(add_owner)


def render_accounts_grid(accounts_df, show_owner=False, full_height=False, editable_status=False, key_prefix="grid", status_filter=None, add_owner=None):
    """Accounts table (A360 consumption/ACV, status flag). Shared by portfolio and Home."""
    grid = accounts_df.copy()
    # Contract figures live in A360 (current capacity contract + Salesforce territory)
    ids = [i for i in grid["ACCOUNT_ID"].dropna().unique()] if "ACCOUNT_ID" in grid.columns else []
    a360 = pd.DataFrame()
    if ids:
        ph = ",".join(["?"] * len(ids))
        a360 = cq(
            f"""SELECT c.salesforce_account_id AS ACCOUNT_ID, c.territory AS PATCH, c.salesforce_owner_name AS AE_LIVE,
                       d.total_revenue AS CONSUMPTION_YTD, d.capacity_purchased AS BASE_ACV,
                       d.perc_capacity_purch * 100 AS PCT_ACV
                FROM SALES.RAVEN.D_SALESFORCE_ACCOUNT_CUSTOMERS c
                LEFT JOIN SALES.RAVEN.DD_SALESFORCE_ACCOUNT_A360 d
                  ON d.salesforce_account_id = c.salesforce_account_id
                WHERE c.salesforce_account_id IN ({ph})
                QUALIFY ROW_NUMBER() OVER (PARTITION BY c.salesforce_account_id
                                           ORDER BY d.capacity_purchased DESC NULLS LAST) = 1""",
            params=ids,
        )
    if not a360.empty:
        grid = grid.merge(a360, on="ACCOUNT_ID", how="left")
    _hcols = ["ACTUAL_CONSUMPTION", "HEALTHY_TARGET", "HEALTHY_PCT"]
    grid = grid.drop(columns=[c for c in _hcols if c in grid.columns])
    _hl = live_data.healthy(q, ids)
    if not _hl.empty:
        grid = grid.merge(_hl[["ACCOUNT_ID"] + _hcols].drop_duplicates("ACCOUNT_ID"), on="ACCOUNT_ID", how="left")
    for c in _hcols:
        if c not in grid.columns:
            grid[c] = None
    for c in ["PATCH", "CONSUMPTION_YTD", "BASE_ACV", "PCT_ACV", "AE_LIVE"]:
        if c not in grid.columns:
            grid[c] = None
    # Salesforce owner is the source of truth for AE Name; the stored owner_ae is only a fallback
    if "OWNER_AE" not in grid.columns:
        grid["OWNER_AE"] = None
    grid["OWNER_AE"] = grid["AE_LIVE"].where(grid["AE_LIVE"].notna(), grid["OWNER_AE"])
    grid.loc[pd.to_numeric(grid["BASE_ACV"], errors="coerce").fillna(0) <= 0, ["BASE_ACV", "PCT_ACV"]] = None

    def _flag(r):
        if pd.notna(r.get("HANDED_OVER_DATE")):
            return "Post Activation"
        if pd.notna(r.get("PAUSED_AT")):
            return "Paused"
        if pd.isna(r.get("KICKOFF_DATE")):
            return "Pre Activation"
        return "Active"
    grid["ACTIVE_FLAG"] = grid.apply(_flag, axis=1)
    if status_filter:
        grid = grid[grid["ACTIVE_FLAG"].isin(status_filter)]
        if grid.empty:
            st.info("No accounts match the selected status.")
            if editable_status:
                _add_account_row_button(key_prefix, add_owner)
            return
    for c in ["CONSUMPTION_YTD", "BASE_ACV", "ACTUAL_CONSUMPTION", "HEALTHY_TARGET"]:
        grid[c] = pd.to_numeric(grid[c], errors="coerce").map(
            lambda v: f"${v:,.2f}" if pd.notna(v) else None)
    if "HANDED_OVER_DATE" not in grid.columns:
        grid["HANDED_OVER_DATE"] = None
    left = pd.to_numeric(grid["ENGAGEMENT_DAYS_REMAINING"], errors="coerce")  # already excludes paused days
    grid["END_DATE"] = (pd.Timestamp.now().normalize() + pd.to_timedelta(left, unit="D")).map(fmt_date)
    grid.loc[grid["HANDED_OVER_DATE"].notna(), "END_DATE"] = "—"
    grid.loc[grid["HANDED_OVER_DATE"].notna(), "ENGAGEMENT_DAYS_REMAINING"] = 0
    grid["KICKOFF_DATE"] = grid["KICKOFF_DATE"].map(fmt_date)
    grid["HANDED_OVER_DATE_FMT"] = grid["HANDED_OVER_DATE"].map(fmt_date)
    cols = (["ACE"] if show_owner else []) + ["ACTIVE_FLAG", "ACCOUNT_NAME", "HEALTHY_PCT", "OWNER_AE", "KICKOFF_DATE", "ENGAGEMENT_DAYS_REMAINING", "END_DATE", "HANDED_OVER_DATE_FMT",
            "CONSUMPTION_YTD", "BASE_ACV", "PCT_ACV", "ACTUAL_CONSUMPTION", "HEALTHY_TARGET"]
    grid["PATCH"] = grid["PATCH"].map(patch_label)
    if grid["PATCH"].notna().any():
        cols.append("PATCH")
    grid["SALESFORCE_ID"] = grid["ACCOUNT_ID"].map(
        lambda a: f"https://snowforce.lightning.force.com/lightning/r/Account/{a}/view" if pd.notna(a) else None)
    cols.append("SALESFORCE_ID")
    # % columns as text with thousands separators (Streamlit's number formats can't group, e.g. "11,644%")
    for c, dp in (("PCT_ACV", 2), ("HEALTHY_PCT", 0)):
        if c in grid.columns:
            grid[c] = pd.to_numeric(grid[c], errors="coerce").map(lambda v, dp=dp: f"{v:,.{dp}f}%" if pd.notna(v) else None)
    show = grid[cols].reset_index(drop=True)
    grid = grid.reset_index(drop=True)
    column_config = {
            "ACE": st.column_config.TextColumn("ACE"),
            "ACTIVE_FLAG": (st.column_config.SelectboxColumn("Status", options=STATUS_OPTIONS, required=True)
                            if editable_status else st.column_config.TextColumn("Status")),
            "ACCOUNT_NAME": st.column_config.TextColumn("Account Name"),
            "OWNER_AE": st.column_config.TextColumn("AE Name"),
            "KICKOFF_DATE": st.column_config.TextColumn("Activation Start"),
            "END_DATE": st.column_config.TextColumn("Recommended End"),
            "HANDED_OVER_DATE_FMT": st.column_config.TextColumn("Actual End"),
            "ENGAGEMENT_DAYS_REMAINING": st.column_config.NumberColumn("Days Left", format="%.0f"),
            "CONSUMPTION_YTD": st.column_config.TextColumn("Actual Consumption YTD"),
            "BASE_ACV": st.column_config.TextColumn("Base Renewal ACV"),
            "PCT_ACV": st.column_config.TextColumn("% Consumed"),
            "HEALTHY_PCT": st.column_config.TextColumn("% of Healthy Target",
                                                         help="Consumed on contract as a share of the healthy (linear pace) target. 100% or more is on pace."),
            "ACTUAL_CONSUMPTION": st.column_config.TextColumn("Consumed on Contract"),
            "HEALTHY_TARGET": st.column_config.TextColumn("Healthy Target"),
            "PATCH": st.column_config.TextColumn("Patch", help="Country · segment · patch priority (Salesforce territory)"),
            "SALESFORCE_ID": st.column_config.LinkColumn(
                "Salesforce ID", display_text=r"/Account/([A-Za-z0-9]+)/view", help="Open the account in Salesforce"),
    }
    height = {"height": 38 + 35 * len(grid)} if full_height else {}
    if editable_status:
        editor_key = (f"status_editor_{key_prefix}_{st.session_state.get('status_editor_nonce', 0)}"
                      f"_{'-'.join(sorted(status_filter or []))}")
        st.data_editor(
            show, use_container_width=True, hide_index=True, key=editor_key,
            disabled=[c for c in cols if c != "ACTIVE_FLAG"], column_config=column_config, **height)
        _handle_status_edit(editor_key, grid)
        _add_account_row_button(key_prefix, add_owner)
    else:
        # full_height: size to every row so the table never scrolls internally
        st.dataframe(show, use_container_width=True, hide_index=True, column_config=column_config, **height)
    st.caption("Consumption YTD, ACV and % consumed are for the current capacity contract year "
               "(A360). Patch is the Salesforce territory. Pre Activation = no activation start date yet; "
               "Post Activation = the account has a handover date."
               + (" Change Status to Post Activation to set a handover date, or back to Active to clear it." if editable_status else ""))


def add_engagement(df, kickoff):
    """KICKOFF_DATE (explicit, else first meeting), DAYS_ELAPSED, ENGAGEMENT_DAYS_REMAINING (negative = past 90 days)."""
    keys = [k for k in ("TRACKER_OWNER", "ACCOUNT_ID") if k in kickoff.columns and k in df.columns]
    df = df.merge(kickoff, on=keys, how="left") if not kickoff.empty else df.assign(KICKOFF_DERIVED=None)
    df["KICKOFF_DATE"] = pd.to_datetime(df["KICKOFF_DATE"], errors="coerce").fillna(
        pd.to_datetime(df["KICKOFF_DERIVED"], errors="coerce"))
    today = pd.Timestamp.now().normalize()
    paused_at = pd.to_datetime(df["PAUSED_AT"], errors="coerce") if "PAUSED_AT" in df.columns else pd.Series(pd.NaT, index=df.index)
    paused = pd.to_numeric(df["PAUSED_DAYS"], errors="coerce").fillna(0) if "PAUSED_DAYS" in df.columns else 0
    paused = paused + (today - paused_at).dt.days.fillna(0)
    df["IS_PAUSED"] = paused_at.notna()
    df["DAYS_ELAPSED"] = (today - df["KICKOFF_DATE"]).dt.days - paused
    df["ENGAGEMENT_DAYS_REMAINING"] = 90 - df["DAYS_ELAPSED"]
    return df


def search_salesforce_accounts(term):  # never cached: typed search
    term = (term or "").strip()
    if len(term) < 3:
        return pd.DataFrame()
    return cq("""SELECT salesforce_account_id AS ACCOUNT_ID, salesforce_account_name AS ACCOUNT_NAME,
                       salesforce_owner_name AS OWNER_AE, geo AS REGION, country AS COUNTRY, industry AS INDUSTRY, territory AS TERRITORY
                FROM SALES.RAVEN.D_SALESFORCE_ACCOUNT_CUSTOMERS
                WHERE salesforce_account_name ILIKE ? ORDER BY salesforce_account_name LIMIT 25""",
             params=[f"%{term}%"], cache=False)


def add_account_row(owner, account, kickoff):
    """Insert one account for one tracker owner. Returns True if added, False if that owner already has it."""
    if not owner or not _OWNER_RE.match(str(owner)):
        raise RuntimeError("Invalid tracker owner")
    res = session.sql(
        f"""MERGE INTO {base_table('ACCOUNT')} t
            USING (SELECT ? AS tracker_owner, ? AS account_id, ? AS account_name, ? AS owner_ae, ? AS region,
                          ? AS country, ? AS industry, TRY_TO_DATE(?) AS kickoff_date) s
            ON t.tracker_owner = s.tracker_owner AND t.account_id = s.account_id
            WHEN NOT MATCHED THEN INSERT (tracker_owner, account_id, account_name, owner_ae, region, country, industry,
                                          current_stage, stage_status, kickoff_date, update_source, last_updated_by, last_updated_at)
              VALUES (s.tracker_owner, s.account_id, s.account_name, s.owner_ae, s.region, s.country, s.industry,
                      'Kickoff', 'On-Track', s.kickoff_date, 'manual', ?, CURRENT_TIMESTAMP())""",
        params=[owner, account["ACCOUNT_ID"], account["ACCOUNT_NAME"], account.get("OWNER_AE"), account.get("REGION"),
                account.get("COUNTRY"), account.get("INDUSTRY"), kickoff.isoformat() if kickoff else None, viewer_login()],
    ).collect()
    q.clear()
    return bool(res and int(res[0][0]) > 0)


@st.dialog("Add an account", width="large")
def _add_account_dialog(default_owner):
    i18n.ensure(["Add to tracker", "Find an account in Salesforce (type a name, then press Enter)", "🔍 Search", "Type at least 3 letters, then press **Enter** or click **Search**.", "Start typing the account name", "No Salesforce accounts match that name.",
                 "Matching accounts", "Type at least 3 letters to search.", "I know the activation start date", "Activation start",
                 "Without a start date the account shows as Pre Activation until its first meeting is logged.", "Add account",
                 "Cancel", "No trackers to add accounts to yet.", "Add an account"])
    if not owner_options:
        st.info("No trackers to add accounts to yet.")
        return
    idx = owner_options.index(default_owner) if default_owner in owner_options else 0
    owner = st.selectbox("Add to tracker", owner_options, index=idx, format_func=lambda o: owner_names.get(o, o),
                         key="add_acc_owner")
    _sc1, _sc2 = st.columns([5, 1], vertical_alignment="bottom")
    term = _sc1.text_input("Find an account in Salesforce (type a name, then press Enter)", key="add_acc_term", placeholder="Account name, then press Enter")
    _sc2.button("🔍 Search", key="add_acc_term_go", use_container_width=True)
    found = search_salesforce_accounts(term)
    chosen = None
    if len((term or "").strip()) >= 3:
        if found.empty:
            st.caption("No Salesforce accounts match that name.")
        else:
            labels = {r["ACCOUNT_ID"]: f"{r['ACCOUNT_NAME']}  ·  {r['OWNER_AE'] or 'no AE'}  ·  {r['COUNTRY'] or ''}" for _, r in found.iterrows()}
            pick = st.selectbox("Matching accounts", list(labels), format_func=lambda a: labels[a], key="add_acc_pick")
            chosen = found[found["ACCOUNT_ID"] == pick].iloc[0].to_dict()
    else:
        st.caption("Type at least 3 letters, then press **Enter** or click **Search**.")
    use_start = st.checkbox("I know the activation start date", key="add_acc_use_start")
    start = st.date_input("Activation start", value=date.today(), key="add_acc_start") if use_start else None
    st.caption("Without a start date the account shows as Pre Activation until its first meeting is logged.")
    c1, c2 = st.columns(2)
    if c1.button("Add account", type="primary", use_container_width=True, disabled=chosen is None, key="add_acc_ok"):
        if add_account_row(owner, chosen, start):
            st.toast(f"{chosen['ACCOUNT_NAME']} added to {owner_names.get(owner, owner)}'s tracker.", icon="✅")
            st.rerun()
        else:
            st.warning(f"{chosen['ACCOUNT_NAME']} is already in {owner_names.get(owner, owner)}'s tracker.")
    if c2.button("Cancel", use_container_width=True, key="add_acc_cancel"):
        st.rerun()


def remove_account_row(owner, account_id):
    """Remove one account from one tracker owner's list. History stays, so re-adding restores it."""
    if not owner or not _OWNER_RE.match(str(owner)):
        raise RuntimeError("Invalid tracker owner")
    session.sql(f"DELETE FROM {base_table('ACCOUNT')} WHERE tracker_owner = ? AND account_id = ?",
                params=[owner, account_id]).collect()
    q.clear()


def reset_engagement(owner, account_id, start, to_kickoff):
    """Back to Pre Activation: earlier meetings stop counting, handover cleared, optional new start date."""
    if not owner or not _OWNER_RE.match(str(owner)):
        raise RuntimeError("Invalid tracker owner")
    session.sql(f"UPDATE {base_table('ACCOUNT')} SET reset_date=CURRENT_DATE(), kickoff_date=TRY_TO_DATE(?), "
                "handed_over_date=NULL, paused_at=NULL, paused_days=NULL, "
                "status_reason=IFF(status_reason LIKE 'Paused%', NULL, status_reason), "
                "last_updated_at=CURRENT_TIMESTAMP(), last_updated_by=? "
                "WHERE tracker_owner=? AND account_id=?",
                params=[start.isoformat() if start else None, viewer_login(), owner, account_id]).collect()
    if to_kickoff:
        set_stage(account_id, "Kickoff")
    q.clear()


def set_paused(owner, account_id, pause, reason=None):
    """Pause stops the 90-day clock from today; resume banks the paused days and restarts it."""
    if not owner or not _OWNER_RE.match(str(owner)):
        raise RuntimeError("Invalid tracker owner")
    if pause:
        sql = ("UPDATE {t} SET paused_at=CURRENT_DATE(), status_reason=?, status_source='manual', "
               "status_updated_at=CURRENT_TIMESTAMP(), last_updated_at=CURRENT_TIMESTAMP(), last_updated_by=? "
               "WHERE tracker_owner=? AND account_id=? AND paused_at IS NULL")
        params = [f"Paused: {reason}" if reason else "Paused", viewer_login(), owner, account_id]
    else:
        sql = ("UPDATE {t} SET paused_days=COALESCE(paused_days,0) + DATEDIFF('day', paused_at, CURRENT_DATE()), "
               "paused_at=NULL, status_reason=NULL, status_source='manual', status_updated_at=CURRENT_TIMESTAMP(), "
               "last_updated_at=CURRENT_TIMESTAMP(), last_updated_by=? "
               "WHERE tracker_owner=? AND account_id=? AND paused_at IS NOT NULL")
        params = [viewer_login(), owner, account_id]
    session.sql(sql.format(t=base_table("ACCOUNT")), params=params).collect()
    q.clear()


ENG_CSS = """<style>
.eng-hero{border-radius:18px;padding:1.15rem 1.25rem 1.05rem;margin:-.2rem 0 1.15rem;color:#fff;
 background:radial-gradient(520px 180px at 100% 0,rgba(41,181,232,.45),transparent 60%),linear-gradient(135deg,#0B3C5D,#11567F);
 box-shadow:0 18px 40px -22px rgba(7,31,51,.7)}
.eng-hero.paused{background:radial-gradient(520px 180px at 100% 0,rgba(255,196,92,.35),transparent 60%),linear-gradient(135deg,#3B4656,#55606F)}
.eng-hero.pre{background:radial-gradient(520px 180px at 100% 0,rgba(159,224,255,.35),transparent 60%),linear-gradient(135deg,#2E4A63,#47647A)}
.eng-hero.post{background:radial-gradient(520px 180px at 100% 0,rgba(126,224,170,.35),transparent 60%),linear-gradient(135deg,#1F4D3A,#2D6B50)}
.eng-top{display:flex;justify-content:space-between;align-items:center;gap:.8rem}
.eng-chip{font-size:.66rem;font-weight:800;letter-spacing:.14em;text-transform:uppercase;background:rgba(255,255,255,.16);
 border:1px solid rgba(255,255,255,.28);border-radius:999px;padding:.22rem .65rem}
.eng-acct{font-size:.8rem;opacity:.78;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.eng-big{font-size:1.65rem;font-weight:800;letter-spacing:-.02em;line-height:1.15;margin:.6rem 0 .15rem}
.eng-sub{font-size:.84rem;opacity:.82}
.eng-bar{height:7px;border-radius:7px;background:rgba(255,255,255,.18);margin-top:.85rem;overflow:hidden}
.eng-bar i{display:block;height:100%;border-radius:7px;background:linear-gradient(90deg,#9FE0FF,#29B5E8)}
.eng-hero.paused .eng-bar i{background:repeating-linear-gradient(45deg,#FFC45C 0 8px,#E9A73B 8px 16px)}
.eng-why{margin-top:.7rem;font-size:.8rem;background:rgba(255,255,255,.12);border-radius:10px;padding:.45rem .65rem}
.eng-q{font-size:.72rem;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:#6B7F92;margin:.2rem 0 .55rem}
[class*="st-key-engopt_"]{background:#fff;border:1px solid #E3EEF5;border-radius:16px;padding:.85rem .95rem .85rem .95rem!important;
 margin-bottom:.15rem;transition:border-color .15s,box-shadow .15s}
[class*="st-key-engopt_"]:hover{border-color:#9FD3EE;box-shadow:0 10px 24px -18px rgba(17,86,127,.55)}
.st-key-engopt_remove{border-color:#F6DADA!important}
.st-key-engopt_remove:hover{border-color:#E9A3A3!important;box-shadow:0 10px 24px -18px rgba(166,27,27,.45)!important}
.eng-opt{display:flex;gap:.8rem;align-items:flex-start}
.eng-ic{flex:none;width:40px;height:40px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:1.15rem;
 background:#EAF5FC;color:#11567F}
.eng-ic.amber{background:#FFF4E0;color:#8A5300}.eng-ic.green{background:#E7F6EC;color:#1D6B3E}.eng-ic.red{background:#FDECEC;color:#A61B1B}
.eng-t{font-weight:700;color:#0B2545;font-size:.97rem;line-height:1.25}
.eng-d{color:#5B6B82;font-size:.82rem;line-height:1.45;margin-top:.15rem}
.eng-off{color:#8A99AD;font-size:.76rem;margin-top:.3rem;font-style:italic}
.eng-step{display:flex;align-items:center;gap:.7rem;margin:.1rem 0 .9rem}
.eng-step .eng-t{font-size:1.12rem}
.eng-what{background:#F6F9FC;border:1px solid #E8EFF6;border-radius:14px;padding:.75rem .95rem;margin-bottom:.9rem}
.eng-what .h{font-size:.66rem;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:#6B7F92;margin-bottom:.35rem}
.eng-what ul{margin:0;padding-left:1.05rem}.eng-what li{font-size:.84rem;color:#1F2F46;line-height:1.5;margin:.12rem 0}
.eng-what li.keep{list-style:none;margin-left:-1.05rem;color:#1D6B3E}
.eng-what.red{background:#FFF7F7;border-color:#F6DADA}
.st-key-eng_go_remove button{background:#B42318!important;border-color:#B42318!important;color:#fff!important}
.st-key-eng_go_remove button:hover{background:#912018!important;border-color:#912018!important}
.st-key-eng_edit_btn button{border-radius:999px!important;font-weight:700!important;font-size:.9rem!important;padding:.45rem 1.05rem!important;
 border:1px solid #0B3C5D!important;background:linear-gradient(135deg,#0B3C5D,#11567F)!important;color:#fff!important;
 box-shadow:0 8px 20px -12px rgba(11,60,93,.75)}
.st-key-eng_edit_btn button p{color:#fff!important}
.st-key-eng_edit_btn button:hover{background:linear-gradient(135deg,#11567F,#29B5E8)!important;border-color:#29B5E8!important}
.st-key-eng_edit_btn{display:flex;justify-content:flex-end;align-items:center}
.st-key-ho_btn button{border-radius:999px!important;font-weight:700!important;font-size:.9rem!important;padding:.45rem 1.05rem!important;
 border:1px solid #B42318!important;background:linear-gradient(135deg,#B42318,#D92D20)!important;color:#fff!important;
 box-shadow:0 8px 20px -12px rgba(180,35,24,.8)}
.st-key-ho_btn button p{color:#fff!important}
.st-key-ho_btn button:hover{background:linear-gradient(135deg,#912018,#B42318)!important;border-color:#912018!important}
</style>"""


def _eng_state(acct):
    """(css class, chip, headline, sub line, progress 0-1, can pause) for the engagement summary."""
    days = pd.to_numeric(acct.get("DAYS_ELAPSED"), errors="coerce")
    left = pd.to_numeric(acct.get("ENGAGEMENT_DAYS_REMAINING"), errors="coerce")
    started = pd.to_datetime(acct.get("KICKOFF_DATE"), errors="coerce")
    since = f"Started {started.strftime('%-d %b %Y')}" if pd.notna(started) else "No start date yet"
    prog = min(max(float(days) / 90, 0), 1) if pd.notna(days) else 0
    if handed_over(acct):
        hd = pd.to_datetime(acct.get("HANDED_OVER_DATE"), errors="coerce")
        return "post", "Post Activation", "Handed over", (f"Handed over {hd.strftime('%-d %b %Y')}" if pd.notna(hd) else since), 1, False
    if pd.notna(acct.get("PAUSED_AT")):
        pa = pd.to_datetime(acct.get("PAUSED_AT")).strftime("%-d %b")
        head = f"Paused on day {int(days)} of 90" if pd.notna(days) else "Paused"
        return "paused", "Paused", head, f"Clock stopped since {pa}" + (f" · {int(left)} days left when resumed" if pd.notna(left) else ""), prog, False
    if pd.isna(days):
        return "pre", "Pre Activation", "Not started", "The 90-day clock starts at the first meeting or a start date you set", 0, False
    if left <= 0:
        return "", "Active", f"Day {int(days)} · past 90 days", since, 1, True
    return "", "Active", f"Day {int(days)} of 90", f"{since} · {int(left)} days left", prog, True


def _eng_go(step):
    st.session_state["eng_step"] = step


def _eng_option(key, icon, tone, title, desc, label, enabled=True, off=None, primary=False):
    with st.container(key=f"engopt_{key}"):
        c1, c2 = st.columns([4.2, 1.5], vertical_alignment="center")
        c1.markdown(f"<div class='eng-opt'><div class='eng-ic {tone}'>{icon}</div><div><div class='eng-t'>{_html.escape(title)}</div>"
                    f"<div class='eng-d'>{_html.escape(desc)}</div>"
                    + (f"<div class='eng-off'>{_html.escape(off)}</div>" if off and not enabled else "") + "</div></div>",
                    unsafe_allow_html=True)
        c2.button(label, key=f"eng_pick_{key}", use_container_width=True, disabled=not enabled,
                  type="primary" if primary else "secondary", on_click=_eng_go, args=(key,))


def _eng_step_head(icon, tone, title):
    st.markdown(f"<div class='eng-step'><div class='eng-ic {tone}'>{icon}</div><div class='eng-t'>{_html.escape(title)}</div></div>",
                unsafe_allow_html=True)


def _eng_what(items, keep=None, red=False):
    li = "".join(f"<li>{_html.escape(i)}</li>" for i in items)
    if keep:
        li += f"<li class='keep'>✓ {_html.escape(keep)}</li>"
    st.markdown(f"<div class='eng-what{' red' if red else ''}'><div class='h'>What happens</div><ul>{li}</ul></div>",
                unsafe_allow_html=True)


def _eng_actions(confirm_label, key, on_confirm):
    c1, c2 = st.columns([1, 1.6])
    c1.button("← Back", key=f"eng_back_{key}", use_container_width=True, on_click=_eng_go, args=("menu",))
    if c2.button(confirm_label, key=f"eng_go_{key}", type="primary", use_container_width=True):
        on_confirm()


@st.dialog("Hand over account", width="medium")
def _handover_dialog_v2(acct):
    aid, name = acct["ACCOUNT_ID"], acct["ACCOUNT_NAME"]
    i18n.ensure(["Ready to hand over", "When was it handed over?", "Defaults to the last meeting held.",
                 "Confirm handover", "Cancel", "What happens"])
    st.markdown(ENG_CSS, unsafe_allow_html=True)
    days = pd.to_numeric(acct.get("DAYS_ELAPSED"), errors="coerce")
    st.markdown(
        f"<div class='eng-hero post'><div class='eng-top'><span class='eng-chip'>Ready to hand over</span>"
        f"<span class='eng-acct'>{_html.escape(str(name))}</span></div>"
        f"<div class='eng-big'>Day {int(days) if pd.notna(days) else '–'} of 90</div>"
        f"<div class='eng-sub'>The 90-day engagement is complete. Record when the account moved to post activation.</div>"
        f"<div class='eng-bar'><i style='width:100%'></i></div></div>", unsafe_allow_html=True)
    _eng_what(["The account moves to Post Activation.",
               "The daily refresh then only updates consumption and insights.",
               "You can undo this any time from Edit engagement."],
              keep="Meetings, journey, use cases and contacts are kept.")
    default = last_meeting_date(aid) or date.today()
    picked = st.date_input("When was it handed over?", value=default, max_value=date.today(),
                           key=f"ho_date_{aid}", format="DD/MM/YYYY")
    st.caption("Defaults to the last meeting held.")
    c1, c2 = st.columns([1, 1.6])
    if c1.button("Cancel", key="ho_cancel", use_container_width=True):
        st.rerun()
    with c2.container(key="ho_confirm"):
        if st.button("Confirm handover", key="ho_ok", type="primary", use_container_width=True):
            set_handed_over(aid, picked)
            st.toast(f"{name} marked as handed over.", icon="🏁")
            st.rerun()


@st.dialog("Edit engagement", width="medium")
def _edit_engagement_dialog(owner, acct):
    aid, name = acct["ACCOUNT_ID"], acct["ACCOUNT_NAME"]
    # translate up front so switching steps inside the dialog never waits on a page-level flush
    i18n.ensure(["What would you like to do?", "Resume engagement", "Pause engagement", "Reset engagement",
                 "Remove from tracker", "Restart the 90-day clock right where it stopped.",
                 "Customer on hold? Stop the 90-day clock and pick it up later.",
                 "Start again from Pre Activation, for example after a long gap.",
                 "Take this account off your tracker list.", "Available while the 90-day clock is running.",
                 "Not needed after handover.", "What happens", "← Back", "Resume", "Pause", "Reset", "Remove",
                 "Why is it paused? (optional)", "I know the new activation start date", "Activation start",
                 "Move the stage back to Kickoff", "Remove account", "Active", "Paused", "Pre Activation",
                 "Post Activation", "Not started", "Handed over"])
    st.markdown(ENG_CSS, unsafe_allow_html=True)
    cls, chip, head, sub, prog, can_pause = _eng_state(acct)
    paused = pd.notna(acct.get("PAUSED_AT"))
    why = str(acct.get("STATUS_REASON") or "")
    st.markdown(
        f"<div class='eng-hero {cls}'><div class='eng-top'><span class='eng-chip'>{_html.escape(chip)}</span>"
        f"<span class='eng-acct'>{_html.escape(str(name))}</span></div>"
        f"<div class='eng-big'>{_html.escape(head)}</div><div class='eng-sub'>{_html.escape(sub)}</div>"
        f"<div class='eng-bar'><i style='width:{prog * 100:.0f}%'></i></div>"
        + (f"<div class='eng-why'>⏸ {_html.escape(why[len('Paused: '):])}</div>" if paused and why.startswith("Paused: ") else "")
        + "</div>", unsafe_allow_html=True)
    step = st.session_state.get("eng_step", "menu")

    if step == "menu":
        st.markdown("<div class='eng-q'>What would you like to do?</div>", unsafe_allow_html=True)
        if paused:
            _eng_option("resume", "▶", "green", "Resume engagement",
                        "Restart the 90-day clock right where it stopped.", "Resume", primary=True)
        else:
            _eng_option("pause", "⏸", "amber", "Pause engagement",
                        "Customer on hold? Stop the 90-day clock and pick it up later.", "Pause",
                        enabled=can_pause,
                        off="Available while the 90-day clock is running." if not handed_over(acct) else "Not needed after handover.")
        if handed_over(acct):
            _eng_option("undo_ho", "⟲", "green", "Undo handover",
                        "Move the account back to active engagement.", "Undo")
        _eng_option("reset", "↺", "", "Reset engagement",
                    "Start again from Pre Activation, for example after a long gap.", "Reset")
        _eng_option("remove", "✕", "red", "Remove from tracker",
                    "Take this account off your tracker list.", "Remove")
        return

    if step == "pause":
        _eng_step_head("⏸", "amber", "Pause engagement")
        _eng_what(["The 90-day clock stops today.",
                   "The account moves to Paused and won't be flagged for going quiet.",
                   "Resume any time to pick up on the same day of the 90."],
                  keep="Daily refresh keeps reading calls and emails.")
        reason = st.text_input("Why is it paused? (optional)", key="eng_pause_reason",
                               placeholder="e.g. Restarting in late January")

        def go():
            set_paused(owner, aid, True, reason.strip() or None)
            st.session_state["eng_step"] = "menu"
            st.toast(f"{name} paused.", icon="⏸️")
            st.rerun()
        _eng_actions("Pause engagement", "pause", go)

    elif step == "resume":
        _eng_step_head("▶", "green", "Resume engagement")
        left = pd.to_numeric(acct.get("ENGAGEMENT_DAYS_REMAINING"), errors="coerce")
        _eng_what(["The 90-day clock starts again today.",
                   (f"It continues with {int(left)} days left." if left > 0 else "It continues past day 90.")
                   if pd.notna(left) else "It continues where it stopped.",
                   "The account goes back to Active."],
                  keep="Nothing else changes.")

        def go():
            set_paused(owner, aid, False)
            st.session_state["eng_step"] = "menu"
            st.toast(f"{name} resumed.", icon="▶️")
            st.rerun()
        _eng_actions("Resume engagement", "resume", go)

    elif step == "reset":
        _eng_step_head("↺", "", "Reset engagement")
        _eng_what(["The account goes back to Pre Activation.",
                   "Meetings so far stop counting towards the 90 days.",
                   "Any pause or handover date is cleared.",
                   "The clock restarts at the next meeting, or the start date you set below."],
                  keep="Meetings, journey, use cases and contacts are kept.")
        use_start = st.toggle("I know the new activation start date", key="eng_rst_use_start")
        start = st.date_input("Activation start", value=date.today(), key="eng_rst_start") if use_start else None
        to_kickoff = st.toggle("Move the stage back to Kickoff", value=True, key="eng_rst_stage")

        def go():
            reset_engagement(owner, aid, start, to_kickoff)
            st.session_state["eng_step"] = "menu"
            st.toast(f"{name} reset to Pre Activation.", icon="🔄")
            st.rerun()
        _eng_actions("Reset engagement", "reset", go)

    elif step == "undo_ho":
        _eng_step_head("⟲", "green", "Undo handover")
        _eng_what(["The handover date is cleared.", "The account goes back to active engagement."],
                  keep="Nothing else changes.")

        def go():
            set_handed_over(aid, None)
            st.session_state["eng_step"] = "menu"
            st.toast(f"{name} is back in active engagement.", icon="↩️")
            st.rerun()
        _eng_actions("Undo handover", "undo_ho", go)

    elif step == "remove":
        _eng_step_head("✕", "red", "Remove from tracker")
        _eng_what([f"{name} disappears from {owner_names.get(owner, owner)}'s tracker.",
                   "If you add it again, its stage starts at Kickoff with no handover date."],
                  keep="Meetings, journey and notes are kept, so adding it back restores them.", red=True)

        def go():
            remove_account_row(owner, aid)
            st.session_state["eng_step"] = "menu"
            st.session_state.nav = "__portfolio__"
            st.toast(f"{name} removed.", icon="🗑️")
            st.rerun()
        _eng_actions("Remove account", "remove", go)  # red via .st-key-eng_go_remove


MAX_ATTACH_MB = 8
_URL_RE = re.compile(r"https?://[^\s<>\"']+")


def add_manual_meeting(owner, account_id, when, title, notes, links, files, in_gong=False):
    """Save one manually added meeting plus its links/uploads. Ids start with 'manual:' so Gong refreshes never touch them."""
    if not owner or not _OWNER_RE.match(str(owner)):
        raise RuntimeError("Invalid tracker owner")
    import base64
    import uuid
    mid = f"manual:{uuid.uuid4().hex}"
    me = viewer_login()
    summary = (notes or "").strip()
    session.sql(
        f"""INSERT INTO {base_table('MEETING')} (tracker_owner, meeting_id, account_id, meeting_date, title, short_summary,
              notes_summary, notes_rich, source, update_source, last_updated_by, last_updated_at)
            SELECT ?, ?, ?, TRY_TO_DATE(?), ?, ?, ?, PARSE_JSON(?), 'manual', 'manual', ?, CURRENT_TIMESTAMP()""",
        params=[owner, mid, account_id, when.isoformat(), title or "Meeting", summary or None, summary or None,
                json.dumps({"schema": "manual_v1", "recorded_in_gong": bool(in_gong)}), me],
    ).collect()
    rows = [("link", u, u, None, None, None) for u in links]
    seen = set()
    for up in files:
        if (up.name, up.size) in seen:
            continue
        seen.add((up.name, up.size))
        data = up.getvalue()
        kind = "image" if (up.type or "").startswith("image/") else "file"
        rows.append((kind, up.name, None, up.type, len(data), base64.b64encode(data).decode("ascii")))
    for kind, nm, url, mime, size, b64 in rows:
        session.sql(
            f"""INSERT INTO {base_table('MEETING_ATTACHMENT')} (tracker_owner, attachment_id, meeting_id, account_id, kind, name,
                  url, mime, size_bytes, content_b64, added_by) SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?""",
            params=[owner, uuid.uuid4().hex, mid, account_id, kind, nm, url, mime, size, b64, me],
        ).collect()
    q.clear()
    return mid


@st.dialog("Add a meeting", width="large")
def _add_meeting_dialog(default_account=None):
    i18n.ensure(["Add a meeting", "Customer", "Meeting date", "Title", "Meeting notes", "Links", "Photos or files",
                 "Save meeting", "Cancel", "Was this recorded by Gong?", "No accounts in this tracker yet.", "Add a title or some notes, links or files.",
                 "Paste Google Docs or any other links, one per line.",
                 "Photos of hand-drawn notes, screenshots, PDFs or documents (up to 8 MB each)."])
    if accounts.empty:
        st.info("No accounts in this tracker yet.")
        return
    ids = accounts["ACCOUNT_ID"].tolist()
    names = dict(zip(accounts["ACCOUNT_ID"], accounts["ACCOUNT_NAME"]))
    idx = ids.index(default_account) if default_account in ids else 0
    aid = st.selectbox("Customer", ids, index=idx, format_func=lambda a: names.get(a, a), key="add_mtg_acct")
    c1, c2 = st.columns([1, 2])
    when = c1.date_input("Meeting date", value=date.today(), max_value=date.today(), key="add_mtg_date", format="DD/MM/YYYY")
    title = c2.text_input("Title", key="add_mtg_title", placeholder="e.g. Architecture workshop")
    notes = st.text_area("Meeting notes", key="add_mtg_notes", height=180,
                         placeholder="What was discussed, decisions, next steps…")
    links_txt = st.text_area("Links", key="add_mtg_links", height=80,
                             placeholder="https://docs.google.com/document/d/…")
    st.caption("Paste Google Docs or any other links, one per line.")
    files = st.file_uploader("Photos or files", accept_multiple_files=True, key="add_mtg_files",
                             type=["png", "jpg", "jpeg", "heic", "gif", "webp", "pdf", "txt", "md", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "csv"])
    st.caption("Photos of hand-drawn notes, screenshots, PDFs or documents (up to 8 MB each).")
    in_gong = st.checkbox("Was this recorded by Gong?", value=False, key="add_mtg_gong")
    links = list(dict.fromkeys(_URL_RE.findall(links_txt or "")))
    too_big = [f.name for f in (files or []) if f.size > MAX_ATTACH_MB * 1024 * 1024]
    if too_big:
        st.warning("Too large (max 8 MB): " + ", ".join(too_big))
    has_content = bool((title or "").strip() or (notes or "").strip() or links or files)
    b1, b2 = st.columns(2)
    if b1.button("Save meeting", type="primary", use_container_width=True, key="add_mtg_ok",
                 disabled=not CAN_EDIT or not has_content or bool(too_big)):
        try:
            add_manual_meeting(OWNER, aid, when, (title or "").strip(), notes, links, list(files or []), in_gong)
        except Exception as e:
            st.error(f"Couldn't save the meeting: {e}")
        else:
            st.toast(f"Meeting added to {names.get(aid, aid)}.", icon="✅")
            st.rerun()
    if not has_content:
        st.caption("Add a title or some notes, links or files.")
    if b2.button("Cancel", use_container_width=True, key="add_mtg_cancel"):
        st.rerun()


def render_attachments(rows):
    """Links, photos and files saved with a manual meeting."""
    import base64
    links = [r for r in rows if r["KIND"] == "link"]
    imgs = [r for r in rows if r["KIND"] == "image"]
    others = [r for r in rows if r["KIND"] == "file"]
    if links:
        st.markdown('<div class="mt-lb">Links</div>', unsafe_allow_html=True)
        for r in links:
            label = "Google Doc" if "docs.google.com" in (r["URL"] or "") else (r["URL"] or "")[:70]
            st.markdown(f"[{label}]({r['URL']})")
    if imgs:
        st.markdown('<div class="mt-lb">Photos</div>', unsafe_allow_html=True)
        cols = st.columns(3)
        for i, r in enumerate(imgs):
            try:
                cols[i % len(cols)].image(base64.b64decode(r["CONTENT_B64"]), caption=r["NAME"], width="stretch")
            except Exception:
                cols[i % len(cols)].caption(f"Couldn't show {r['NAME']}")
    if others:
        st.markdown('<div class="mt-lb">Files</div>', unsafe_allow_html=True)
        for r in others:
            st.download_button(f"⬇ {r['NAME']}", base64.b64decode(r["CONTENT_B64"] or ""), file_name=r["NAME"],
                               mime=r["MIME"] or "application/octet-stream", key=f"att_{r['ATTACHMENT_ID']}")


STATUS_FILTER_CSS = """<style>
.at-flabel{font-size:.7rem;letter-spacing:.16em;text-transform:uppercase;font-weight:700;color:#8296AA}
[class*="st-key-statusrow_"] [data-testid="stButtonGroup"] button{font-size:.78rem!important;font-weight:600!important;padding:.18rem .85rem!important;
 border-radius:999px!important;border:1px solid #D6EAF5!important;background:#fff!important;color:#5B7388!important;transition:all .15s}
[class*="st-key-statusrow_"] [data-testid="stButtonGroup"] button:hover{border-color:#29B5E8!important;color:#0B3C5D!important}
[class*="st-key-statusrow_"] [data-testid="stButtonGroup"] button[aria-checked="true"],[class*="st-key-statusrow_"] [data-testid="stButtonGroup"] button[aria-pressed="true"],
[class*="st-key-statusrow_"] [data-testid="stButtonGroup"] button[data-selected="true"]{background:#E6F4FB!important;border-color:#29B5E8!important;color:#0B3C5D!important;box-shadow:0 0 0 3px rgba(41,181,232,.15)}
[class*="st-key-addrow_"]{margin-top:.55rem}
[class*="st-key-addrow_"] button{border:1.5px dashed #9CCBE3!important;background:#F7FBFE!important;color:#11567F!important;font-weight:600!important;
 border-radius:14px!important;min-height:2.6rem;transition:all .15s}
[class*="st-key-addrow_"] button:hover{border-color:#29B5E8!important;background:#E6F4FB!important;color:#0B3C5D!important}
</style>"""


def _sync_status_filter(src, keys):
    val = st.session_state.get(src)
    for k in keys:
        if k != src:
            st.session_state[k] = val


def _status_filter_row(key, all_keys, add_owner=None):
    """Secondary inline status filter; every tab shows the same selection (none selected = all)."""
    st.markdown(STATUS_FILTER_CSS, unsafe_allow_html=True)
    with st.container(key=f"statusrow_{key}"):
        c1, c2, c3 = st.columns([1, 7, 2], vertical_alignment="center")
        c1.markdown("<span class='at-flabel'>Status</span>", unsafe_allow_html=True)
        if c3.button("＋ Add account", key=f"add_acc_btn_{key}", use_container_width=True):
            _add_account_dialog(add_owner)
        return c2.pills("Filter by status", STATUS_OPTIONS, selection_mode="multi", key=key,
                        on_change=_sync_status_filter, args=(key, all_keys), label_visibility="collapsed")


def _all_accounts_table():
    """Home page: every set-up ACE's accounts in one table, with a tab per person."""
    ph = ",".join(["?"] * len(owner_options))
    allacc = q(f"SELECT * FROM {base_table('ACCOUNT')} WHERE TRACKER_OWNER IN ({ph})", params=owner_options)
    if allacc.empty or "TRACKER_OWNER" not in allacc.columns:
        st.info("No accounts loaded yet.")
        return
    kick = q(f"""SELECT m.tracker_owner, m.account_id, MIN(m.meeting_date) AS kickoff_derived
                 FROM {base_table('MEETING')} m JOIN {base_table('ACCOUNT')} a
                   ON a.tracker_owner = m.tracker_owner AND a.account_id = m.account_id
                 WHERE m.TRACKER_OWNER IN ({ph}) AND (a.reset_date IS NULL OR m.meeting_date > a.reset_date)
                   AND m.meeting_date <= CURRENT_DATE() AND m.meeting_id NOT LIKE 'email:%'
                 GROUP BY m.tracker_owner, m.account_id""", params=owner_options)
    allacc = add_engagement(allacc, kick)
    allacc["ACE"] = allacc["TRACKER_OWNER"].map(lambda o: owner_names.get(o, o))
    st.markdown("### 📋 All accounts")
    st.caption(f"Every account across {len(owner_options)} trackers. Pick a tab to see one person's accounts.")
    allacc = allacc.sort_values("ENGAGEMENT_DAYS_REMAINING", ascending=False, na_position="last")
    people = sorted({o for o in allacc["TRACKER_OWNER"].dropna().unique()},
                    key=lambda o: str(owner_names.get(o, o)).casefold())
    all_keys = ["sf_all"] + [f"sf_{o}" for o in people]
    tabs = st.tabs(["All"] + [str(owner_names.get(o, o)) for o in people], key="all_acc_tabs", on_change="rerun")
    with tabs[0]:
        if tabs[0].open:
            flt = _status_filter_row("sf_all", all_keys, st.session_state.get("_detected_user"))
            render_accounts_grid(allacc, show_owner=True, full_height=True, editable_status=True, key_prefix="all", status_filter=flt, add_owner=st.session_state.get("_detected_user"))
    for tab, o in zip(tabs[1:], people):
        if not tab.open:
            continue
        with tab:
            flt = _status_filter_row(f"sf_{o}", all_keys, o)
            render_accounts_grid(allacc[allacc["TRACKER_OWNER"] == o], show_owner=True, full_height=True, editable_status=True, key_prefix=o, status_filter=flt, add_owner=o)


LANDING_CSS = """
<style>
.at-hero{position:relative;overflow:hidden;border-radius:28px;padding:3.2rem 2rem 6.2rem;text-align:center;
 background:radial-gradient(1200px 400px at 85% -10%,rgba(41,181,232,.55),transparent 60%),
 radial-gradient(900px 380px at 5% 110%,rgba(113,211,255,.28),transparent 60%),
 linear-gradient(135deg,#071F33 0%,#0B3C5D 45%,#11567F 100%);
 box-shadow:0 24px 60px -24px rgba(7,31,51,.55)}
.at-hero:before{content:"";position:absolute;inset:0;opacity:.07;
 background-image:linear-gradient(#fff 1px,transparent 1px),linear-gradient(90deg,#fff 1px,transparent 1px);background-size:44px 44px}
.at-hero>*{position:relative}
.at-mark{width:58px;height:58px;margin:0 auto 1.1rem;border-radius:16px;display:flex;align-items:center;justify-content:center;
 background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.22);backdrop-filter:blur(6px)}
.at-hero .at-eyebrow{display:inline-block;font-size:.72rem;letter-spacing:.22em;text-transform:uppercase;font-weight:600;color:#9FE0FF!important;
 padding:.32rem .85rem;border:1px solid rgba(159,224,255,.35);border-radius:999px;margin-bottom:1.1rem;background:rgba(255,255,255,.05)}
.at-hero .at-title{font-size:3.1rem;font-weight:700;letter-spacing:-.02em;line-height:1.05;color:#fff!important;margin:0}
.at-hero .at-sub{max-width:640px;margin:.9rem auto 0;font-size:1.05rem;line-height:1.55;color:rgba(255,255,255,.8)!important}
.st-key-landing_picker{position:relative;margin-top:-4.4rem;background:#fff;border-radius:24px;padding:2rem 2.2rem 1.6rem;
 border:1px solid #D6EAF5;box-shadow:0 30px 70px -28px rgba(11,60,93,.45),0 6px 18px rgba(11,60,93,.08);max-width:720px;margin-left:auto;margin-right:auto}
.st-key-landing_picker:before{content:"";position:absolute;left:2.2rem;right:2.2rem;top:0;height:4px;border-radius:0 0 6px 6px;
 background:linear-gradient(90deg,#29B5E8,#11567F)}
.at-step{display:inline-flex;align-items:center;gap:.5rem;font-size:.72rem;letter-spacing:.16em;text-transform:uppercase;font-weight:700;color:#11567F}
.at-step b{display:inline-flex;width:22px;height:22px;border-radius:50%;align-items:center;justify-content:center;background:#29B5E8;color:#fff;font-size:.72rem;letter-spacing:0}
.at-q{font-size:1.9rem;font-weight:700;color:#0B3C5D;letter-spacing:-.01em;margin:.5rem 0 .15rem}
.at-hint{color:#5B6B7C;font-size:.98rem;margin-bottom:1.1rem}
.st-key-landing_picker .react-aria-ComboBox>div{min-height:62px!important;border-radius:16px!important;border:2px solid #29B5E8!important;background:#F4FAFD!important;
 padding-left:.6rem!important;transition:box-shadow .2s,border-color .2s;animation:atpulse 2.6s ease-in-out infinite}
.st-key-landing_picker .react-aria-ComboBox>div input{font-size:1.15rem!important}
.st-key-landing_picker .react-aria-ComboBox>div:hover,.st-key-landing_picker .react-aria-ComboBox>div:focus-within{border-color:#11567F!important;background:#fff!important;animation:none;box-shadow:0 0 0 5px rgba(41,181,232,.22)}
@keyframes atpulse{0%,100%{box-shadow:0 0 0 0 rgba(41,181,232,.38)}50%{box-shadow:0 0 0 9px rgba(41,181,232,0)}}
.st-key-landing_picker .st-key-open_my_tracker button{min-height:58px;border-radius:16px;font-size:1.08rem;font-weight:700;letter-spacing:.01em;border:none;
 color:#fff;background:linear-gradient(135deg,#0B3C5D 0%,#11567F 50%,#29B5E8 100%);box-shadow:0 14px 28px -14px rgba(17,86,127,.75);transition:transform .15s,box-shadow .15s}
.st-key-landing_picker .st-key-open_my_tracker button:hover{transform:translateY(-2px);box-shadow:0 20px 34px -14px rgba(17,86,127,.85);color:#fff}
.st-key-landing_picker .st-key-open_my_tracker{margin-top:.9rem}
.at-foot{display:flex;align-items:center;justify-content:center;gap:.5rem;margin-top:.9rem;color:#7B8CA0;font-size:.85rem}
.at-foot i{width:6px;height:6px;border-radius:50%;background:#36B37E;display:inline-block}
[data-testid="stAppViewContainer"]{background:linear-gradient(180deg,#EEF6FB 0,#FFFFFF 560px)}
.st-key-landing_setup{margin-top:1.8rem}
.st-key-landing_accounts h3{font-size:1.7rem!important;font-weight:700!important;color:#0B3C5D!important;letter-spacing:-.01em;padding:.2rem 0 .5rem!important}
.st-key-landing_setup [data-testid="stExpander"]{border:1px solid #D6EAF5!important;border-radius:20px!important;background:#fff;
 box-shadow:0 18px 44px -28px rgba(11,60,93,.5);overflow:hidden}
.st-key-landing_setup [data-testid="stExpander"]{box-shadow:inset 5px 0 0 #29B5E8,0 14px 34px -26px rgba(11,60,93,.5)!important}
.st-key-landing_setup [data-testid="stExpander"] summary{padding:.6rem 1.2rem .6rem 1.4rem!important;font-weight:600;font-size:1.02rem;color:#0B3C5D;
 background:linear-gradient(90deg,#F2F9FD,#fff);transition:background .15s;align-items:center}
.st-key-landing_setup [data-testid="stExpander"] summary:hover{background:linear-gradient(90deg,#E4F3FB,#F7FBFE)}
.st-key-landing_setup [data-testid="stExpander"] summary svg{color:#29B5E8;fill:#29B5E8}
.st-key-landing_setup [data-testid="stExpander"] summary:after{content:"3 steps";margin-left:auto;font-size:.72rem;font-weight:700;letter-spacing:.12em;
 text-transform:uppercase;color:#11567F;background:#E6F4FB;border:1px solid #C9E6F5;border-radius:999px;padding:.22rem .7rem;white-space:nowrap;flex:none}
.st-key-landing_setup [data-testid="stExpander"] summary [data-testid="stMarkdownContainer"] p{display:flex;align-items:center;gap:.65rem;margin:0}
.st-key-landing_setup [data-testid="stExpander"] summary [data-testid="stMarkdownContainer"] p:before{content:"";width:30px;height:30px;border-radius:9px;flex:none;
 background:#E6F4FB url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='18' height='18' viewBox='0 0 24 24' fill='none' stroke='%2311567F' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'><path d='M4.5 16.5c-1.5 1.3-2 5-2 5s3.7-.5 5-2c.7-.8.7-2.1-.1-2.9a2.2 2.2 0 0 0-2.9-.1z'/><path d='M12 15l-3-3a22 22 0 0 1 2-3.9A12.9 12.9 0 0 1 22 2c0 2.7-.8 7.5-6 11a22 22 0 0 1-4 2z'/><path d='M9 12H4s.6-3 2-4c1.6-1.1 5 0 5 0'/><path d='M12 15v5s3-.6 4-2c1.1-1.6 0-5 0-5'/></svg>") center/18px no-repeat}
.st-key-landing_setup [data-testid="stExpander"] [data-testid="stExpanderDetails"]{padding:1.1rem 1.1rem 1.3rem}
.st-key-landing_setup [data-testid="stExpander"] h4{color:#0B3C5D!important;font-weight:700!important;letter-spacing:-.005em}
.st-key-landing_setup [data-testid="stExpander"] [data-testid="stLayoutWrapper"]>[data-testid="stVerticalBlock"]{
 border:1px solid #D6EAF5!important;border-radius:18px!important;background:#fff;padding:1.05rem 1.1rem!important;
 box-shadow:inset 0 3px 0 #29B5E8,0 14px 34px -26px rgba(11,60,93,.55);transition:transform .2s,box-shadow .2s}
.st-key-landing_setup [data-testid="stExpander"] [data-testid="stLayoutWrapper"]>[data-testid="stVerticalBlock"]:hover{
 transform:translateY(-3px);box-shadow:inset 0 3px 0 #11567F,0 22px 44px -26px rgba(11,60,93,.65)}
.st-key-landing_setup [data-testid="stExpander"] [data-testid="stMarkdownContainer"] p,
.st-key-landing_setup [data-testid="stExpander"] [data-testid="stMarkdownContainer"] li{font-size:.92rem!important;line-height:1.55!important}
.st-key-landing_setup [data-testid="stExpander"] h4{font-size:1.15rem!important}
.st-key-landing_accounts [role=tablist]>:not([role=tab]){display:none!important}
.st-key-landing_accounts{margin-top:2.8rem;background:#fff;border:1px solid #D6EAF5;border-radius:26px;padding:1.9rem 1.9rem 1.3rem;
 box-shadow:0 28px 64px -36px rgba(11,60,93,.5)}
.st-key-landing_accounts [role=tablist]{gap:.3rem!important;background:#EEF5FA;padding:.35rem!important;border-radius:14px;border:none!important;width:fit-content;max-width:100%}
.st-key-landing_accounts [role=tab]{border-radius:10px!important;padding:.5rem 1.05rem!important;font-weight:600;color:#47647A!important;transition:background .15s,color .15s}
.st-key-landing_accounts [role=tab]:hover{color:#0B3C5D!important;background:rgba(255,255,255,.6)}
.st-key-landing_accounts [role=tab][aria-selected=true]{background:#fff!important;color:#0B3C5D!important;box-shadow:0 2px 10px rgba(11,60,93,.18)}
.st-key-landing_accounts [role=tablist] [class*="ighlight"],.st-key-landing_accounts [role=tablist]+div[style*="height"]{display:none!important}
.st-key-landing_accounts [data-testid="stDataFrame"]{border-radius:16px;overflow:hidden;border:1px solid #D6EAF5;box-shadow:0 10px 30px -26px rgba(11,60,93,.6)}
.st-key-landing_accounts [data-testid="stCaptionContainer"]{color:#6B7F92}
</style>
"""

LANDING_HERO = """
<div class="at-hero">
  <div class="at-mark"><svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 17l5-5 4 4 8-9"/><path d="M15 7h5v5"/></svg></div>
  <div class="at-eyebrow">Account Engineering &middot; Customer Activation</div>
  <div class="at-title">Activation Tracker</div>
  <div class="at-sub">One place to follow every customer from kickoff to handover. Progress, next steps and consumption are kept up to date automatically from Gong calls, usage data and account telemetry.</div>
</div>
"""


def _landing():
    st.markdown(LANDING_CSS + LANDING_HERO, unsafe_allow_html=True)

    # 1. Who are you? -- the primary action on this page
    me = st.session_state.get("_detected_user")
    me_ok = bool(me) and me in owner_options
    hint = (f"We recognised you as <b>{owner_names.get(me, me)}</b>. Open your tracker below, or choose a different name."
            if me_ok else "Select your name below to open your own activation tracker.")
    with st.container(key="landing_picker"):
        st.markdown(
            "<div style='text-align:center'><div class='at-step'><b>1</b>Get started</div>"
            "<div class='at-q'>Open your tracker</div>"
            f"<div class='at-hint'>{hint}</div></div>",
            unsafe_allow_html=True)
        if not owner_options:
            st.info("No one has set up a tracker yet.")
            if st.button("＋ Add a new person", key="open_new_person_empty", type="primary", use_container_width=True):
                _new_person_dialog()
        elif me_ok:
            st.session_state.setdefault("owner_pick_landing", me)
            st.selectbox(
                "Select your name", owner_options + [NEW_PERSON],
                format_func=_pick_label, key="owner_pick_landing",
                label_visibility="collapsed",
            )
            sel = st.session_state.get("owner_pick_landing")
            if sel == NEW_PERSON:
                if st.button("＋ Add a new person", key="open_new_person", type="primary", use_container_width=True):
                    _new_person_dialog()
            else:
                st.button("Open my tracker" if sel == me else f"Open {owner_names.get(sel, sel)}'s tracker",
                          key="open_my_tracker", type="primary", use_container_width=True,
                          on_click=_set_owner, args=("owner_pick_landing",))
            st.markdown("<div class='at-foot'><i></i>Portfolios are shared: anyone on the team can view and update any of them</div>",
                        unsafe_allow_html=True)
        else:
            st.selectbox(
                "Select your name", owner_options + [NEW_PERSON], index=None, placeholder="Select your name",
                format_func=_pick_label, key="owner_pick_landing",
                on_change=_set_owner, args=("owner_pick_landing",), label_visibility="collapsed",
            )
            if st.session_state.get("owner_pick_landing") == NEW_PERSON:
                if st.button("＋ Add a new person", key="open_new_person", type="primary", use_container_width=True):
                    _new_person_dialog()
            st.markdown("<div class='at-foot'><i></i>Portfolios are shared: anyone on the team can view and update any of them</div>",
                        unsafe_allow_html=True)

    # 3. Every account across all trackers
    if owner_options:
        with st.container(key="landing_accounts"):
            _all_accounts_table()


NEW_PERSON = "__new_person__"

SKILL_CATALOG_URI = "snow://skill_catalog/USER$CSHEATS.SKILL_SHARING.ACTIVATION_TRACKER_TEAM_V2/"
SKILL_INSTALL_LINK = ("coco://install_catalog_uri?uri="
                      "snow%3A%2F%2Fskill_catalog%2FUSER%24CSHEATS.SKILL_SHARING.ACTIVATION_TRACKER_TEAM_V2")


def coco_setup_prompt(owner):
    """One prompt that takes a new person from zero to a running daily refresh in Cortex Code."""
    who = owner or "<your Snowflake username>"
    return (
        "Set me up on the v2 team activation tracker, end to end, without stopping to ask unless something fails:\n"
        f"1. Install the skill activation-tracker-team-v2 from the skill catalogue: {SKILL_CATALOG_URI} "
        "(skip if it is already installed).\n"
        "2. Use my Snowhouse connection (account SFCOGSOPS-SNOWHOUSE_AWS_US_WEST_2), role SALES_ENGINEER, warehouse SNOWADHOC, "
        f"and check CURRENT_USER() is {who}.\n"
        "3. Refresh my v2 team activation tracker: this first run onboards every account I added in the app "
        "(a year of Gong calls and emails) and sends me the briefing.\n"
        "4. Then create the weekday 9am cloud automation at_v2_daily_refresh in my timezone with the restricted session "
        "scope TEMP.CSHEATS_SALES_MONITORING.AT_V2_REFRESH_RSS, exactly as the skill describes (I approve creating it), "
        "remove any local automation for the v2 tracker, run it once and confirm it succeeded.\n"
        "5. Tell me what was loaded, anything I still need to do (e.g. kickoff dates), confirm the Slack briefing arrived,, and when the next run is."
    )


@st.dialog("One last step: load your data with CoCo", width="large", icon=":material/rocket_launch:")
def _coco_setup_dialog(name, owner, n_accounts):
    """Opens straight after "Create tracker": the tracker exists but is empty until the CoCo skill loads Gong history."""
    st.success("It stays empty until CoCo loads your Gong meetings, emails and use cases. Do these three steps once, now.",
               title=f"Your tracker is created with {n_accounts} account{'s' if n_accounts != 1 else ''}, {name}",
               icon=":material/check_circle:")
    st.markdown("#### 1. Install the skill in Cortex Code Desktop")
    st.link_button("Install the v2 tracker skill", SKILL_INSTALL_LINK, type="primary", icon=":material/download:", width="stretch")
    st.caption("Opens Cortex Code Desktop and imports the skill from the skill catalogue. Already installed? Skip this.")
    st.markdown("#### 2. Copy this prompt and paste it into a new Cortex Code chat")
    st.code(coco_setup_prompt(owner), language=None, wrap_lines=True)
    st.caption("Use the copy icon at the top right of the box.")
    st.markdown("#### 3. Let it run")
    st.info("The first run reads a year of Gong calls and emails for every account and sends you a briefing. It then "
            "sets up the cloud refresh, which updates your tracker every weekday at 9am, even when your laptop is off, "
            "and emails you the briefing.", title="Takes 30-90 minutes the first time", icon=":material/schedule:")
    if st.button("Done, open my tracker", width="stretch", key="coco_setup_done"):
        st.rerun()


def _pick_label(o):
    return "＋ Add a new person" if o == NEW_PERSON else owner_names.get(o, o)


def register_person(owner, name, email, terms, picks):
    """Add a person to the picker (AT_TRACKER_USER) with their first accounts. Re-registering keeps existing data."""
    if not _OWNER_RE.match(owner):
        raise RuntimeError("Invalid Snowflake username")
    session.sql(
        f"""MERGE INTO {base_table('TRACKER_USER')} t
            USING (SELECT ? AS tracker_owner, ? AS display_name, ? AS email, PARSE_JSON(?) AS terms) s
            ON t.tracker_owner = s.tracker_owner
            WHEN MATCHED THEN UPDATE SET display_name = s.display_name, email = s.email, gong_match_terms = s.terms, active = TRUE
            WHEN NOT MATCHED THEN INSERT (tracker_owner, display_name, email, gong_match_terms, role_name, active, followup_drafts)
              VALUES (s.tracker_owner, s.display_name, s.email, s.terms, 'SALES_ENGINEER', TRUE, FALSE)""",
        params=[owner, name, email or None, json.dumps(terms)],
    ).collect()
    added = sum(1 for acc, start in picks if add_account_row(owner, acc, start))
    q.clear()
    return added


def _np_add_pick(acc, start):
    """Add the chosen account to the new person's list, then clear the search so the next one starts fresh."""
    st.session_state.setdefault("np_picks", []).append((acc, start))
    for k in ("np_term", "np_pick", "np_use_start", "np_start"):
        st.session_state.pop(k, None)


@st.dialog("Add a new person", width="large")
def _new_person_dialog():
    i18n.ensure(["Add a new person", "Your name", "Snowflake username", "Email", "Other names you go by in Gong (optional)", "Initial accounts",
                 "Find an account in Salesforce (type a name, then press Enter)", "🔍 Search", "Type at least 3 letters, then press **Enter** or click **Search**.", "Start typing the account name", "Matching accounts", "Activation start",
                 "I know the activation start date", "＋ Add this account to your list", "✓ Already in your list", "Create tracker", "Cancel", "Remove",
                 "Type at least 3 letters to search.", "No Salesforce accounts match that name."])
    me = viewer_login() or ""
    name = st.text_input("Your name", key="np_name", placeholder="e.g. Jane Smith")
    c1, c2 = st.columns(2)
    default_owner = "" if me.upper() in owner_names else me.upper()  # don't steer someone into an existing tracker
    owner = c1.text_input("Snowflake username", value=default_owner, key="np_owner", placeholder="e.g. JSMITH",
                          help="Must be the login you use with CoCo, so the daily refresh can find your tracker.").strip().upper()
    email = c2.text_input("Email", key="np_email", placeholder="jane.smith@snowflake.com").strip()
    terms_txt = st.text_input("Other names you go by in Gong (optional)", key="np_terms",
                              placeholder="e.g. Jenny Smith, J. Smith",
                              help="The refresh finds your meetings by looking for your name in Gong's attendee lists. "
                                   "Leave blank to use your name above; add others (comma separated) if Gong shows you differently.")
    terms = [t.strip() for t in (terms_txt or name or "").split(",") if t.strip()]

    st.markdown("**Initial accounts**")
    st.caption("Build a list of your accounts: search for each one, then add it to the list. Add as many as you like.")
    picks = st.session_state.setdefault("np_picks", [])
    _sc1, _sc2 = st.columns([5, 1], vertical_alignment="bottom")
    term = _sc1.text_input("Find an account in Salesforce (type a name, then press Enter)", key="np_term", placeholder="Account name, then press Enter")
    _sc2.button("🔍 Search", key="np_term_go", use_container_width=True)
    found = search_salesforce_accounts(term)
    if len((term or "").strip()) >= 3:
        if found.empty:
            st.caption("No Salesforce accounts match that name.")
        else:
            labels = {r["ACCOUNT_ID"]: f"{r['ACCOUNT_NAME']}  ·  {r['OWNER_AE'] or 'no AE'}  ·  {r['COUNTRY'] or ''}" for _, r in found.iterrows()}
            pc1, pc2 = st.columns([3, 1])
            pick = pc1.selectbox("Matching accounts", list(labels), format_func=lambda a: labels[a], key="np_pick")
            use_start = pc2.checkbox("I know the activation start date", key="np_use_start")
            start = st.date_input("Activation start", value=date.today(), key="np_start", format="DD/MM/YYYY") if use_start else None
            _in = any(p[0]["ACCOUNT_ID"] == pick for p in picks)
            st.button("✓ Already in your list" if _in else "＋ Add this account to your list", key="np_add",
                      type="secondary" if _in else "primary", disabled=_in, on_click=_np_add_pick,
                      args=(found[found["ACCOUNT_ID"] == pick].iloc[0].to_dict(), start))
    else:
        st.caption("Type at least 3 letters, then press **Enter** or click **Search**.")
    with st.container(border=True):
        st.markdown(f"**Your account list ({len(picks)})**")
        if not picks:
            st.caption("No accounts yet. Search above and add each one; they'll appear here.")
        for i, (acc, start) in enumerate(list(picks)):
            r1, r2 = st.columns([5, 1], vertical_alignment="center")
            r1.markdown(f"{i + 1}. **{acc['ACCOUNT_NAME']}**" + (f" · starts {start:%d/%m/%Y}" if start else ""))
            if r2.button("Remove", key=f"np_rm_{acc['ACCOUNT_ID']}", use_container_width=True):
                picks.pop(i)
                st.rerun(scope="fragment")

    taken = owner in owner_names
    if taken:
        st.warning(f"{owner} already has a tracker ({owner_names[owner]}). Saving renames it to the name above and adds these accounts to it.")
    ok = bool(name.strip()) and bool(_OWNER_RE.match(owner or "")) and bool(picks)
    b1, b2 = st.columns(2)
    if b1.button("Create tracker", type="primary", use_container_width=True, disabled=not ok, key="np_ok"):
        try:
            n = register_person(owner, name.strip(), email, terms or [name.strip()], picks)
        except Exception as e:
            st.error(f"Couldn't create the tracker: {e}")
        else:
            st.session_state.pop("np_picks", None)
            st.session_state.owner = owner
            st.session_state.nav = "__portfolio__"
            st.session_state["_np_done"] = (name.strip(), n)
            st.rerun()
    if b2.button("Cancel", use_container_width=True, key="np_cancel"):
        st.session_state.pop("np_picks", None)
        st.session_state.pop("owner_pick_landing", None)
        st.rerun()
    st.caption("Next: after you click **Create tracker**, a pop-up shows the one-time CoCo setup that loads your Gong history.")


def _set_owner(key):
    if st.session_state.get(key) == NEW_PERSON:
        return
    st.session_state.owner = st.session_state.get(key)
    st.session_state.nav = "__portfolio__"


def _go_home():
    st.session_state.owner = None
    st.session_state.pop("owner_pick_landing", None)


_users = q(f"SELECT tracker_owner, display_name FROM {base_table('TRACKER_USER')} "
           "WHERE COALESCE(active, TRUE) ORDER BY display_name")
owner_names = {} if _users.empty else dict(zip(_users["TRACKER_OWNER"], _users["DISPLAY_NAME"]))
owner_options = [o for o in owner_names if _OWNER_RE.match(str(o))]

if st.session_state.get("owner") not in owner_options:
    st.session_state.owner = None
if not st.session_state.owner:
    _landing()
    i18n.flush()
    st.stop()

OWNER = st.session_state.owner
CAN_EDIT = True
OWNER_NAME = owner_names.get(OWNER, OWNER)

accounts = q(f"SELECT * FROM {table('ACCOUNT')} ORDER BY account_name")
if accounts.empty or "ACCOUNT_NAME" not in accounts.columns:
    st.info(f"No accounts loaded for {OWNER_NAME} yet. Add one from Home, or their setup may still be running.")
    i18n.flush()
    st.stop()
accounts = live_data.overlay_accounts(q, accounts)
if "CURRENT_STAGE" in accounts.columns:
    accounts["CURRENT_STAGE"] = accounts["CURRENT_STAGE"].replace({"Discovery": "Kickoff"})

import html as _html
_initials = "".join(w[0] for w in str(OWNER_NAME).split()[:2]).upper() or "?"
st.sidebar.markdown(
    """<style>
.at-who{display:flex;align-items:center;gap:.8rem;padding:.85rem .9rem;border-radius:16px;margin-bottom:.55rem;
 background:linear-gradient(135deg,rgba(255,255,255,.14),rgba(255,255,255,.05));border:1px solid rgba(255,255,255,.18);
 box-shadow:0 12px 26px -16px rgba(0,0,0,.55)}
.at-who-av{flex:none;width:42px;height:42px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;
 font-size:.95rem;letter-spacing:.02em;color:#fff;background:linear-gradient(135deg,#29B5E8,#11567F);box-shadow:0 0 0 2px rgba(255,255,255,.35)}
.at-who-l{font-size:.62rem;letter-spacing:.16em;text-transform:uppercase;font-weight:700;color:#9FE0FF}
.at-who-n{font-size:1.05rem;font-weight:700;color:#fff;line-height:1.2}
</style>"""
    f"<div class='at-who'><div class='at-who-av'>{_html.escape(_initials)}</div>"
    f"<div><div class='at-who-l'>Viewing portfolio of</div><div class='at-who-n'>{_html.escape(str(OWNER_NAME))}</div></div></div>",
    unsafe_allow_html=True)
st.sidebar.button("← Home · switch tracker", key="nav_home", use_container_width=True, on_click=_go_home,
                  help="Go back to Home to open a different tracker")
i18n.toggle()


def _refresh_live():
    live_cache.clear(OWNER)
    for k in ("_lc_new", "_lc_asof", "_lc_touched"):
        st.session_state.pop(k, None)
    _lc_index.clear()
    st.cache_data.clear()


if st.session_state.get("_pending_sync"):
    st.success("Change saved. Reload the app to sync it everywhere.", icon="✅")

i18n.protect(list(accounts["ACCOUNT_NAME"]) + [OWNER_NAME] + [x for c in ("OWNER_AE", "SE", "MANAGER") if c in accounts
                                                              for x in accounts[c].dropna().unique()])
if accounts.empty:
    st.info(f"No accounts loaded for {OWNER_NAME} yet. Their setup may still be running.")
    i18n.flush()
    st.stop()

# Meetings on or before a reset date no longer start the clock (see reset_engagement).
_kickoff = q(f"SELECT m.account_id, MIN(m.meeting_date) AS kickoff_derived FROM {table('MEETING')} m "
             f"JOIN {table('ACCOUNT')} a ON a.account_id = m.account_id "
             f"WHERE (a.reset_date IS NULL OR m.meeting_date > a.reset_date) AND m.meeting_date <= CURRENT_DATE() "
             f"AND m.meeting_id NOT LIKE 'email:%' GROUP BY m.account_id")
accounts = add_engagement(accounts, _kickoff)


ENGAGEMENT_SECTIONS = ["Pre-kickoff", "Days 0-30", "Days 30-60", "Days 60-90", "Days 90+ Active Engagement",
                       "Paused", "Post Activation"]


def handed_over(row) -> bool:
    """Post activation only when the owner ticked 'handed over'; past 90 days alone stays active."""
    return pd.notna(row.get("HANDED_OVER_DATE"))


def _engagement_section(row):
    d = row.get("DAYS_ELAPSED")
    if handed_over(row):
        return "Post Activation"
    if pd.notna(row.get("PAUSED_AT")):
        return "Paused"
    if pd.isna(d):
        return "Pre-kickoff"
    if d < 30:
        return "Days 0-30"
    if d < 60:
        return "Days 30-60"
    if d < 90:
        return "Days 60-90"
    return "Days 90+ Active Engagement"


if "HANDED_OVER_DATE" not in accounts.columns:
    accounts["HANDED_OVER_DATE"] = None
accounts["ENGAGEMENT_SECTION"] = accounts.apply(_engagement_section, axis=1)
accounts["_SECTION_ORDER"] = accounts["ENGAGEMENT_SECTION"].map(ENGAGEMENT_SECTIONS.index)
accounts["_SORT_KEY"] = accounts["DAYS_ELAPSED"].fillna(-1)
accounts = accounts.sort_values(["_SECTION_ORDER", "_SORT_KEY", "ACCOUNT_NAME"]).reset_index(drop=True)

names = accounts["ACCOUNT_NAME"].tolist()
if st.session_state.get("nav") not in (["__portfolio__", "__pulse__", "__consumption__", "__hygiene__", "__actionitems__"] + names):
    st.session_state.nav = "__portfolio__"


def _nav(v):
    st.session_state.nav = v


icon_by_name = dict(zip(
    accounts["ACCOUNT_NAME"],
    accounts["HEALTHY_PCT"].map(health_icon),
))
st.sidebar.button(
    "Portfolio Overview", key="nav_portfolio", use_container_width=True,
    type="primary" if st.session_state.nav == "__portfolio__" else "secondary",
    on_click=_nav, args=("__portfolio__",),
)
st.sidebar.button(
    "Account Pulse", key="nav_pulse", use_container_width=True,
    type="primary" if st.session_state.nav == "__pulse__" else "secondary",
    on_click=_nav, args=("__pulse__",),
)
st.sidebar.button(
    "Consumption", key="nav_consumption", use_container_width=True,
    type="primary" if st.session_state.nav == "__consumption__" else "secondary",
    on_click=_nav, args=("__consumption__",),
)
st.sidebar.button(
    "Salesforce Hygiene", key="nav_hygiene", use_container_width=True,
    type="primary" if st.session_state.nav == "__hygiene__" else "secondary",
    on_click=_nav, args=("__hygiene__",),
)
st.sidebar.button(
    "Action Items", key="nav_actionitems", use_container_width=True,
    type="primary" if st.session_state.nav == "__actionitems__" else "secondary",
    on_click=_nav, args=("__actionitems__",),
)
hygiene.friday_reminder(st, q, session, base_table, viewer_login(), lambda: _nav("__hygiene__"))
st.sidebar.markdown("**Accounts**")
for sec in ENGAGEMENT_SECTIONS:
    members = accounts[accounts["ENGAGEMENT_SECTION"] == sec]
    if members.empty:
        continue
    st.sidebar.caption(sec)
    for _, a in members.iterrows():
        nm = a["ACCOUNT_NAME"]
        st.sidebar.button(
            f"{icon_by_name.get(nm, '')} {nm}".strip(),
            key=f"acct_{a['ACCOUNT_ID']}",
            use_container_width=True,
            type="primary" if nm == st.session_state.nav else "secondary",
            on_click=_nav, args=(nm,),
        )
if st.sidebar.button("＋ Add account", key="add_acc_btn_sidebar", use_container_width=True):
    _add_account_dialog(OWNER)
if st.sidebar.button("＋ Add meeting", key="add_mtg_btn_sidebar", use_container_width=True, disabled=not CAN_EDIT):
    _cur = accounts.loc[accounts["ACCOUNT_NAME"] == st.session_state.nav, "ACCOUNT_ID"]
    _add_meeting_dialog(_cur.iloc[0] if not _cur.empty else None)
_asof_slot = st.sidebar.empty()  # filled at the end of the run, once we know which stored results the page used
_last = q(f"SELECT MAX(run_ts) AS run_ts FROM {table('REFRESH_LOG')}")
if not _last.empty and pd.notna(_last.iloc[0]["RUN_TS"]):
    st.sidebar.caption(f"Last refreshed {fmt_date(_last.iloc[0]['RUN_TS'])}")

# ---------------------------------------------------------------- Portfolio
if st.session_state.nav == "__portfolio__":
    st.title("Portfolio Overview")
    if st.session_state.get("_np_done"):
        _nm, _n = st.session_state.pop("_np_done")
        st.success(f"Welcome, {_nm}! Your tracker is ready with {_n} account{'s' if _n != 1 else ''}.")
        _coco_setup_dialog(_nm, OWNER, _n)

    st.markdown(PF_CSS, unsafe_allow_html=True)
    st.markdown(_section("Accounts by stage", "#1f6feb"), unsafe_allow_html=True)
    counts = accounts["CURRENT_STAGE"].value_counts().reindex(STAGES).fillna(0).astype(int)
    chart_df = counts.reset_index()
    chart_df.columns = ["Stage", "Accounts"]
    chart_df["Stage"] = chart_df["Stage"].map(lambda s: STAGE_LABEL.get(s, s))
    _stage_names = [STAGE_LABEL.get(s, s) for s in STAGES]
    bar = (
        alt.Chart(chart_df)
        .mark_bar(cornerRadiusTopLeft=8, cornerRadiusTopRight=8, size=64, color="#1f6feb")
        .encode(
            x=alt.X("Stage:N", sort=_stage_names, title=None,
                    axis=alt.Axis(labelAngle=0, labelLimit=140, labelColor="#334a68", labelFontWeight=600, domain=False, ticks=False)),
            y=alt.Y("Accounts:Q", title=None, axis=alt.Axis(tickMinStep=1, grid=True, gridColor="#eef2f8", domain=False, ticks=False, labelColor="#6b7b92")),
            color=alt.Color("Stage:N", sort=_stage_names, legend=None,
                            scale=alt.Scale(domain=_stage_names, range=STAGE_COLOURS)),
            tooltip=["Stage", "Accounts"],
        )
        .properties(height=240)
        .configure_view(strokeWidth=0)
    )
    with st.container(key="pf_chart"):
        st.altair_chart(bar, use_container_width=True)

    st.markdown('<div class="pf-cap">Who\'s in each stage' + ('<span style="text-transform:none;letter-spacing:0;font-weight:500;color:#8a97ab"> · drag an account to move it</span>' if CAN_EDIT else '') + '</div>', unsafe_allow_html=True)
    board = {"can_edit": bool(CAN_EDIT), "stages": [
        {"key": stg, "name": i18n.tr(STAGE_LABEL.get(stg, stg)), "definition": i18n.tr(STAGE_DEFS[stg]), "colour": STAGE_COLOURS[i],
         "members": [{"id": r["ACCOUNT_ID"], "name": r["ACCOUNT_NAME"], "icon": health_icon(r.get("HEALTHY_PCT"))}
                     for _, r in accounts[accounts["CURRENT_STAGE"] == stg].iterrows()]}
        for i, stg in enumerate(STAGES)]}
    moved = stage_board(data=board, key="stage_board", on_moved_change=lambda: None).moved
    if moved and moved.get("stage") in STAGES:
        _cur = accounts.loc[accounts["ACCOUNT_ID"] == moved["account_id"], "CURRENT_STAGE"]
        if _cur.empty or _cur.iloc[0] != moved["stage"]:
            set_stage(moved["account_id"], moved["stage"])
            st.rerun()
    st.markdown('<div style="height:1.6rem"></div>', unsafe_allow_html=True)

    st.markdown(_section("Accounts", "#6b3fd1"), unsafe_allow_html=True)
    with st.container(key="pf_grid"):
        _flt = _status_filter_row("sf_portfolio", ["sf_portfolio"], OWNER)
        render_accounts_grid(accounts, full_height=True, editable_status=True, key_prefix="portfolio", status_filter=_flt, add_owner=OWNER)

# ------------------------------------------------------------ Account Pulse
elif st.session_state.nav == "__pulse__":
    st.title("Account Pulse")
    portfolio_insights(st, q, table, accounts, OWNER, OWNER_NAME, _nav, show_heading=False)


# ------------------------------------------------------------- Consumption
elif st.session_state.nav == "__consumption__":
    consumption_view(st, q, table, accounts, OWNER)


# ------------------------------------------------------- Salesforce hygiene
elif st.session_state.nav == "__hygiene__":
    _me = q(f"SELECT email FROM {base_table('TRACKER_USER')} WHERE tracker_owner = ?", params=[OWNER])
    hygiene.render(st, q, table, accounts, OWNER_NAME, _me.iloc[0]["EMAIL"] if not _me.empty else "",
                   resolve_sf_use_case)


# --------------------------------------------------------------- Action items
elif st.session_state.nav == "__actionitems__":
    actions_view(st, q, table, accounts, OWNER, OWNER_NAME, CAN_EDIT,
                 mark_commitment_done, _mark_step_done)

# ----------------------------------------------------------------- Customer
else:
    name = st.session_state.nav
    acct = accounts[accounts["ACCOUNT_NAME"] == name].iloc[0]
    aid = acct["ACCOUNT_ID"]

    _eng, _tone = engagement_label(acct)
    st.title(f"{name} :{_tone}-badge[{_eng}]" if _eng else name, anchor=False)
    _days_in = pd.to_numeric(acct.get("DAYS_ELAPSED"), errors="coerce")
    st.caption(
        f"{val(acct.get('INDUSTRY'))} · {val(acct.get('REGION'))} · "
        f"AE {val(acct.get('OWNER_AE'))} · SE {val(acct.get('SE'))} · Manager {val(acct.get('MANAGER'))}"
    )
    _hp = acct.get("HEALTHY_PCT")
    _pills = []
    if pd.notna(_hp):
        _col = {"green": "green", "amber": "orange", "red": "red"}[live_data.healthy_band(float(_hp))]
        _pills = [f":{_col}-badge[Healthy consumption {float(_hp):,.0f}%]",
                  f":gray-badge[Target: {money(acct.get('HEALTHY_TARGET')).replace('$', chr(92) + '$')}, Actual: {money(acct.get('ACTUAL_CONSUMPTION')).replace('$', chr(92) + '$')}]"]
        if pd.notna(acct.get("MONTHS_IN_CATEGORY")):
            _pills.append(f":gray-badge[{acct.get('MONTHS_IN_CATEGORY')}]")
    # Go-live from the linked Salesforce use case (SDA_USE_CASE_VIEW.GO_LIVE_DATE)
    _uc = resolve_sf_use_case(aid) if re.fullmatch(r"001[A-Za-z0-9]{12}([A-Za-z0-9]{3})?", str(aid or "")) else None
    _gl = pd.to_datetime(_uc.get("GO_LIVE_DATE"), errors="coerce") if _uc is not None else pd.NaT
    if _uc is None:
        _pills.append(":gray-badge[:material/rocket_launch: Go-live: no Salesforce use case linked]")
    elif pd.isna(_gl):
        _pills.append(":orange-badge[:material/rocket_launch: No go-live date in Salesforce]")
    else:
        _past = _gl.normalize() < pd.Timestamp.today().normalize()
        _pills.append(f":{'gray' if _past else 'blue'}-badge[:material/rocket_launch: Go-live {_gl.strftime('%-d %b %Y')}]")
    if _pills:
        st.markdown(" ".join(_pills))
    st.markdown(ENG_CSS, unsafe_allow_html=True)
    _sf_col, _eng_col = st.columns([3.4, 2.6], vertical_alignment="center")
    with _sf_col:
        salesforce_links(aid, _uc)
    with _eng_col.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", key="eng_actions"):
        if not handed_over(acct) and pd.notna(_days_in) and _days_in >= 90:
            with st.container(key="ho_btn", width="content"):
                if st.button("Mark as handed over", key="ho_open", icon=":material/flag:"):
                    _handover_dialog_v2(acct)
        with st.container(key="eng_edit_btn", width="content"):
            if st.button("Edit engagement", key="eng_edit_open", icon=":material/tune:"):
                st.session_state["eng_step"] = "menu"
                _edit_engagement_dialog(OWNER, acct)
    _why = str(acct.get("STATUS_REASON") or "")
    if pd.notna(acct.get("PAUSED_AT")) and _why.startswith("Paused: "):
        st.caption(f"⏸️ {_why}")

    # Tabs render lazily, so load every tab's styles up front: several tabs share classes
    # (e.g. Use Cases tiles use the Weekly Pulse grid) and would otherwise lose their layout.
    st.markdown("".join([PULSE_CSS, WP_CSS, CONS_CSS, USECASE_CSS, MEETING_CSS, OVERVIEW_CSS, JOURNEY_CSS,
                         ARCH_CSS, WAF_CSS]).replace("</style><style>", "\n"), unsafe_allow_html=True)
    t_week, t_ov, t_journey, t_arch, t_mtg, t_email, t_notes, t_con, t_waf = st.tabs(
        ["Weekly Pulse", "Account Overview", "Customer Journey", "Architecture", "Meetings", "Emails", "Use Cases", "Consumption", "WAF Assessment"],
        key=f"acct_tabs_{aid}", on_change="rerun",
    )

    # Account Overview
    with t_ov:
        if t_ov.open:
            render_account_overview(acct, aid)

    # Weekly Pulse
    with t_week:
        if t_week.open:
            render_weekly_pulse(st, alt, cq, aid, name)

    # Customer Journey
    with t_journey:
        if t_journey.open:
            js = q(f"SELECT phase, phase_order, step, step_order, description, status, decision, notes, updated_at, "
                   f"update_source, manual_checks_met, manual_by "
                   f"FROM {table('CUSTOMER_JOURNEY_STEP')} WHERE account_id=? "
                   f"ORDER BY phase_order, step_order", [aid])
            if js.empty:
                st.info("No customer journey captured yet.")
            else:
                render_journey(aid, js, journey_signals(q, table, accounts, acct, OWNER))

    # Roadmap — high-level direction inferred from notes, meetings and account-team updates
    with t_notes:
        if t_notes.open:
            uc = q(f"SELECT * FROM {table('USE_CASE')} WHERE account_id=? ORDER BY use_case_name", [aid])
            render_use_cases(aid, group_use_cases(uc.to_dict('records')), acct)

    # Architecture
    with t_arch:
        if t_arch.open:
            arch = q(f"SELECT summary, diagram_dot, diagram_stage_path, diagram_generated_at, diagram_dot_prev "
                     f"FROM {table('ARCHITECTURE')} WHERE account_id=?", [aid])
            if arch.empty or not (arch.iloc[0].get("SUMMARY")):
                reason, prompt = architecture_gap(acct, aid)
                st.info(f"No architecture captured yet.\n\n**Why:** {reason}")
                st.markdown("**To populate it and keep it refreshed**, run this in CoCo "
                            f"(as {OWNER_NAME}, connected to Snowhouse with the `SALES_ENGINEER` role):")
                try:
                    st.code(prompt, language=None, wrap_lines=True)
                except TypeError:  # older Streamlit builds without wrap_lines
                    st.code(prompt, language=None)
            src_all = q(f"SELECT source_name, data_type, direction, ingestion_pattern, status, notes, profile "
                        f"FROM {table('DATA_SOURCE')} WHERE account_id=? ORDER BY source_name", [aid])
            pl = q(f"SELECT layer, purpose, tooling, notes FROM {table('PIPELINE_LAYER')} "
                   f"WHERE account_id=? ORDER BY layer_order", [aid])
            dec = q(f"SELECT decided_on, decision FROM {table('ARCHITECTURE_DECISION')} "
                    f"WHERE account_id=? ORDER BY decided_on DESC NULLS LAST", [aid])
            info = arch.iloc[0].to_dict() if not arch.empty else {}
            if not (src_all.empty and pl.empty and dec.empty) or info.get("DIAGRAM_DOT") or info.get("DIAGRAM_STAGE_PATH"):
                info["_AID"], info["_NAME"] = aid, name
                render_architecture_details(info, src_all, pl, dec)
            else:
                diagram_edit_button(aid, name, None, False)

    # Meetings
    with t_mtg:
        if t_mtg.open:
            mtg = q(f"SELECT meeting_id, meeting_date, title, short_summary, progression_update, "
                    f"implementation_notes, notes_rich, source FROM {table('MEETING')} WHERE account_id=? "
                    f"ORDER BY meeting_date DESC, last_updated_at DESC", [aid])
            if mtg.empty:
                st.info("No meetings captured yet. CoCo pulls and parses these from Gong on refresh, or add one with ＋ Add meeting.")
                if st.button("＋ Add meeting", key=f"add_mtg_btn_{aid}", disabled=not CAN_EDIT):
                    _add_meeting_dialog(aid)
            else:
                render_meetings_tab(mtg, aid)

    # Emails (Gong-captured; read from the owner's extraction ledger, never raw bodies)
    with t_email:
        if t_email.open:
            em = q(f"SELECT meeting_id, synthesis FROM {table('TRANSCRIPT_EXTRACTION')} "
                   "WHERE account_id = ? AND meeting_id LIKE 'email:%' AND status = 'applied'", [aid])
            if em.empty:
                st.info("No emails captured yet. CoCo pulls Gong-captured customer and partner emails on refresh.")
            else:
                rows = []
                for _, r in em.iterrows():
                    syn = as_object(r["SYNTHESIS"])
                    src = syn.get("source") or {}
                    rows.append((src.get("email", {}).get("sent_at") or src.get("meeting_date") or "", r["MEETING_ID"], syn, src))
                rows.sort(key=lambda x: x[0], reverse=True)
                closed = q(f"SELECT step_id, recommendation, source_signals FROM {table('NEXT_STEP')} "
                           "WHERE account_id = ? AND status = 'done'", [aid])
                render_emails_tab(rows, closed)

    # Consumption
    with t_con:
        if t_con.open:
            account_consumption_tab(st, alt, q, table, accounts, acct, OWNER)

    # WAF Assessment
    with t_waf:
        if t_waf.open:
            waf = q(f"SELECT * FROM {table('WAF_ASSESSMENT')} WHERE account_id=? "
                    f"ORDER BY run_date DESC LIMIT 1", [aid])
            if waf.empty:
                st.info("No WAF assessment yet. Run the Well-Architected Framework assessment skill "
                        "on-demand via CoCo.")
            else:
                w = waf.iloc[0]
                findings = w.get("FINDINGS")
                data = None
                if findings is not None and (isinstance(findings, (dict, list)) or (isinstance(findings, str) and findings.strip())):
                    try:
                        data = findings if isinstance(findings, dict) else json.loads(findings)
                    except Exception:
                        data = None

                if data and data.get("schema") == "waf_rich_v1":
                    render_waf_rich(name, w, data)
                else:
                    render_waf_legacy(w, data)

_LC.flush()
with _asof_slot.container():
    _asof = (st.session_state.get("_lc_asof") or {}).get(OWNER)
    if _asof is not None and pd.notna(_asof) and getattr(_asof, "tzinfo", None) is not None:
        try:
            _asof = _asof.tz_convert(st.context.timezone or "Australia/Melbourne")
        except Exception:
            pass
    st.caption(f"Salesforce & consumption data as of {_asof:%-d %b %-I:%M%p}" if _asof is not None and pd.notna(_asof)
               else "Salesforce & consumption data: live")
    st.button("↻ Refresh live data", key="lc_refresh", use_container_width=True, on_click=_refresh_live,
              help="Re-read Salesforce and consumption figures now instead of using today's stored copy (slower)")
i18n.flush()
