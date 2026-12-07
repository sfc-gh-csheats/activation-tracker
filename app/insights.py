"""Read-only rendering and validation of versioned Team briefing snapshots."""
import json
import re
from datetime import datetime, timezone

SCHEMA = "team_daily_insights_v1"
TABLES = {
    "health": ("Account health", ["Account / status", "30d consumption $", "Change: $ / %", "Capacity used", "Contract / forecast risk", "Warehouse / user signal"]),
    "exceptions": ("Operational exceptions", ["Account", "Type / identifier", "Magnitude", "State / confidence"]),
    "adoption": ("Product adoption & AI/ML", ["Account", "Product / feature", "30d usage", "Change signal", "Verified users / attribution"]),
    "engagement": ("Meetings & engagement", ["Account", "Last confirmed meeting / call", "Meetings/calls · emails, 30d", "Recap", "Status", "Tracker changes this run"]),
}
ACTIONS = [("send_notes", "Notes you promised to send"), ("overdue", "Other overdue actions you own"),
           ("recommendations", "Recommended priorities"), ("completed", "Completed by email this run"),
           ("discarded", "Auto-discarded — not completed")]
COLORS = {"Attention": "red", "Watch": "orange", "Healthy": "green", "New": "blue",
          "Paused": "gray", "Unavailable": "gray"}


def parse_payload(value):
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict):
        raise ValueError("Briefing payload must be an object")
    return value


def timestamp(value):
    result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Briefing timestamps must include a timezone")
    return result


def validate(payload, owner, account_ids=None):
    """Reject incomplete shape, cross-owner payloads and missing portfolio rows."""
    payload = parse_payload(payload)
    if payload.get("schema") not in (SCHEMA, "team_daily_insights_v2") or payload.get("owner") != owner:
        raise ValueError("Briefing schema or owner mismatch")
    generated = timestamp(payload["generated_at"])
    if timestamp(payload["valid_until"]) <= generated:
        raise ValueError("Freshness deadline must follow generation time")
    scope = payload["scope"]
    if (not isinstance(scope, list) or not scope
            or not all(isinstance(item, str) and item for item in scope)
            or len(scope) != len(set(scope))):
        raise ValueError("Scope must contain unique account IDs")
    if account_ids is not None and set(scope) != set(account_ids):
        raise ValueError("Portfolio changed since this snapshot; refresh insights")
    cards = payload["metrics"]
    if not isinstance(cards, list) or len(cards) != 4:
        raise ValueError("Exactly four portfolio metrics are required")
    for card in cards:
        if not isinstance(card, dict):
            raise ValueError("Invalid metric")
        if not all(isinstance(card.get(key), str) and card[key].strip() for key in ("label", "value")):
            raise ValueError("Metric labels and formatted values are required")
    for key, (_, columns) in TABLES.items():
        rows = payload.get(key, []) if key == "exceptions" else payload[key]
        if not isinstance(rows, list):
            raise ValueError(f"{key} must be a list")
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("cells"), list):
                raise ValueError(f"Invalid {key} row shape")
            if key == "health" and row.get("status") not in COLORS:
                raise ValueError("Unknown health status")
            if row.get("account_id") not in scope or len(row["cells"]) != len(columns):
                raise ValueError(f"Invalid {key} row")
            if not all(isinstance(cell, str) for cell in row["cells"]):
                raise ValueError("Display cells must be strings")
        ids = [row["account_id"] for row in rows]
        if key in ("health", "engagement") and (len(ids) != len(scope) or set(ids) != set(scope)):
            raise ValueError(f"{key} must cover every account exactly once")
        if key == "adoption" and set(ids) != set(scope):
            raise ValueError("Adoption must disclose coverage for every account")
    if not isinstance(payload.get("actions"), dict):
        raise ValueError("Actions must be an object")
    seen = set()
    for key, _ in ACTIONS:
        actions = payload["actions"][key]
        if not isinstance(actions, list) or (key == "recommendations" and len(actions) > 5):
            raise ValueError("Invalid action list or more than five recommendations")
        for item in actions:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                raise ValueError("Invalid action shape")
            identity = (item.get("account_id"), item.get("id"))
            if identity[0] not in scope or not identity[1] or identity in seen:
                raise ValueError("Invalid or duplicated canonical action")
            if not isinstance(item.get("text"), str) or not item["text"].strip():
                raise ValueError("Actions require display text")
            seen.add(identity)
    for key in ("receipt", "coverage", "source_note"):
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            raise ValueError(f"Missing {key}")
    if payload.get('schema') == 'team_daily_insights_v2':
        if payload.get('news') or payload.get('news_status'):
            raise ValueError('Tracker snapshots must exclude news')
        validate_typed(payload)
    else:
        if not isinstance(payload.get('news'), list):
            raise ValueError('Legacy news must be a list')
        if not all(isinstance(item, str) for item in payload['news']):
            raise ValueError('Legacy news items must be strings')
    return payload


