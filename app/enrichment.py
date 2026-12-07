"""Pure validation and presentation helpers for transcript enrichment (no network I/O)."""

import copy
import json
import re
from datetime import date

EXTRACTION_VERSION = "activation_transcript_v2"
FUTURE_HEADING = "Future use cases uncovered during engagement"
FUTURE_STATES = {"future_opportunity", "deferred", "rejected"}
DELIVERY_STATES = FUTURE_STATES | {"current_build", "live"}
ORIGINS = {"explicit", "inferred"}
VALIDATION_STATES = {"unvalidated", "customer_confirmed", "approved_for_build", "declined"}
HANDOVER_SECTIONS = (
    ("business_context", "Business context and current process"),
    ("outcomes", "Outcomes, beneficiaries and success criteria"),
    ("scope", "Scope and exclusions"),
    ("data_sources", "Source data, contents and readiness"),
    ("architecture", "Architecture and data products"),
    ("stakeholders", "Stakeholders and ownership"),
    ("decisions", "Customer decisions and rationale"),
    ("timelines", "Timelines and sequencing"),
    ("dependencies", "Dependencies and prerequisites"),
    ("risks", "Risks, blockers and constraints"),
    ("actions", "Actions and commitments"),
    ("open_questions", "Open questions and unknowns"),
    ("next_steps", "Recommended validation and next steps"),
)
SOURCE_SECTIONS = (
    ("summary", "Data at a glance"), ("domain", "Business domain"),
    ("entities", "Entities and example attributes"), ("grain", "Grain"),
    ("history", "History and retention"), ("volume", "Volume"),
    ("cadence", "Refresh cadence"), ("freshness", "Freshness requirements"),
    ("owner", "Owner"), ("sensitivity", "Sensitivity"),
    ("quality", "Data quality"), ("readiness", "Readiness and gaps"),
    ("target", "Target objects"),
)


