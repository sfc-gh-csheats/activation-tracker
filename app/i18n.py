"""UI translation for the Activation Tracker.

English is the source language. Curated strings (OVERRIDES) cover the main chrome; everything else is
translated once by a glossary-guided model and cached in AT_I18N_CACHE for all users. Numbers, dates,
currency and names are protected as tokens so cached sentences are reusable and nothing is mistranslated.
"""
import hashlib
import html as _html
import json
import re

import streamlit as st

LANGS = {"en": "English", "ja": "日本語", "zh": "简体中文", "ko": "한국어", "hi": "हिन्दी"}
_LANG_NAMES = {
    "ja": "Japanese",
    "zh": "Simplified Chinese (Mandarin, mainland China usage)",
    "ko": "Korean",
    "hi": "Hindi (Devanagari script; common English business/technical words may stay in English as in Indian offices)",
}
_MODELS = ("claude-sonnet-4-5", "llama3.3-70b")
_MAX_PER_FLUSH = 240
_BATCH = 10

# English -> (ja, zh, ko, hi)
OVERRIDES = {
    "Salesforce Hygiene": ("Salesforce 衛生管理", "Salesforce 数据整理", "Salesforce 정리", "Salesforce हाइजीन"),
    "Salesforce hygiene reminder": ("Salesforce 衛生管理のリマインダー", "Salesforce 数据整理提醒", "Salesforce 정리 알림", "Salesforce हाइजीन रिमाइंडर"),
    "Open Salesforce Hygiene": ("Salesforce 衛生管理を開く", "打开 Salesforce 数据整理", "Salesforce 정리 열기", "Salesforce हाइजीन खोलें"),
    "Dismiss": ("閉じる", "关闭", "닫기", "खारिज करें"),
    "Healthy consumption": ("健全な消費", "健康消耗", "건전한 소비", "स्वस्थ खपत"),
    "On healthy pace": ("健全なペース", "进度健康", "건전 페이스", "स्वस्थ गति पर"),
    "% of Healthy Target": ("健全目標比 %", "占健康目标 %", "건전 목표 대비 %", "स्वस्थ लक्ष्य का %"),
    "Healthy Target": ("健全目標", "健康目标", "건전 목표", "स्वस्थ लक्ष्य"),
    "Healthy consumption target": ("健全消費の目標", "健康消耗目标", "건전 소비 목표", "स्वस्थ खपत लक्ष्य"),
    "Consumed on Contract": ("契約内の消費額", "合同内已消耗", "계약 내 소비액", "अनुबंध पर खपत"),
    "healthy target and actual": ("健全目標と実績", "健康目标与实际", "건전 목표와 실적", "स्वस्थ लक्ष्य और वास्तविक"),
    "at or above healthy consumption target": ("健全消費の目標以上", "达到或超过健康消耗目标", "건전 소비 목표 이상", "स्वस्थ खपत लक्ष्य पर या उससे ऊपर"),
    "no healthy target yet": ("健全目標はまだありません", "暂无健康目标", "건전 목표 아직 없음", "अभी कोई स्वस्थ लक्ष्य नहीं"),
    "Portfolio Overview": ("ポートフォリオ概要", "客户组合总览", "포트폴리오 개요", "पोर्टफ़ोलियो अवलोकन"),
    "Account Pulse": ("アカウントパルス", "客户动态", "계정 펄스", "अकाउंट पल्स"),
    "Consumption": ("消費", "消耗量", "소비량", "खपत"),
    "Action Items": ("アクション項目", "待办事项", "액션 아이템", "एक्शन आइटम"),
    "← Home · switch tracker": ("← ホーム・トラッカー切替", "← 返回首页 · 切换跟踪器", "← 홈 · 트래커 전환", "← होम · ट्रैकर बदलें"),
    "Viewing portfolio of": ("表示中のポートフォリオ", "当前查看的客户组合", "보고 있는 포트폴리오", "देखा जा रहा पोर्टफ़ोलियो"),
    "Accounts": ("アカウント", "客户", "계정", "अकाउंट"),
    "＋ Add account": ("＋ アカウントを追加", "＋ 添加客户", "＋ 계정 추가", "＋ अकाउंट जोड़ें"),
    "Pre-kickoff": ("キックオフ前", "启动前", "킥오프 전", "किकऑफ़ से पहले"),
    "Post Activation": ("アクティベーション後", "激活后", "활성화 이후", "एक्टिवेशन के बाद"),
    "Pre Activation": ("アクティベーション前", "激活前", "활성화 이전", "एक्टिवेशन से पहले"),
    "Active": ("アクティブ", "进行中", "진행 중", "सक्रिय"),
    "Kickoff": ("キックオフ", "启动", "킥오프", "किकऑफ़"),
    "Foundations": ("基盤構築", "基础搭建", "기반 구축", "फ़ाउंडेशन"),
    "Use-Case Build": ("ユースケース構築", "用例构建", "유스케이스 구축", "यूज़-केस निर्माण"),
    "Going Live": ("本番稼働へ", "即将上线", "본 가동 진행 중", "गो-लाइव हो रहा है"),
    "Adoption/Expansion": ("定着・拡大", "推广与扩展", "도입·확장", "अपनाना/विस्तार"),
    "Pre-activation and the initial kickoff meeting.": (
        "アクティベーション前の準備と最初のキックオフミーティング。", "激活前准备及首次启动会议。",
        "활성화 이전 단계와 첫 킥오프 미팅.", "एक्टिवेशन से पहले की तैयारी और पहली किकऑफ़ मीटिंग।"),
    "Ready phase of the build: security set up, no data ingested yet.": (
        "構築のReadyフェーズ。セキュリティを設定中で、データはまだ取り込まれていません。",
        "构建的 Ready 阶段:正在配置安全设置,尚未导入数据。",
        "구축의 Ready 단계: 보안 설정 중이며 아직 데이터가 적재되지 않았습니다.",
        "बिल्ड का Ready चरण: सुरक्षा सेटअप जारी है, अभी तक कोई डेटा इन्जेस्ट नहीं हुआ।"),
    "Run phase of the build: ingestion, data and workloads.": (
        "構築のRunフェーズ:データ取り込み、データ、ワークロード。", "构建的 Run 阶段:数据接入、数据和工作负载。",
        "구축의 Run 단계: 데이터 수집, 데이터, 워크로드.", "बिल्ड का Run चरण: इन्जेशन, डेटा और वर्कलोड।"),
    "Refine phase of the build: use case essentially built; rolling out to test users.": (
        "構築のRefineフェーズ:ユースケースはほぼ完成し、テストユーザーへ展開中。", "构建的 Refine 阶段:用例基本构建完成,正在向测试用户推出。",
        "구축의 Refine 단계: 유스케이스가 거의 완성되어 테스트 사용자에게 배포 중.", "बिल्ड का Refine चरण: यूज़ केस लगभग तैयार है; टेस्ट यूज़र्स के लिए रोलआउट हो रहा है।"),
    "Live in production and rolled out across the company.": (
        "本番稼働中で、全社に展開済み。", "已在生产环境上线,并在全公司推广。",
        "프로덕션에서 가동 중이며 전사로 확산됨.", "प्रोडक्शन में लाइव है और पूरी कंपनी में रोलआउट हो चुका है।"),
    "On-Track": ("順調", "正常", "순조", "ट्रैक पर"),
    "At-Risk": ("リスクあり", "有风险", "위험", "जोखिम में"),
    "Stalled": ("停滞", "停滞", "정체", "रुका हुआ"),
    "Weekly Pulse": ("週次パルス", "每周动态", "주간 펄스", "साप्ताहिक पल्स"),
    "Account Overview": ("アカウント概要", "客户概览", "계정 개요", "अकाउंट अवलोकन"),
    "Customer Journey": ("カスタマージャーニー", "客户旅程", "고객 여정", "कस्टमर जर्नी"),
    "Architecture": ("アーキテクチャ", "架构", "아키텍처", "आर्किटेक्चर"),
    "Meetings": ("ミーティング", "会议", "미팅", "मीटिंग"),
    "Emails": ("メール", "邮件", "이메일", "ईमेल"),
    "Use Cases": ("ユースケース", "用例", "유스케이스", "यूज़ केस"),
    "WAF Assessment": ("WAF評価", "WAF 评估", "WAF 평가", "WAF आकलन"),
    "Needs attention": ("要対応", "需要关注", "조치 필요", "ध्यान देने योग्य"),
    "Keep an eye on": ("注視", "持续关注", "예의 주시", "नज़र रखें"),
    "Steady": ("安定", "稳定", "안정", "स्थिर"),
    "Going well": ("順調な点", "进展顺利", "잘 진행 중", "अच्छा चल रहा है"),
    "Key contacts": ("主要な連絡先", "关键联系人", "주요 연락처", "मुख्य संपर्क"),
    "About the company": ("会社概要", "公司简介", "회사 소개", "कंपनी के बारे में"),
    "Primary sponsor": ("プライマリースポンサー", "主要发起人", "주요 스폰서", "प्राथमिक स्पॉन्सर"),
    "Language": ("言語", "语言", "언어", "भाषा"),
    "🌐 Language": ("🌐 言語", "🌐 语言", "🌐 언어", "🌐 भाषा"),
    "Translating…": ("翻訳中…", "正在翻译…", "번역 중…", "अनुवाद हो रहा है…"),
    "{0} days left of engagement": ("エンゲージメント終了まで{0}日", "服务期剩余 {0} 天", "엔게이지먼트 종료까지 {0}일", "engagement के {0} दिन बाकी"),
    "{0} day left of engagement": ("エンゲージメント終了まで{0}日", "服务期剩余 {0} 天", "엔게이지먼트 종료까지 {0}일", "engagement का {0} दिन बाकी"),
    "Engagement past {0} days": ("エンゲージメント{0}日超過", "服务期已超 {0} 天", "엔게이지먼트 {0}일 초과", "engagement {0} दिन से अधिक"),
    "Days {0}+ Active Engagement": ("{0}日以降 アクティブエンゲージメント", "{0} 天以上 · 服务期内", "{0}일 이상 · 활성 엔게이지먼트", "{0}+ दिन · सक्रिय engagement"),
    "Salesforce account": ("Salesforce アカウント", "Salesforce 客户", "Salesforce 계정", "Salesforce अकाउंट"),
    "Salesforce use case": ("Salesforce ユースケース", "Salesforce 用例", "Salesforce 유스케이스", "Salesforce यूज़ केस"),
}
_IDX = {"ja": 0, "zh": 1, "ko": 2, "hi": 3}

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_FULL = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
_HI_MONTHS = ["जन॰", "फ़र॰", "मार्च", "अप्रैल", "मई", "जून", "जुल॰", "अग॰", "सित॰", "अक्टू॰", "नव॰", "दिस॰"]

