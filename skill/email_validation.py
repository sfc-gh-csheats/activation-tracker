"""Offline structural checks for Gong email enrichment; no I/O or classification model."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from synthesis_validation import validate_synthesis  # noqa: E402  bundled next to this file

EMAIL_POLICY_VERSION = "gong_email_v1"
CATEGORIES = (
    "opportunities", "timelines", "commitments", "journey_updates", "data_sources",
    "architecture_changes", "risks", "open_questions", "stakeholders", "account_updates",
)
SURFACES = (
    "overview", "journey", "architecture", "next_steps", "roadmap", "portfolio",
    "meetings", "emails", "consumption", "waf",
)
DOMAIN_CATEGORIES = tuple(key for key in CATEGORIES if key != "commitments")
PROTECTED_FIELDS = {
    "credits", "run_rate", "consumption_run_rate", "consumption_trend", "last30",
    "days31_60", "days61_90", "snowflake_edition", "cap1_contract_acv",
    "first_contract_start", "kickoff_date",
}


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def _facts(value):
    if isinstance(value, dict):
        if "evidence" in value:
            yield value
        for item in value.values():
            yield from _facts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _facts(item)


def validate_email_synthesis(payload, require_applied=False):
    """Validate email-specific gates in addition to the base transcript validator.

    Does not infer relevance, validate real-world truth or execute projection read-backs.
    Call with require_applied=False before writes and True only after read-back checks.
    """
    if not isinstance(payload, dict) or payload.get("schema") != "activation_transcript_v2":
        raise ValueError("Expected activation_transcript_v2 synthesis")
    validate_synthesis(payload)  # base activation_transcript_v2 gates; bundled, no app project needed
    source = payload.get("source")
    if not isinstance(source, dict) or source.get("source_type") != "gong_email":
        raise ValueError("Expected gong_email source")
    for key in ("account_id", "activity_id", "meeting_id", "fingerprint"):
        if not _nonempty(source.get(key)):
            raise ValueError(f"Missing source {key}")
    if source["meeting_id"] != "email:" + source["activity_id"]:
        raise ValueError("Email source identity mismatch")
    source_date = date.fromisoformat(source.get("meeting_date", ""))
    length = source.get("length")
    # validate_synthesis above already enforced the declared partial-read rules (oversize, grown thread).
    covered = source.get("chars_read") if source.get("partial_read") in ("newest_message", "new_messages") else length
    if type(length) is not int or length <= 0 or source.get("chars_read") != covered:
        raise ValueError("Incomplete email coverage")
    cursor = 1
    if not isinstance(source.get("chunks"), list):
        raise ValueError("Email chunks must be a list")
    for chunk in source["chunks"]:
        if not isinstance(chunk, dict) or chunk.get("start") != cursor or type(chunk.get("length")) is not int or chunk["length"] <= 0:
            raise ValueError("Invalid email chunk coverage")
        cursor += chunk["length"]
    if cursor != covered + 1:
        raise ValueError("Email chunks have gaps or truncation")
    email = source.get("email")
    if not isinstance(email, dict) or email.get("policy_version") != EMAIL_POLICY_VERSION:
        raise ValueError("Email policy review required")
    for key in ("subject", "sender", "sent_at", "recap", "reason"):
        if not _nonempty(email.get(key)):
            raise ValueError(f"Missing email {key}")
    if len(email["recap"]) > 1200:
        raise ValueError("Email recap exceeds display bound")
    if email.get("direction") not in {"sent_by_owner", "snowflake_colleague", "customer_or_partner", "unknown"}:
        raise ValueError("Invalid email direction")
    if not isinstance(email.get("limitations"), list):
        raise ValueError("Email limitations must be explicit")
    reviewed = email.get("reviewed_categories")
    if not isinstance(reviewed, list) or set(reviewed) != set(CATEGORIES) or len(reviewed) != len(CATEGORIES):
        raise ValueError("Review all email extraction categories")
    for key in CATEGORIES:
        if not isinstance(payload.get(key), list):
            raise ValueError(f"Missing category {key}")
    classification = email.get("classification")
    if classification not in {"routine", "action_only", "substantive", "mixed"}:
        raise ValueError("Invalid relevance classification")
    has_domain = any(payload[key] for key in DOMAIN_CATEGORIES)
    if classification == "routine" and any(payload[key] for key in CATEGORIES):
        raise ValueError("Routine email cannot create domain facts or actions")
    if classification == "action_only" and (has_domain or not payload["commitments"]):
        raise ValueError("Action-only email must contain only commitments")
    if classification in {"substantive", "mixed"} and not has_domain:
        raise ValueError("Substantive email requires evidenced domain content")
    for key in CATEGORIES:
        for entry in payload[key]:
            if not isinstance(entry, dict):
                raise ValueError(f"Invalid fact in {key}")
            if key != "opportunities" and (not _nonempty(entry.get("id")) or not _nonempty(entry.get("text")) or not entry.get("evidence")):
                raise ValueError(f"Missing fact identity/text/evidence in {key}")
        for fact in _facts(payload[key]):
            if not _nonempty(fact.get("id")) or not _nonempty(fact.get("text")) or fact.get("kind") not in {"explicit", "inferred", "automated", "unknown"}:
                raise ValueError("Invalid evidenced fact")
            evidence = fact["evidence"]
            if not isinstance(evidence, list) or not evidence:
                raise ValueError("Facts require evidence")
            for item in evidence:
                if not isinstance(item, dict) or not _nonempty(item.get("meeting_id")):
                    raise ValueError("Missing evidence source")
                evidence_date = date.fromisoformat(item.get("date", ""))
                if evidence_date > source_date:
                    raise ValueError("Evidence cannot postdate its email")
                if not _nonempty(item.get("excerpt")) or len(item["excerpt"]) > 600:
                    raise ValueError("Evidence must be bounded")
    for update in payload["account_updates"]:
        if str(update.get("field", "")).strip().lower().split(".")[-1] in PROTECTED_FIELDS:
            raise ValueError("Email cannot update telemetry, contract or kickoff fields")
    if require_applied:
        review = email.get("projection_review")
        if not isinstance(review, dict) or set(review) != set(SURFACES):
            raise ValueError("All app surfaces need projection receipts")
        for surface, receipt in review.items():
            if not isinstance(receipt, dict) or not _nonempty(receipt.get("reason")) or not isinstance(receipt.get("targets"), list):
                raise ValueError(f"Invalid receipt for {surface}")
            state = receipt.get("status")
            if state not in {"verified_change", "verified_no_change", "deferred_window"}:
                raise ValueError(f"Unverified or blocked surface: {surface}")
            if state == "verified_change" and not receipt["targets"]:
                raise ValueError(f"Changed surface has no read-back target: {surface}")
            if surface in {"consumption", "waf"} and state != "verified_no_change":
                raise ValueError("Email cannot change telemetry or WAF ratings")
            if classification in {"routine", "action_only"} and surface not in {"emails", "next_steps", "meetings", "portfolio"} and state == "verified_change":
                raise ValueError("Non-substantive email cannot change domain surfaces")
            if classification == "routine" and surface in {"next_steps", "meetings"} and state == "verified_change":
                raise ValueError("Routine email cannot change actions")
    def reject_raw(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key.lower() in {"raw_content", "raw_body", "email_body", "raw_email", "transcript", "raw_transcript"}:
                    raise ValueError("Raw source persistence prohibited")
                reject_raw(item)
        elif isinstance(value, list):
            for item in value:
                reject_raw(item)
    reject_raw(payload)
    return payload