def validate_typed(payload):
    import math
    for row in payload['health']:
        values = row.get('values')
        if not isinstance(values, dict):
            raise ValueError('V2 health requires typed values')
        for key in ('revenue_30d', 'revenue_prior_30d', 'capacity_used_pct'):
            if key not in values:
                raise ValueError(f'Missing typed {key}')
            value = values[key]
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError('Typed values must be finite numbers or null')
        for key in ('contract_value', 'contract_consumed', 'forecast_overage'):
            value = values.get(key)
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError('Typed values must be finite numbers or null')
        for key in ('contract_end', 'overage_date', 'data_through'):
            value = values.get(key)
            if value is not None and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(value)):
                raise ValueError(f'Typed {key} must be YYYY-MM-DD or null')
        if not isinstance(values.get('source_period'), str) or not values['source_period']:
            raise ValueError('Typed values require source period')
    for row in payload['adoption']:
        if row.get('signal') not in ('New in window', 'Growing', 'Declining', 'Established AI', 'Unavailable', 'No material change', 'Early exploration', 'Adjustment / validate'):
            raise ValueError('V2 adoption needs an exact signal')
        for key in ('usage_30d', 'baseline', 'current'):
            value = row.get(key)
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError('Adoption values must be numeric or null')
        if not row.get('unit') or not row.get('comparison_period'):
            raise ValueError('Adoption needs units and comparison period')
    for item in payload['actions']['recommendations']:
        if not isinstance(item.get('related_action_ids'), list) or not all(isinstance(value, str) for value in item['related_action_ids']):
            raise ValueError('Recommendations need explicit action links')
        if not item.get('action_text') or not item.get('evidence_date'):
            raise ValueError('Recommendations need action text and evidence date')


def markdown_table(key, rows, colored=False):
    columns = TABLES[key][1]
    lines = ["| " + " | ".join(columns) + " |", "| " + " | ".join(["---"] * len(columns)) + " |"]
    for row in rows:
        cells = [cell.replace("|", "\\|").replace("\n", " ") for cell in row["cells"]]
        status = row.get("status")
        if colored and key == "health" and status in COLORS:
            cells[0] += f" · :{COLORS[status]}[**{status}**]"
        elif key == "health" and status:
            cells[0] += f" · **{status}**"
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _product(row):
    return row["cells"][1].split(" · ")[0].strip()


def _money(value):
    return f"${value:,.0f}" if abs(value) >= 10 else f"${value:,.2f}"


def _person(text):
    import re
    names = []
    for local in re.findall(r"([\w.+-]+)@", text):
        names.append(" ".join(part.capitalize() for part in re.split(r"[._+-]", local) if part))
    return names