_DATE = re.compile(r"\b(\d{1,2}) (%s)(?: (\d{4}))?\b|\b(%s) (\d{4})\b" % ("|".join(_MONTHS), "|".join(_FULL)))
_NUM = re.compile(r"[$€£]?\d[\d,]*(?:\.\d+)?(?:%|[dwhkKMx](?![A-Za-z]))?")
_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_SCRIPT = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u0900-\u097f]")
_TAG = re.compile(r"(<style.*?</style>|<script.*?</script>|<svg.*?</svg>|<[^>]+>)", re.S | re.I)

_S = {"session": None, "table": None, "mem": {}, "loaded": set(), "installed": False, "names": set()}


def lang():
    return st.session_state.get("lang", "en") if _S["installed"] else "en"


def _hash(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- tokens
def _fmt_date(kind, m, lg):
    if kind == "dm":
        d, mon, yr = m.group(1), _MONTHS.index(m.group(2)) + 1, m.group(3)
    else:
        d, mon, yr = None, _FULL.index(m.group(4)) + 1, m.group(5)
    if lg in ("ja", "zh"):
        return (f"{yr}年" if yr else "") + f"{mon}月" + (f"{d}日" if d else "")
    if lg == "ko":
        return (f"{yr}년 " if yr else "") + f"{mon}월" + (f" {d}일" if d else "")
    mn = _HI_MONTHS[mon - 1]
    return (f"{d} " if d else "") + mn + (f" {yr}" if yr else "")


def _tokenize(text):
    """Replace dates, ISO dates and numbers with {n}; returns (normalized, [(kind, match_or_text)])."""
    toks = []

    def put(kind, val):
        toks.append((kind, val))
        return "{%d}" % (len(toks) - 1)

    def date(m):
        return put("dm" if m.group(2) else "my", m)

    out = _DATE.sub(date, text)
    out = _ISO.sub(lambda m: put("lit", m.group(0)), out)
    parts = re.split(r"(\{\d+\})", out)
    out = "".join(p if re.fullmatch(r"\{\d+\}", p) else _NUM.sub(lambda m: put("lit", m.group(0)), p) for p in parts)
    return out, toks


def _detokenize(text, toks, lg):
    def sub(m):
        kind, val = toks[int(m.group(1))]
        return _fmt_date(kind, val, lg) if kind in ("dm", "my") else val
    return re.sub(r"\{(\d+)\}", sub, text)


# ---------------------------------------------------------------- cache
def _load(lg):
    if lg in _S["loaded"] or not _S["session"]:
        return
    try:
        rows = _S["session"].sql(f"SELECT src, tr FROM {_S['table']} WHERE lang=?", params=[lg]).collect()
        _S["mem"].setdefault(lg, {}).update({r["SRC"]: r["TR"] for r in rows})
    except Exception:
        _S["mem"].setdefault(lg, {})
    _S["loaded"].add(lg)


def _lookup(norm, lg):
    ov = OVERRIDES.get(norm)
    if ov:
        return ov[_IDX[lg]]
    _load(lg)
    return _S["mem"].get(lg, {}).get(norm)


def _miss(norm, lg):
    failed = st.session_state.setdefault("_i18n_failed", set())
    if (lg, norm) not in failed:
        st.session_state.setdefault("_i18n_miss", {})[(lg, norm)] = True


# ---------------------------------------------------------------- translate text
def _needs(core):
    return bool(re.search(r"[A-Za-z]", core)) and not _SCRIPT.search(core)


def _tr_core(core, lg, esc):
    raw = _html.unescape(core) if esc else core
    bare = re.sub(r"^[^\w]+", "", raw.strip())
    if raw.strip() in _S["names"] or bare in _S["names"]:
        return core
    ov = OVERRIDES.get(raw.strip())
    if ov:
        return ov[_IDX[lg]]
    norm, toks = _tokenize(raw)
    stripped = re.sub(r"\{\d+\}|[^A-Za-z]+", " ", norm).strip()
    if len(stripped) < 3:
        return core
    hit = _lookup(norm, lg)
    if hit is None:
        _miss(norm, lg)
        return core
    out = _detokenize(hit, toks, lg)
    return _html.escape(out, quote=False) if esc else out


def _tr_segment(text, lg, esc):
    m = re.match(r"(\s*)(.*?)(\s*)$", text, re.S)
    lead, core, trail = m.groups()
    if not core or not _needs(core):
        return text
    return lead + _tr_core(core, lg, esc) + trail


_DIR = re.compile(r"(:[a-z]+(?:-badge)?\[)([^\]]*)(\])")


def _tr_line(line, lg):
    if not _needs(line):
        return line
    out, pos = [], 0
    for m in _DIR.finditer(line):
        out.append(_tr_segment(line[pos:m.start()], lg, esc=False))
        out.append(m.group(1) + _tr_segment(m.group(2), lg, esc=False) + m.group(3))
        pos = m.end()
    out.append(_tr_segment(line[pos:], lg, esc=False))
    return "".join(out)


def tr(text):
    """Translate a label/caption/markdown string (line by line; badge/colour directives handled)."""
    lg = lang()
    if lg == "en" or not isinstance(text, str) or not text.strip() or not _needs(text):
        return text
    if "\n" in text:
        return "\n".join(_tr_line(ln, lg) for ln in text.split("\n"))
    return _tr_line(text, lg)


def tr_html(s):
    lg = lang()
    if lg == "en" or not isinstance(s, str) or not s.strip():
        return s
    parts = _TAG.split(s)
    for i in range(0, len(parts), 2):
        parts[i] = _tr_segment(parts[i], lg, esc=True)
    return "".join(parts)


def tr_md(s, unsafe_html=False):
    lg = lang()
    if lg == "en" or not isinstance(s, str) or not s.strip():
        return s
    if "<" in s and ">" in s and (unsafe_html or re.search(r"</?[a-z][^>]*>", s)):
        return tr_html(s)
    return tr(s)


def protect(names):
    """Names (accounts, people) that must never be translated."""
    _S["names"].update(str(n).strip() for n in names if n and str(n).strip())


# ---------------------------------------------------------------- model translation
def _prompt(lg, batch):
    names = sorted(_S["names"])[:120]
    return (
        f"You translate UI text of a customer-activation tracking app used by Snowflake account engineers from English into {_LANG_NAMES[lg]}. "
        "Readers are Snowflake employees who know Snowflake products well.\n"
        "Rules:\n"
        "- Keep in English exactly (Latin script): Snowflake and every Snowflake product or feature name (Cortex Code, CoCo, Snowflake Intelligence, "
        "Cortex Analyst, Cortex, Snowpark, Streamlit, Snowsight, warehouse, dbt, Openflow, Iceberg), vendor/tool names (Gong, Salesforce, Power BI, Tableau, "
        "Fivetran, MUFG), acronyms (ACV, eACV, WAF, AE, SE, ACE, MFA, SSO, SCIM, RBAC, SQL, API, AI, ML, UC-123), people and company names, "
        "currency symbols, and placeholder tokens like {0} {1} {2} (each must appear exactly as in the source).\n"
        f"- Known names to keep as-is: {json.dumps(names, ensure_ascii=False)}\n"
        "- 'engagement' means the customer activation engagement period (never marriage). 'Kickoff' is the project kickoff. "
        "'Handover' is handing the account over after activation. 'Consumption' means Snowflake credit/usage consumption.\n"
        "- Preserve all markdown, HTML, emoji, punctuation structure, line breaks and symbols such as ↑ ↓ → · • exactly.\n"
        "- Natural, concise business wording. Do not add or omit information.\n"
        "Return ONLY a JSON array of translated strings, same order and same length as the input array.\n"
        f"Input: {json.dumps(batch, ensure_ascii=False)}"
    )


def _call_model(session, prompts):
    last = None
    for model in _MODELS:
        try:
            vals = ", ".join(f"({i}, ?)" for i in range(len(prompts)))
            rows = session.sql(
                f"SELECT p.column1 AS i, SNOWFLAKE.CORTEX.COMPLETE('{model}', p.column2) AS r FROM VALUES {vals} p", params=prompts
            ).collect()
            return model, {int(r["I"]): r["R"] for r in rows}
        except Exception as e:  # try the next model
            last = e
    raise last


def _parse(raw, n):
    t = (raw or "").strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    a, b = t.find("["), t.rfind("]")
    arr = json.loads(t[a:b + 1])
    if not isinstance(arr, list) or len(arr) != n or not all(isinstance(x, str) for x in arr):
        raise ValueError("bad shape")
    return arr


def _translate(by_lang):
    """Translate {lang: [normalized strings]} with the model; store results. Returns the (lang, src) that failed."""
    session = _S["session"]
    failed, rows = set(), []
    for lg, items in by_lang.items():
        items = items[:_MAX_PER_FLUSH]
        batches = [items[i:i + _BATCH] for i in range(0, len(items), _BATCH)]
        try:
            model, res = _call_model(session, [_prompt(lg, b) for b in batches])
        except Exception:
            failed.update((lg, s) for s in items)
            continue
        for i, b in enumerate(batches):
            try:
                out = _parse(res.get(i), len(b))
            except Exception:
                failed.update((lg, s) for s in b)
                continue
            for src, tgt in zip(b, out):
                if sorted(re.findall(r"\{\d+\}", src)) != sorted(re.findall(r"\{\d+\}", tgt)):
                    failed.add((lg, src))
                    continue
                _S["mem"].setdefault(lg, {})[src] = tgt
                rows.append({"lang": lg, "h": _hash(src), "src": src, "tr": tgt, "m": model})
    if rows:
        try:
            session.sql(
                f"INSERT INTO {_S['table']} (lang, src_hash, src, tr, model) "
                "SELECT value:lang::string, value:h::string, value:src::string, value:tr::string, value:m::string "
                "FROM TABLE(FLATTEN(INPUT => PARSE_JSON(?)))", params=[json.dumps(rows, ensure_ascii=False)]
            ).collect()
        except Exception:
            pass
    return failed, bool(rows)


def ensure(strings):
    """Translate these known strings right now (before they render) so a dialog never has to rerun. Cheap when cached."""
    lg = lang()
    if lg == "en" or not _S["session"]:
        return
    todo = []
    for text in strings:
        for line in str(text).split("\n"):
            for seg in (_DIR.sub(lambda m: m.group(2), line),):
                core = seg.strip()
                if not core or not _needs(core) or OVERRIDES.get(core):
                    continue
                norm, _ = _tokenize(core)
                if len(re.sub(r"\{\d+\}|[^A-Za-z]+", " ", norm).strip()) < 3:
                    continue
                if _lookup(norm, lg) is None and norm not in todo:
                    todo.append(norm)
    if todo:
        failed, _ = _translate({lg: todo})
        st.session_state.setdefault("_i18n_failed", set()).update(failed)


def flush():
    """Translate queued misses (one batch per run) and rerun so the page shows them. Call at the end of the script."""
    miss = st.session_state.get("_i18n_miss") or {}
    if not miss or not _S["session"]:
        return
    st.session_state["_i18n_miss"] = {}
    by_lang = {}
    for lg, norm in list(miss)[:_MAX_PER_FLUSH * 4]:
        by_lang.setdefault(lg, []).append(norm)
    st.toast(tr("Translating…") if lang() != "en" else "Translating…", icon="🌐")
    failed, changed = _translate(by_lang)
    st.session_state.setdefault("_i18n_failed", set()).update(failed)
    if changed:
        st.rerun()


# ---------------------------------------------------------------- charts
def _rows(spec):
    d = spec.get("datasets") or {}
    if d:
        return next(iter(d.values()), [])
    return (spec.get("data") or {}).get("values") or []


def _stabilize(node, rows):
    """Keep the original (English) ordering of nominal channels after the labels are translated."""
    if not isinstance(node, dict):
        return
    for ch in ("x", "y", "color", "column", "row"):
        enc = (node.get("encoding") or {}).get(ch)
        if not isinstance(enc, dict) or enc.get("type") not in ("nominal", "ordinal") or "field" not in enc:
            continue
        vals = sorted({r.get(enc["field"]) for r in rows if isinstance(r, dict) and isinstance(r.get(enc["field"]), str)})
        if not vals:
            continue
        if ch == "color":
            sc = enc.setdefault("scale", {})
            if isinstance(sc, dict) and "domain" not in sc:
                sc["domain"] = vals
        elif "sort" not in enc:
            enc["sort"] = vals
    for k in ("layer", "concat", "hconcat", "vconcat"):
        for sub in node.get(k, []) or []:
            _stabilize(sub, rows)
    if isinstance(node.get("spec"), dict):
        _stabilize(node["spec"], rows)


def _walk(o, lg):
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            if k in ("title", "text") and isinstance(v, str):
                out[k] = tr(v)
            elif k in ("title", "text") and isinstance(v, list):
                out[k] = [tr(x) if isinstance(x, str) else x for x in v]
            elif k in ("values",) and isinstance(v, list):
                out[k] = [{kk: (tr(vv) if isinstance(vv, str) else vv) for kk, vv in r.items()} if isinstance(r, dict) else r for r in v]
            elif k in ("sort", "domain") and isinstance(v, list) and v and all(isinstance(x, str) for x in v):
                out[k] = [tr(x) for x in v]
            elif k == "datasets" and isinstance(v, dict):
                out[k] = {dk: [{kk: (tr(vv) if isinstance(vv, str) else vv) for kk, vv in r.items()} for r in rows] for dk, rows in v.items()}
            else:
                out[k] = _walk(v, lg)
        return out
    if isinstance(o, list):
        return [_walk(x, lg) for x in o]
    return o


def translate_spec(spec, lg):
    import copy
    spec = copy.deepcopy(spec)
    _stabilize(spec, _rows(spec))
    return _walk(spec, lg)


# ---------------------------------------------------------------- install hooks
def _wrap_text(cls, name, argname, kw_html=False):
    orig = getattr(cls, name)

    def wrapper(self, *a, **k):
        if lang() != "en":
            if a and isinstance(a[0], str):
                a = (tr_md(a[0], k.get("unsafe_allow_html", False)),) + a[1:]
            elif argname in k and isinstance(k[argname], str):
                k[argname] = tr_md(k[argname], k.get("unsafe_allow_html", False))
            if isinstance(k.get("help"), str):
                k["help"] = tr(k["help"])
        return orig(self, *a, **k)
    wrapper.__name__ = orig.__name__
    wrapper.__doc__ = orig.__doc__
    setattr(cls, name, wrapper)


def _wrap_label(cls, name, with_options=False, extra=("help", "placeholder")):
    orig = getattr(cls, name)

    def wrapper(self, *a, **k):
        if lang() != "en":
            if a and isinstance(a[0], str):
                a = (tr(a[0]),) + a[1:]
            elif isinstance(k.get("label"), str):
                k["label"] = tr(k["label"])
            for e in extra:
                if isinstance(k.get(e), str):
                    k[e] = tr(k[e])
            if with_options and "format_func" not in k:
                k["format_func"] = lambda x: tr(str(x))
        return orig(self, *a, **k)
    wrapper.__name__ = orig.__name__
    wrapper.__doc__ = orig.__doc__
    setattr(cls, name, wrapper)


def install(session, base_table):
    """Patch Streamlit once so every label, caption, heading and chart is translated through tr()."""
    _S["session"], _S["table"] = session, base_table("I18N_CACHE")
    if _S["installed"]:
        return
    from streamlit.delta_generator import DeltaGenerator as DG
    for n in ("markdown", "caption", "title", "header", "subheader", "info", "warning", "error", "success", "text", "toast", "write"):
        _wrap_text(DG, n, "body")
    for n in ("button", "download_button", "link_button", "checkbox", "toggle", "text_input", "text_area", "number_input",
              "date_input", "slider", "file_uploader", "popover", "expander", "metric"):
        _wrap_label(DG, n)
    for n in ("selectbox", "radio", "multiselect", "segmented_control", "pills"):
        _wrap_label(DG, n, with_options=True)

    orig_dialog = st.dialog

    def dialog(title, *a, **k):
        return orig_dialog(tr(title) if isinstance(title, str) else title, *a, **k)
    st.dialog = dialog

    orig_tabs = DG.tabs

    def tabs(self, tabs, **k):
        return orig_tabs(self, [tr(t) if isinstance(t, str) else t for t in tabs], **k)
    DG.tabs = tabs

    orig_alt = DG.altair_chart

    def altair_chart(self, chart, *a, **k):
        if lang() != "en":
            try:
                import altair as alt
                chart = alt.Chart.from_dict(translate_spec(chart.to_dict(), lang()))
            except Exception:
                pass
        return orig_alt(self, chart, *a, **k)
    DG.altair_chart = altair_chart

    for cname in ("TextColumn", "NumberColumn", "SelectboxColumn", "LinkColumn", "CheckboxColumn", "DateColumn", "ProgressColumn"):
        orig = getattr(st.column_config, cname, None)
        if orig is None:
            continue

        def make(f):
            def col(*a, **k):
                if lang() != "en":
                    if a and isinstance(a[0], str):
                        a = (tr(a[0]),) + a[1:]
                    elif isinstance(k.get("label"), str):
                        k["label"] = tr(k["label"])
                    if isinstance(k.get("help"), str):
                        k["help"] = tr(k["help"])
                return f(*a, **k)
            return col
        setattr(st.column_config, cname, make(orig))
    main = getattr(st, "_main", None)
    if main is not None:
        for n in ("markdown", "caption", "title", "header", "subheader", "info", "warning", "error", "success", "text", "button",
                  "download_button", "link_button", "checkbox", "toggle", "text_input", "text_area", "number_input", "date_input",
                  "slider", "file_uploader", "popover", "expander", "metric", "selectbox", "radio", "multiselect",
                  "segmented_control", "pills", "tabs", "altair_chart", "toast", "write"):
            if hasattr(main, n):
                setattr(st, n, getattr(main, n))
    _S["installed"] = True


def default_lang():
    try:
        loc = (st.context.locale or "en").lower()
    except Exception:
        loc = "en"
    for code in ("ja", "zh", "ko", "hi"):
        if loc.startswith(code):
            return code
    return "en"


def init_state():
    """Set the language from ?lang=, the browser locale, or English (only once per session)."""
    if "lang" not in st.session_state:
        q = st.query_params.get("lang")
        st.session_state["lang"] = q if q in LANGS else default_lang()


def _on_change():
    lg = st.session_state.get("lang")
    if lg in LANGS:
        st.query_params["lang"] = lg


def toggle(container=None):
    """Language switcher (native names so everyone can find their own)."""
    (container or st.sidebar).selectbox("🌐 Language", list(LANGS), key="lang", format_func=LANGS.get, on_change=_on_change,
                                       label_visibility="collapsed")
