"""Post the daily briefing to the team's Slack Workflow Builder webhook, so it arrives from the workflow (and notifies).

  python3 send_briefing.py [--recipient <SLACK_USER_ID>] --file <briefing.md> [-c <conn>] [--dry-run [--show]]

The webhook URL comes from the SLACK_BRIEFING_WEBHOOK environment variable, else from the owner-only file
~/.snowflake/cortex/secrets/slack_briefing_webhook (chmod 600), else (with -c) from the team setting
AT_SKILL_CONFIG.slack_briefing_webhook (SALES_ENGINEER only), which is then saved to that file so later runs skip the query.
Never put it on the command line or in the skill. The workflow takes two variables: `recipient` (Slack user ID) and
`briefing` (text). Long briefings are sent as numbered parts, split between lines. Standard library only.
Workflow Builder text variables render as PLAIN TEXT (no bold, headings or tables), so the briefing is converted first
(to_plain): `#`/`##` headings become an uppercase section header under a divider line, `###` become a sub-header,
`**x**`/`*x*`/`_x_` markers are removed, `|` table rows become bullet lines, `<url|label>` becomes `label: url`.
`--dry-run --show` prints the converted text.
The recipient is cached owner-only in ~/.snowflake/cortex/secrets/slack_user_id, so later runs may omit --recipient.
Exit codes: 0 sent, 2 not configured, 3 send failed or bad input (empty/missing file, bad recipient).
The script retries a network error once itself; callers must NOT re-run it (that can duplicate parts).
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

LIMIT = 3480  # leaves room for the "(i/n)" part prefix; stay well under Slack's per-message limit; workflow text variables may be shorter
SECRET_FILE = os.path.expanduser("~/.snowflake/cortex/secrets/slack_briefing_webhook")  # chmod 600
RECIPIENT_FILE = os.path.expanduser("~/.snowflake/cortex/secrets/slack_user_id")  # chmod 600
ALLOWED = re.compile(r"^https://hooks\.slack\.com/(triggers|workflows)/[A-Za-z0-9/_-]+$")


DIVIDER = "━━━━━━━━━━━━━━━━━━━━"


def _strip_marks(line):
    line = re.sub(r"<(https?://[^|>]+)\|([^>]+)>", r"\2: \1", line)
    line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
    line = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", line)
    line = re.sub(r"(?<![\w])_(?!\s)(.+?)(?<!\s)_(?![\w])", r"\1", line)
    return line.replace("`", "")


def to_plain(text):
    """Markdown or Slack mrkdwn -> clean plain text for a Workflow Builder variable."""
    out, header_row = [], None
    for raw in text.splitlines():
        line = raw.rstrip()
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            title = _strip_marks(m.group(2)).strip()
            if len(m.group(1)) == 1 and not out:          # the document title stays as the first line
                out.append(title)
            elif len(m.group(1)) <= 2:
                out += ["", DIVIDER, title.upper()]
            else:
                out += ["", title]
            continue
        if line.startswith("|"):
            cells = [_strip_marks(c).strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            if header_row is None:
                header_row = cells
                continue
            first, rest = cells[0], [c for c in cells[1:] if c and c not in ("—", "-")]
            out.append(f"• {first}" + (" · " + " · ".join(rest) if rest else ""))
            continue
        header_row = None
        line = re.sub(r"^(\s*)[-*] ", r"\1• ", line)
        out.append(_strip_marks(line))
    plain = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", plain).strip()


def chunks(text, limit=LIMIT):
    """Split at line boundaries (never mid-line); a single over-long line is split at the limit."""
    parts, cur = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:limit])
            line = line[limit:]
        if len(cur) + len(line) > limit:
            parts.append(cur)
            cur = ""
        cur += line
    if cur.strip():
        parts.append(cur)
    return parts


def save_private(path, value):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(value + "\n")
    os.chmod(path, 0o600)


def team_webhook(connection):
    """Fetch the shared webhook from Snowflake and cache it owner-only; '' if unavailable."""
    try:
        from at_common import T, run_sql
        rows = run_sql(connection, [f"SELECT config_value FROM {T}AT_SKILL_CONFIG "
                                    "WHERE config_key = 'slack_briefing_webhook'"])[0]
    except Exception:
        return ""
    url = (rows[0].get("CONFIG_VALUE") or "").strip() if rows else ""
    if not ALLOWED.match(url):
        return ""
    save_private(SECRET_FILE, url)
    return url


def post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recipient", help="Slack user ID of the owner (e.g. U0123ABCD); default: the cached ID")
    ap.add_argument("--file", required=True, help="Briefing text (Slack markdown)")
    ap.add_argument("--dry-run", action="store_true", help="Print what would be sent without posting")
    ap.add_argument("-c", "--connection", help="Snowhouse connection: fetch the team webhook if no local copy exists")
    ap.add_argument("--show", action="store_true", help="with --dry-run: print the converted plain text")
    a = ap.parse_args()
    if not a.recipient and os.path.isfile(RECIPIENT_FILE):
        a.recipient = open(RECIPIENT_FILE, encoding="utf-8").read().strip()
    if not a.recipient:
        print(json.dumps({"sent": False, "reason": "no recipient: pass --recipient once (it is then cached)"}))
        return 2
    if not re.match(r"^[UW][A-Z0-9]{6,}$", a.recipient):
        print(json.dumps({"sent": False, "reason": "recipient is not a Slack user ID"}))
        return 3
    try:
        text = open(a.file, encoding="utf-8").read().strip()
    except OSError as e:
        print(json.dumps({"sent": False, "reason": f"cannot read briefing file: {e}"}))
        return 3
    parts = chunks(to_plain(text))
    if not parts:
        print(json.dumps({"sent": False, "reason": "briefing is empty"}))
        return 3
    if len(parts) > 1:
        parts = [f"({i}/{len(parts)})\n{p}" for i, p in enumerate(parts, 1)]
    if a.dry_run:
        if a.show:
            print("\n\n".join(parts))
        print(json.dumps({"dry_run": True, "parts": len(parts), "sizes": [len(p) for p in parts]}))
        return 0
    url = os.environ.get("SLACK_BRIEFING_WEBHOOK", "").strip()
    if not url and os.path.isfile(SECRET_FILE):
        url = open(SECRET_FILE, encoding="utf-8").read().strip()
    if not url and a.connection:
        url = team_webhook(a.connection)
    if not url:
        print(json.dumps({"sent": False, "reason": "webhook not set (no local file, no team setting)"}))
        return 2
    if not ALLOWED.match(url):
        print(json.dumps({"sent": False, "reason": "webhook is not a hooks.slack.com workflow URL"}))
        return 3
    for i, part in enumerate(parts, 1):
        for attempt in (1, 2):
            try:
                post(url, {"recipient": a.recipient, "briefing": part})
                break
            except urllib.error.HTTPError as e:
                # Slack answered: a 4xx will not succeed on retry, and a retry after a 5xx may duplicate
                print(json.dumps({"sent": False, "reason": f"part {i}/{len(parts)} rejected: HTTP {e.code}"}))
                return 3
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt == 2:
                    print(json.dumps({"sent": False, "reason": f"part {i}/{len(parts)} failed: {e}"}))
                    return 3
                time.sleep(3)
        time.sleep(1)  # keep parts in order
    save_private(RECIPIENT_FILE, a.recipient)
    print(json.dumps({"sent": True, "parts": len(parts)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