def adoption_summary(rows, names, max_moves=3):
    """One row per account: main adoption signals + verified attribution, mirroring the chat briefing."""
    grouped = {}
    for row in rows:
        grouped.setdefault(row["account_id"], []).append(row)
    output = []
    for account_id, name in names.items():
        items = grouped.get(account_id)
        if not items:
            continue
        new = [_product(r) for r in items if r.get("signal") == "New in window"]
        moves = [r for r in items if r.get("signal") in ("Growing", "Declining")
                 and r.get("baseline") is not None and r.get("current") is not None
                 and abs(r["current"] - r["baseline"]) >= 1]
        moves.sort(key=lambda r: abs(r["current"] - r["baseline"]), reverse=True)
        early = [_product(r) for r in items if r.get("signal") == "Early exploration"]
        established = [_product(r) for r in items if r.get("signal") == "Established AI"]
        parts = []
        if new:
            parts.append("**" + ", ".join(dict.fromkeys(new)) + " new in window**")
        for r in moves[:max_moves]:
            arrow = "↑" if r["current"] > r["baseline"] else "↓"
            parts.append(f"{_product(r)} {arrow} {_money(r['baseline'])}→{_money(r['current'])}")
        if established:
            parts.append("established " + ", ".join(dict.fromkeys(established)))
        if early:
            parts.append("early " + "/".join(dict.fromkeys(early)) + " exploration")
        if parts:
            signal = "; ".join(parts)
        elif all(r.get("signal") == "Unavailable" for r in items):
            signal = "Unavailable"
        else:
            signal = "No material observed product signal"
        people = []
        for r in items:
            people.extend(_person(r["cells"][4]))
        people = list(dict.fromkeys(people))
        if people:
            attribution = ", ".join(people)
        elif signal == "Unavailable":
            attribution = "—"
        else:
            attribution = "Feature attribution unavailable"
        output.append((name, signal, attribution))
    return output


def sections(payload, colored=False):
    """Identical content/order for chat Markdown and the native Streamlit view."""
    output = []
    for key, (title, _) in TABLES.items():
        if payload.get(key):
            output.append((title, markdown_table(key, payload[key], colored)))
    if payload.get('schema') == SCHEMA:
        output.append(("Customer news", "\n".join("- " + item for item in payload.get("news", [])) or payload.get("news_status", "")))
    action_parts = []
    for key, title in ACTIONS:
        items = payload["actions"][key]
        action_parts.append("#### " + title)
        action_parts.append("\n".join(f"{index + 1}. {item['text']}" if key == "recommendations" else "- " + item["text"]
                                      for index, item in enumerate(items)) or "None recorded in this snapshot.")
    output.append(("Actions & priorities", "\n\n".join(action_parts)))
    output.append(("Coverage & sources", payload["coverage"] + "\n\n" + payload["source_note"]))
    return output


def restrict(payload, account_ids):
    """Drop rows for accounts no longer in the portfolio; the rest of the snapshot stays usable."""
    keep = set(account_ids)
    out = dict(payload)
    out["scope"] = [a for a in payload["scope"] if a in keep]
    for key in TABLES:
        if isinstance(payload.get(key), list):
            out[key] = [r for r in payload[key] if r.get("account_id") in keep]
    if isinstance(payload.get("actions"), dict):
        out["actions"] = {k: [i for i in v if i.get("account_id") in keep] for k, v in payload["actions"].items()}
    return out


