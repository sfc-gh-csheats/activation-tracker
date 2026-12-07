"""Base validator and handover merge for activation_transcript_v2 syntheses (transcripts and Gong emails).

Bundled copy of the validator from the Activation Tracker app so the Team skills run with no local
project installed. Pure Python stdlib; no I/O."""
import copy
import json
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


OVERSIZE_EMAIL_CHARS = 200_000


def validate_synthesis(payload):
    if payload.get("schema") != EXTRACTION_VERSION:
        raise ValueError("Unexpected extraction version")
    source = payload.get("source", {})
    for key in ("account_id", "meeting_id", "fingerprint"):
        if not text(source.get(key)):
            raise ValueError(f"Missing source {key}")
    date.fromisoformat(source.get("meeting_date", ""))
    length, chars_read = source.get("length"), source.get("chars_read")
    if not isinstance(length, int) or length <= 0:
        raise ValueError("Transcript coverage is incomplete")
    limitations = (source.get("email") or {}).get("limitations") or []
    partial = isinstance(chars_read, int) and 0 < chars_read < length and source.get("source_type") == "gong_email"
    # Oversize Gong emails (>200k chars) may read only the newest message(s); the gap must be declared.
    oversize = (partial and length > OVERSIZE_EMAIL_CHARS
                and source.get("partial_read") == "newest_message"
                and any("oversize" in str(item).lower() for item in limitations))
    # A grown thread (same email ID re-ingested with new messages on top of an already-applied version)
    # may read only the new messages; the older, already-applied quoted history is not reread.
    grown = (partial and source.get("partial_read") == "new_messages"
             and text(source.get("prior_fingerprint"))
             and source.get("prior_fingerprint") != source.get("fingerprint")
             and any("grown thread" in str(item).lower() for item in limitations))
    if chars_read != length and not (oversize or grown):
        raise ValueError("Transcript coverage is incomplete")
    covered = chars_read if (oversize or grown) else length
    chunks = source.get("chunks", [])
    cursor = 1
    for chunk in chunks:
        if chunk.get("start") != cursor or chunk.get("length", 0) <= 0:
            raise ValueError("Transcript chunks overlap or have gaps")
        cursor += chunk["length"]
    if cursor != covered + 1:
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


def safe_merge_handover(existing, incoming):
    """merge_handover, but re-key a changed fact that reused an existing ID.

    Subagent syntheses often restate a known fact with updated wording under the
    same ID. When the incoming fact has newer-or-equal evidence it gets a new
    `<id>-r<n>` ID with `supersedes` set; otherwise it is dropped (older evidence
    never overwrites). Use this instead of merge_handover when applying syntheses.
    """
    prior = as_object(existing)
    fixed = {}
    for section, facts in as_object(incoming).items():
        by_id = {f["id"]: f for f in prior.get(section, []) or []}
        out = []
        for fact in facts or []:
            previous = by_id.get(fact.get("id"))
            if previous and any(previous.get(k) != fact.get(k) for k in ("text", "kind")):
                old = [e["date"] for e in previous.get("evidence", [])]
                new = [e["date"] for e in fact.get("evidence", [])]
                if old and new and max(new) < max(old):
                    continue
                if fact.get("kind") not in {"explicit", "automated"}:
                    continue
                n = 2
                while f"{fact['id']}-r{n}" in by_id:
                    n += 1
                fact = dict(fact, id=f"{fact['id']}-r{n}", supersedes=previous["id"])
            out.append(fact)
        fixed[section] = out
    return merge_handover(existing, fixed)