def as_object(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            pass
    return {}


def text(value, default=""):
    return value.strip() if isinstance(value, str) and value.strip() else default


def journey_evidence_text(value):
    """Hide internal extraction markers only; keep dated evidence and stored text intact."""
    def readable_marker(match):
        marker = match.group(1)
        evidence_date = re.search(r"\b\d{4}-\d{2}-\d{2}\b", marker)
        if evidence_date:
            label = "Historical evidence" if marker.startswith("v2 history") else "Evidence"
            return f"({label}: {evidence_date.group()})"
        if marker.startswith("v2 reconciliation of "):
            return "(Reconciliation of " + marker[len("v2 reconciliation of "):] + ")"
        return ""

    cleaned = re.sub(
        r"\[(v2(?:\s|\-backfill\b)[^\]\n]*|six-call-v2)\](?!\()",
        readable_marker, text(value),
    )
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


_GONG_ID = re.compile(r"\b(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{20,}(?:_\d{8}T\d{6}Z)?\b")


def display_text(value, known_ids=()):
    """UI-only cleanup: hide internal markers, source IDs and action/use-case IDs; keep dates and wording."""
    s = journey_evidence_text(value)
    if not s:
        return s
    s = re.sub(r"\[(?:[a-z]{2,8}-v2-backfill|[A-Z][A-Za-z]+ v2 [^\]\n]*|Action [a-z0-9-]+)\]", "", s)
    s = re.sub(r"\[(\d{4}-\d{2}-\d{2})\]", r"(\1)", s)
    s = re.sub(r"\[AE-reported (\d{4}-\d{2}-\d{2})\]", r"(AE-reported \1)", s)
    s = re.sub(r"\[([^\[\]\n]*;[^\[\]\n]*)\](?!\()", lambda m: "(" + m.group(1).replace("_", " ") + ")", s)
    s = re.sub(r"\b(?:[Mm]eeting\s+)?email:[0-9a-f]{8,}\b", "email", s)
    s = re.sub(r"\b[Mm]eeting\s+(?=" + _GONG_ID.pattern[2:] + r")", "", s)
    s = _GONG_ID.sub("", s)
    for ident in sorted({i for i in known_ids if isinstance(i, str) and len(i) > 4 and "-" in i}, key=len, reverse=True):
        s = re.sub(r"(?<![\w-])" + re.escape(ident) + r"(?![\w-])", "", s)
    s = re.sub(r"\(\s*[,;]?\s*\)", "", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\s+([.,;:)])", r"\1", s)
    return s.strip()


def short_description(value):
    """Display guard only; never truncate the canonical handover record."""
    summary = re.sub(r"\s+", " ", text(value))
    sentences = re.split(r"(?<=[.!?])\s+", summary)
    summary = " ".join(sentences[:2])
    return summary if len(summary) <= 360 else summary[:357].rsplit(" ", 1)[0] + "..."


def origin_label(value):
    return {"explicit": "Explicitly discussed", "inferred": "AI-inferred - needs validation"}.get(
        value, "Origin not yet classified"
    )


def group_use_cases(records):
    groups = {"current": [], "future": [], "live": [], "unclassified": []}
    for record in records:
        state = record.get("DELIVERY_STATE")
        key = "future" if state in FUTURE_STATES else {
            "current_build": "current", "live": "live"
        }.get(state, "unclassified")
        groups[key].append(record)
    return groups


def merge_handover(existing, incoming):
    """Add facts by stable ID; keep absent facts and evidence history intact.

    A changed fact needs an explicit `supersedes` ID. This makes accidental
    replacement fail rather than silently deleting detail during a short refresh.
    """
    merged = copy.deepcopy(as_object(existing))
    for section, facts in as_object(incoming).items():
        if section not in dict(HANDOVER_SECTIONS):
            raise ValueError(f"Unknown handover section: {section}")
        if not isinstance(facts, list):
            raise ValueError(f"{section} must be a list of facts")
        prior = merged.setdefault(section, [])
        if not isinstance(prior, list):
            raise ValueError(f"Existing {section} is not a fact list; migrate before merging")
        by_id = {fact["id"]: fact for fact in prior}
        for fact in facts:
            validate_fact(fact)
            previous = by_id.get(fact["id"])
            if previous:
                if any(previous.get(key) != fact.get(key) for key in ("text", "kind")):
                    raise ValueError("Changed fact requires a new ID and supersedes reference")
                for evidence in fact["evidence"]:
                    if evidence not in previous.setdefault("evidence", []):
                        previous["evidence"].append(copy.deepcopy(evidence))
                continue
            supersedes = fact.get("supersedes")
            if supersedes:
                if supersedes not in by_id:
                    raise ValueError("Superseded fact must exist in the same section")
                if fact["kind"] not in {"explicit", "automated"}:
                    raise ValueError("An inference cannot supersede an existing fact")
                old_dates = [item["date"] for item in by_id[supersedes].get("evidence", [])]
                if old_dates and max(item["date"] for item in fact["evidence"]) < max(old_dates):
                    raise ValueError("Older evidence cannot supersede newer evidence")
                by_id[supersedes]["superseded_by"] = fact["id"]
            stored = copy.deepcopy(fact)
            prior.append(stored)
            by_id[fact["id"]] = stored
    return merged


def validate_fact(fact):
    if not isinstance(fact, dict) or not text(fact.get("id")) or not text(fact.get("text")):
        raise ValueError("Each fact needs an id and text")
    if fact.get("kind") not in {"explicit", "inferred", "automated", "unknown"}:
        raise ValueError("Each fact needs a known evidence kind")
    evidence = fact.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        raise ValueError("Each fact needs source evidence")
    for item in evidence:
        if not isinstance(item, dict) or not text(item.get("meeting_id")):
            raise ValueError("Evidence needs a source meeting ID")
        date.fromisoformat(item.get("date", ""))
        if not text(item.get("excerpt")) or len(item["excerpt"]) > 600:
            raise ValueError("Evidence must be a bounded excerpt/paraphrase of 1-600 characters")


def validate_opportunity(opportunity):
    for key in ("id", "title", "short_description"):
        if not text(opportunity.get(key)):
            raise ValueError(f"Opportunity missing {key}")
    if opportunity.get("delivery_state") not in DELIVERY_STATES:
        raise ValueError("Invalid delivery state")
    if opportunity.get("origin") not in ORIGINS:
        raise ValueError("Invalid opportunity origin")
    if opportunity.get("validation_state") not in VALIDATION_STATES:
        raise ValueError("Invalid validation state")
    if opportunity["origin"] == "inferred" and opportunity["validation_state"] == "unvalidated":
        if opportunity["delivery_state"] not in FUTURE_STATES:
            raise ValueError("Unvalidated inference cannot be a current build or live")
        if opportunity.get("go_live_date"):
            raise ValueError("Unvalidated inference cannot have a committed go-live date")
    handover = opportunity.get("handover")
    if not isinstance(handover, dict) or not handover.get("business_context"):
        raise ValueError("Opportunity needs evidenced business context")
    for section, facts in handover.items():
        if section not in dict(HANDOVER_SECTIONS) or not isinstance(facts, list):
            raise ValueError("Invalid handover section")
        for fact in facts:
            validate_fact(fact)
    if opportunity["origin"] == "inferred" and not handover.get("next_steps"):
        raise ValueError("Inferred opportunities require a validation next step")


def validate_synthesis(payload):
    if payload.get("schema") != EXTRACTION_VERSION:
        raise ValueError("Unexpected extraction version")
    source = payload.get("source", {})
    for key in ("account_id", "meeting_id", "fingerprint"):
        if not text(source.get(key)):
            raise ValueError(f"Missing source {key}")
    date.fromisoformat(source.get("meeting_date", ""))
    length, chars_read = source.get("length"), source.get("chars_read")
    if not isinstance(length, int) or length <= 0 or chars_read != length:
        raise ValueError("Transcript coverage is incomplete")
    chunks = source.get("chunks", [])
    cursor = 1
    for chunk in chunks:
        if chunk.get("start") != cursor or chunk.get("length", 0) <= 0:
            raise ValueError("Transcript chunks overlap or have gaps")
        cursor += chunk["length"]
    if cursor != length + 1:
        raise ValueError("Transcript chunks do not cover the full source")
    for key in ("opportunities", "timelines", "commitments", "journey_updates", "data_sources",
                "architecture_changes", "risks", "open_questions", "stakeholders", "account_updates"):
        if not isinstance(payload.get(key), list):
            raise ValueError(f"Missing extraction list {key}; use [] when no evidence exists")
    for opportunity in payload["opportunities"]:
        validate_opportunity(opportunity)
    for key in ("timelines", "commitments", "journey_updates", "data_sources",
                "architecture_changes", "risks", "open_questions", "stakeholders", "account_updates"):
        for fact in payload[key]:
            validate_fact(fact)
    def reject_raw(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key.lower() in {"raw_content", "transcript", "raw_transcript"}:
                    raise ValueError("Raw transcript persistence is prohibited")
                reject_raw(item)
        elif isinstance(value, list):
            for item in value:
                reject_raw(item)
    reject_raw(payload)
    return payload


# Auto-derived sub-step checks per journey step. Every check is computed by the app from tracker data
# (meetings, contacts, use cases, data sources, pipeline, architecture, WAF telemetry, consumption, adoption),
# so nothing depends on someone remembering to tick it. Steps with nothing derivable have no checklist.
# Each entry: (key, label, source, rule(signals) -> bool | None). None = signal unavailable (shown as unknown).
def _waf(sig, key):
    t = sig.get("waf") or {}
    if key not in t or t.get(key) in (None, ""):
        return None
    try:  # telemetry may arrive as text ('3') from ::VARCHAR casts
        return float(t.get(key))
    except (TypeError, ValueError):
        return None


def _cmp(value, test):
    return None if value is None else bool(test(value))


def _domain(sig, name):
    """WAF domain/pillar rating is green (combines telemetry and self-report). None when no WAF."""
    d = sig.get("waf_domains")
    if d is None:
        return None
    key = name.lower()
    # pillars are written as "Security & Governance", "Cost Optimization" etc., so match on prefix
    hit = d.get(key, next((v for k, v in d.items() if k.startswith(key)), None))
    return None if hit is None else "🟢" in str(hit)


def _confirmed(step):
    return ("confirmed", "Implementation confirmed in customer sessions", "Meetings",
            lambda s: step in s.get("confirmed", set()))


JOURNEY_CHECKS = {
    1: [("first_meeting", "First customer meeting held", "Meetings", lambda s: s["meetings_held"] >= 1)],
    2: [("kickoff_held", "Kickoff call held", "Meetings",
         lambda s: s["meetings_held"] >= 1 or (s["kickoff_date"] is not None and s["kickoff_date"] <= s["today"])),
        ("sponsor", "Primary customer sponsor recorded", "Contacts", lambda s: s["primary_contact"]),
        ("first_use_case", "First use case recorded", "Use cases", lambda s: s["current_builds"] + s["live_builds"] >= 1),
        ("cadence", "Regular sessions under way (3+ meetings)", "Meetings", lambda s: s["meetings_held"] >= 3)],
    3: [("coco_used", "Cortex Code used in the last 30 days", "Product usage", lambda s: None if s["coco_users"] is None else s["coco_used"]),
        ("coco_team", "2+ people using Cortex Code", "Product usage", lambda s: _cmp(s["coco_users"], lambda v: v >= 2))],
    4: [("no_pwd_only", "Every password user has MFA", "WAF telemetry", lambda s: _cmp(_waf(s, "pwd_no_mfa"), lambda v: v == 0)),
        ("auth_green", "Authentication rated green (incl. SSO)", "WAF", lambda s: _domain(s, "Authentication"))],
    6: [("net_policy", "Network policy in place", "WAF telemetry", lambda s: _cmp(_waf(s, "net"), lambda v: v >= 1)),
        ("net_green", "Network rated green", "WAF", lambda s: _domain(s, "Network"))],
    8: [("admin_range", "2–3 ACCOUNTADMIN users (no single admin, no sprawl)", "WAF telemetry",
         lambda s: _cmp(_waf(s, "aa"), lambda v: 2 <= v <= 3)),
        ("named_users", "Named users provisioned beyond the admins", "WAF telemetry",
         lambda s: None if _waf(s, "user_total") is None else _waf(s, "user_total") > (_waf(s, "aa") or 0)),
        ("priv_green", "Privileged access rated green", "WAF", lambda s: _domain(s, "Privileged access")),
        _confirmed(8)],
    9: [("monitors", "Resource monitors in place", "WAF telemetry", lambda s: _cmp(_waf(s, "rm"), lambda v: v >= 1)),
        ("controls_green", "Cost controls rated green", "WAF", lambda s: _domain(s, "Controls"))],
    10: [("source_live", "A source is live into Snowflake", "Data sources", lambda s: s["inbound_live"] >= 1),
         ("consuming", "Credits used in the last 30 days", "Consumption", lambda s: _cmp(s["credits_30d"], lambda v: v > 0))],
    11: [("layers", "Transformation layers recorded", "Pipeline", lambda s: s["pipeline_layers"] >= 1),
         ("source_live", "Data flowing from a live source", "Data sources", lambda s: s["inbound_live"] >= 1),
         _confirmed(11)],
    12: [("medallion", "Bronze, Silver and Gold layers recorded", "Pipeline", lambda s: s["medallion"]),
         ("diagram", "Architecture diagram captured", "Architecture", lambda s: s["has_diagram"]),
         _confirmed(12)],
    13: [("bi_live", "BI / consumer connection live", "Data sources", lambda s: s["outbound_live"] >= 1)],
    14: [("monitors", "Resource monitors in place", "WAF telemetry", lambda s: _cmp(_waf(s, "rm"), lambda v: v >= 1)),
         ("cost_green", "Cost pillar rated green", "WAF", lambda s: _domain(s, "Cost")),
         _confirmed(14)],
    16: [("protection", "Masking or row-access policy in place", "WAF telemetry",
          lambda s: None if _waf(s, "mask") is None else (_waf(s, "mask") or 0) + (_waf(s, "row") or 0) >= 1),
         ("security_green", "Security pillar rated green", "WAF", lambda s: _domain(s, "Security")),
         _confirmed(16)],
    17: [("ai_used", "AI features used in the last 30 days", "Product usage", lambda s: s["ai_products"] >= 1),
         ("ai_growing", "AI usage new or growing", "Product usage", lambda s: s["ai_growing"])],
    18: [("go_live_date", "Go-live date set for the current use case", "Use cases", lambda s: s["go_live_set"]),
         ("live", "A use case is live", "Use cases", lambda s: s["live_builds"] >= 1)],
    19: [("future", "Future use case captured", "Use cases", lambda s: s["future_cases"] >= 1),
         ("confirmed_future", "Future use case confirmed by the customer", "Use cases", lambda s: s["future_confirmed"] >= 1)],
    20: [("live_first", "A use case is live (final review follows go-live)", "Use cases", lambda s: s["live_builds"] >= 1),
         ("waf_recent", "WAF run in the last 30 days", "WAF", lambda s: s["waf_recent"]),
         ("no_red", "No red WAF pillars", "WAF", lambda s: None if s["waf_pillars"] is None else s["waf_pillars"] == 0)],
    22: [("diagram", "Architecture diagram captured", "Architecture", lambda s: s["has_diagram"]),
         ("roadmap", "Future roadmap captured", "Use cases", lambda s: s["future_cases"] >= 1),
         ("handover", "Handover notes on every current/live use case", "Use cases", lambda s: s["handover_complete"])],
    23: [("ae_after_live", "AE joined a session after a use case went live", "Meetings", lambda s: s["ae_after_live"])],
}

# Words in a step decision that mean the work is agreed/planned but not delivered.
NOT_DELIVERED = re.compile(r"not yet|in principle|planned|pending|not implemented|proposed|to be (created|implemented)|tbc", re.I)


def derive_checks(step_order, signals, status=None):
    """Evaluate a step's checks purely from data; a step is Done only when every check passes."""
    rows = []
    for key, label, source, rule in JOURNEY_CHECKS.get(int(step_order), []):
        try:
            result = rule(signals)
        except Exception:
            result = None
        rows.append({"key": key, "label": label, "source": source,
                     "done": result is True, "known": result is not None})
    return rows


def _note_lines(notes):
    return [p.strip(" ;") for p in re.split(r"(?<=[.!?])\s+(?=[A-Z(])|;\s+(?=[A-Z])", notes) if p.strip(" ;")]


SKIP_NOTE = re.compile(r"^(basis|rationale|older evidence|later evidence|\(historical evidence)", re.I)
EVIDENCE = re.compile(r"^\((?:evidence|historical evidence):\s*(\d{4}-\d{2}-\d{2})\)\s*", re.I)


def summarize_step(decision, notes):
    """Short summary of a step's notes: where it stands, what's next, who owns it."""
    decision = (decision or "").strip()
    latest, nxt, owner = (None, ""), [], ""
    for line in _note_lines(notes or ""):
        low = line.lower()
        if low.startswith("owner:"):
            owner = line.split(":", 1)[1].strip(" .")
        elif low.startswith(("remaining:", "next:", "blocker:", "blocked:")):
            nxt.append(line.split(":", 1)[1].strip(" ."))
        elif SKIP_NOTE.match(line):
            continue
        else:
            m = EVIDENCE.match(line)
            date = m.group(1) if m else None
            body = EVIDENCE.sub("", line).strip()
            if (date or "") >= (latest[0] or "") or latest[1] == "":
                latest = (date, body)
    stand = decision or latest[1]
    when = latest[0] if latest[1] and (not decision or latest[1].rstrip(".") in decision or decision in latest[1]) else None
    return {"stand": stand.rstrip("."), "evidence_date": when, "next": "; ".join(nxt), "owner": owner}




def norm_direction(value):
    """Map free-text data-source direction onto Inbound / Outbound / Bidirectional (None if unknown)."""
    v = str(value or "").strip().lower()
    if not v or "potential" in v or "reference" in v:
        return None
    if "bi" in v and "direction" in v or v in ("both", "two-way"):
        return "Bidirectional"
    if "out" in v or "consum" in v or "reverse" in v:
        return "Outbound"
    if v.startswith("inbound") or "migrat" in v or "ingest" in v or v in ("in", "source"):
        return "Inbound"
    return None


def norm_status(value):
    """Map free-text data-source status onto Live / In Progress / Planned / Discussed / Discovered / Abandoned."""
    v = str(value or "").strip().lower()
    if not v:
        return "Discovered"
    for word, label in (("abandon", "Abandoned"), ("deprecat", "Abandoned"), ("live", "Live"),
                        ("operational", "Live"), ("production", "Live"), ("implemented", "In Progress"),
                        ("progress", "In Progress"), ("build", "In Progress"), ("dev", "In Progress"),
                        ("plan", "Planned"), ("discuss", "Discussed"), ("discover", "Discovered")):
        if word in v:
            return label
    return value