def select_snapshot(rows, owner, account_ids, now=None):
    """Rows arrive newest-first; an unsuccessful attempt never hides a usable report."""
    now = now or datetime.now(timezone.utc)
    notices = []
    if not rows:
        return None, ["No insights snapshot yet. Run setup or refresh your team activation tracker."]
    latest = rows[0]
    if latest.get("STATUS") not in ("ready", "partial"):
        notices.append(f"Latest insights attempt: {latest.get('STATUS', 'unknown')}. Showing the last usable snapshot if available.")
    for row in rows:
        if row.get("TRACKER_OWNER") != owner or row.get("STATUS") not in ("ready", "partial"):
            continue
        try:
            # Shape/owner checks only; a portfolio change narrows the snapshot instead of hiding it.
            payload = validate(row.get("PAYLOAD"), owner)
        except (ValueError, TypeError, KeyError):
            notices.append("A saved snapshot is invalid; it was not displayed.")
            continue
        if account_ids is not None:
            current = set(account_ids)
            covered = set(payload["scope"]) & current
            if not covered:
                notices.append("The saved snapshot covers none of your current accounts. Refresh to build one.")
                continue
            payload = restrict(payload, current)
            pending = len(current - covered)
            if pending:
                notices.append(f"{pending} account(s) added since this snapshot will appear in insights "
                               "after the next refresh.")
        if row.get("STATUS") == "partial":
            notices.append("Partial insights coverage. Unavailable sources are identified below.")
        if timestamp(payload["valid_until"]) < now:
            notices.append("Stale snapshot: refresh is overdue. Figures and actions below are historical, not live.")
        return payload, list(dict.fromkeys(notices))
    return None, list(dict.fromkeys(notices + ["No usable insights snapshot. Refresh the team tracker to build one."]))


def render(st, rows, owner, account_ids):
    st.subheader("Daily Insights")
    payload, notices = select_snapshot(rows, owner, account_ids)
    for notice in notices:
        st.warning(notice)
    if payload is None:
        st.code("Refresh my team activation tracker app", language=None)
        return
    st.caption(f"As of {payload['generated_at']} · {owner} · Saved briefing; use Action Items for live commitment status.")
    st.markdown(payload["receipt"])
    for col, card in zip(st.columns(4), payload["metrics"]):
        with col.container(border=True):
            st.metric(card["label"], card["value"])
            if card.get("note"):
                st.caption(card["note"])
    for title, body in sections(payload, colored=True):
        st.markdown("### " + title)
        st.markdown(body)
    if payload.get("news"):
        st.caption(payload.get("news_status", ""))


AI_WORDS = ("cortex", "agent", "analyst", "ml", "machine learning", "ai ", "ai_", "snowflake intelligence", "(via si)", "spcs")


def _is_ai(row):
    import re
    text = " " + re.sub(r"[^a-z]+", " ", (_product(row) + " " + (row.get("cells") or ["", ""])[1]).lower()) + " "
    return any(f" {word.strip(' _()').replace('(', '')} " in text or word.strip() in ("cortex", "agent", "analyst", "snowflake intelligence") and word.strip() in text for word in AI_WORDS)


def adoption_highlights(rows, names, min_change=20, min_pct=0.25, max_moves=8):
    """At-a-glance view: new adoption, material moves only, and quiet accounts."""
    grouped = {}
    for row in rows:
        grouped.setdefault(row["account_id"], []).append(row)
    new, moves, quiet = [], [], []
    for account_id, name in names.items():
        items = grouped.get(account_id)
        if not items:
            continue
        material = False
        fresh = [r for r in items if r.get("signal") == "New in window"]
        if fresh:
            material = True
            new.append({"account": name, "products": list(dict.fromkeys(_product(r) for r in fresh)),
                        "ai": any(_is_ai(r) for r in fresh),
                        "people": list(dict.fromkeys(p for r in fresh for p in _person(r["cells"][4])))})
        for r in items:
            base, cur = r.get("baseline"), r.get("current")
            if r.get("signal") not in ("Growing", "Declining") or base is None or cur is None:
                continue
            delta = cur - base
            pct = delta / base if base else 1.0
            if abs(delta) >= min_change and abs(pct) >= min_pct:
                material = True
                moves.append({"account": name, "product": _product(r), "baseline": base, "current": cur,
                              "delta": delta, "pct": pct, "ai": _is_ai(r), "people": _person(r["cells"][4])})
        if not material:
            quiet.append(name)
    moves.sort(key=lambda m: abs(m["delta"]), reverse=True)
    return {"new": new, "growing": [m for m in moves if m["delta"] > 0][:max_moves],
            "declining": [m for m in moves if m["delta"] < 0][:max_moves], "quiet": quiet}
