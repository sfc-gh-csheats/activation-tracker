# Onboarding new accounts (added in the app or via ADD ACCOUNT mode)

Reached from SKILL.md Step R when `scripts/onboard.py detect` lists accounts. Read [refresh.md](refresh.md) too: onboarding is a
normal refresh in which the NEW accounts get their whole history instead of 30 days. Everything is idempotent and unattended
(no questions), so a cloud run can do it. Never discover accounts from Gong, never register people, never use Google Calendar.

A NEW account is one the owner added with **＋ Add account** in the app or via refresh.md ADD ACCOUNT mode: it has an `AT_ACCOUNT` row (name, region, optional
activation start date) and nothing else (no journey rows, meetings, contacts, use cases, ledger). It stays NEW until `onboard.py finish`.

## O1. Prepare (already done by `scripts/refresh_prep.py`; run `onboard.py prepare` by hand only if prep reported it failed)
- `kickoff_date`: filled ONLY when empty, from the earliest past Gong meeting on that account where the owner is a participant (any age).
  A date the owner typed into the app is never changed. No Gong meeting -> stays NULL (reported as UNKNOWN; the owner can set it
  in the app). Never invent a date, never fall back to MIN(meeting_date), never check a calendar.
- `snowflake_edition` (highest edition in the last 30 days), the 24 `AT_CUSTOMER_JOURNEY_STEP` rows ('Not Started') and the
  `Onboarding: pending` marker in `AT_ACCOUNT.NOTES`.
- It prints each account's kickoff date and `in_window` (kickoff set and < 365 days ago). Progress fields (journey, architecture,
  roadmap, pipeline, stage) apply only to in-window accounts; accounts with an unknown kickoff still get meetings, emails, actions,
  contacts and the ledger, with every other fact kept in the synthesis (they are re-projected automatically on a later refresh
  once the owner sets a kickoff date, see refresh.md step 5 "Window catch-up").

## O2. Read the whole history
`scripts/diff_sources.py` already ran inside `refresh_prep.py` (refresh step 1) and gave NEW accounts **365 days for BOTH calls and
emails** (30 days for everything else). Use `<tmp>/worklist.json`; never run it again here and never pass `--days`.
- Calls: the owner's Gong meetings on the account (matched on `GONG_MATCH_TERMS`). Emails: every Gong email on the account (no
  participant filter). Both are fingerprint-matched, so nothing already applied is read again.
- Read, synthesise, validate and apply exactly as refresh.md steps 2-4 (READER.md subagents, `write_ledger.py`,
  `apply_projections.py`). Group by account, a few accounts per subagent; very large threads follow email-enrichment.md.
  **First run (every account new):** spawn readers in parallel, up to 6 at a time, 2-3 accounts each, biggest accounts
  split across readers; apply each batch centrally as soon as its readers return so progress is saved even if the run is cut short.
  Accounts with no Gong calls or emails at all still get journey, edition, consumption and the insights row.
  If subagents are unavailable (e.g. a cloud run), read sequentially, newest first. Oversize emails (>200,000 chars) and
  long quoted threads follow the contiguous-coverage rules in email-enrichment.md; never certify a source that was not fully
  covered, list its activity id in the briefing instead.
- Historical commitments that are already older than 14 days with no completion evidence are written straight to
  `cancelled` (with `auto_discarded_on`) and reported as one count, not listed one by one (refresh.md step 6 discards them anyway).
  Apply that discard only after ALL emails of the account are applied, so completion evidence closes items as `done` first.

## O3. Build the rest of the account (in-window accounts, same run, no waiting for Monday)
1. Per account once: `last_activity_date`, kickoff evidence (if still NULL and a reader found an evidenced kickoff call/email
   dated in the past, set it and note `Kickoff source: Gong`; never from a scheduled future meeting).
2. Architecture: draw the DOT from `AT_DATA_SOURCE`/`AT_PIPELINE_LAYER` when the account has any (refresh.md step 5).
3. **WAF** immediately for every in-window new account (refresh.md "WAF assessment mode"); skip with a briefing note if the
   `pst.svcs` call is not permitted.
4. Consumption and healthy figures are done by `refresh_prep.py` (refresh step 1); contact emails by `housekeeping.py post`
   (refresh step 6). Do not run them here.

## O4. Finish
For each account whose every in-scope source is `applied` in the ledger (re-run `diff_sources.py`: no NEW/RETRY/CHANGED/GROWN item
for it): `python3 scripts/onboard.py -c <conn> finish --accounts <id,id>`. That replaces the marker with `Onboarded: <date>`.
An account with anything left over stays pending and the next run (the cloud automation) continues it. Say which ones in the briefing.

## O5. Report
In "What changed in the tracker" start with `Newly onboarded:` per account: calls and emails loaded, kickoff date (or unknown and why),
stage/window, use cases found, WAF result, remaining gaps. Unknown kickoff dates are also a 🟠 "Keep an eye on" item with the
instruction to tell CoCo "set kickoff date of <customer> in v2" so the progress fields can fill in (the app has no kickoff editor).
The run's AT_REFRESH_LOG `changes_md` names the onboarded accounts.
