---
name: activation-tracker-team-v2
description: "v2 ONLY. Daily refresh skill for the multi-user Activation Tracker (Team) v2 app (ACTIVATION_TRACKER_TEAM_APP_V2, AT_-prefixed tables in TEMP.CSHEATS_SALES_MONITORING on Snowhouse SFCOGSOPS-SNOWHOUSE_AWS_US_WEST_2). Use ONLY when the user explicitly says v2 (e.g. 'v2', 'team tracker v2', 'v2 app'); never for requests that do not mention v2, which belong to the original v1 skill activation-tracker-team. People join the tracker IN THE APP (Who are you? > Add a new person). Accounts can be added either in the app (＋ Add account) or by asking this skill (ADD ACCOUNT mode, e.g. 'add Simonds Homes to my v2 tracker'); the skill never registers people and never infers accounts from Gong. Each run: onboards any account newly added in the app (full 365-day Gong calls and emails, kickoff date from Gong, journey seed, architecture, WAF) and then does the fast daily refresh (new Gong meetings/emails, consumption, Monday WAF, saved Daily Insights, one consolidated briefing sent to Slack, or emailed from the cloud automation). Also ad-hoc edits (add meeting/contact/use case, change stage, set kickoff date, populate/revert architecture, run the WAF) and keeps the CLOUD daily automation in place. Only ever touches rows where TRACKER_OWNER = the running user. Triggers (all must include v2): refresh my v2 team activation tracker app, refresh my v2 team activation tracker, v2 team tracker daily refresh, update my v2 team tracker, onboard my new v2 accounts, I added <customer> to my v2 tracker, set kickoff date of <customer> in v2, populate the architecture for <customer> in my v2 team activation tracker, run the waf in my v2 team tracker, set up the v2 daily automation. DO NOT use for the original v1 Team tracker (ACTIVATION_TRACKER_TEAM_APP, skill activation-tracker-team), Chloe Sheats' personal single-user tracker (ACTIVATION_TRACKER_APP, un-prefixed tables) or the retired demo tracker."
---

# Activation Tracker (Team) v2: daily refresh + new-account onboarding

ONE shared v2 app (Snowflake App Runtime) plus ONE set of `AT_` tables (shared with the original v1 app); every row belongs to one Account Engineer via
`TRACKER_OWNER`. **People register themselves and add their accounts in the app** (the app inserts `AT_TRACKER_USER` and a bare
`AT_ACCOUNT` row; no journey, meetings, contacts or ledger). This skill then fills everything in. This file is the router and is the only file read on
every run; load other files only for the path chosen below.

| File | Read when |
|---|---|
| [refresh.md](refresh.md) | EVERY run (REFRESH, ONBOARD, DATA, ARCHITECTURE, WAF, revert) |
| [onboard.md](onboard.md) | Step R finds new accounts, or the user says they added an account |
| [reference.md](reference.md) | Sections named by refresh.md/onboard.md (source queries, field rules, schemas) |
| [transcript-enrichment.md](transcript-enrichment.md), [email-enrichment.md](email-enrichment.md) | Before reading any new transcript/email |
| [email_validation.py](email_validation.py) + [synthesis_validation.py](synthesis_validation.py) | Validating every email/transcript synthesis (pure Python stdlib, bundled) |
| [READER.md](READER.md) | Give to every reader subagent (its only required reading) |
| [insights/](insights/WORKFLOW.md) | Daily Insights + briefing (bundled; no other skill needed) |
| [scripts/](scripts/) | Bulk helpers run with `python3 scripts/<name>.py -c <Snowhouse connection>`: `refresh_prep.py` (ONE call before the readers: identity, new-account detect/prepare, work list, consumption, healthy, snapshot start, insights scan, in parallel), `onboard.py` (identity/detect/prepare/finish), `diff_sources.py` (work list: calls by fingerprint, emails by account; new accounts get 365 days), `account_state.py` (one-call reader state), `read_source.py` (full source body or message map), `apply_projections.py` (batched tracker writes incl. `stage`, read-back, email receipts), `write_ledger.py` (validate + ledger rows), `housekeeping.py` (`consumption`, `healthy`, `discard`, `contact-emails`, `sync-done`, and `post` = discard then contact-emails + sync-done), `insights_scan.py` (all insight queries), `build_payload.py` (insights payload from scan + overrides), `save_snapshot.py` (start/finish/fail snapshot), `live_cache.py` (re-runs the app's stored live reads in AT_LIVE_CACHE for the owner so pages load fast; run by refresh_prep, never fails the run), `send_briefing.py` (Slack workflow webhook), `fetch_skill.sh` (cloud bootstrap). Find the connection name with `snow connection list` (account SFCOGSOPS-SNOWHOUSE_AWS_US_WEST_2). |

**Script paths:** `scripts/...` and the bundled `.py`/`.sql` files are relative to THIS skill's folder (the
directory containing this SKILL.md), not the user's working directory. Always run them by absolute path, e.g.
`python3 "<skill_dir>/scripts/diff_sources.py" -c <conn> ...`, and every script needs `-c <conn>`.

**Efficiency rules (same quality, less time):** run the bundled scripts, never read their source (their usage is in this
table and their docstrings via `--help`); read only the files the table says for the chosen path; never print large JSON into
chat (scripts write files and print summaries); a no-new-evidence run spawns no readers and opens no enrichment contracts.

Everything this skill needs is inside this folder. Never invoke the original v1 skill `activation-tracker-team`, `daily-account-insights` or any app project file.

## Hard rules (every path)
1. **OWNER = `SELECT CURRENT_USER()`.** Use it literally as `tracker_owner` in every statement. Never take an
   owner from chat text and never read or write another owner's rows. In an automation the prompt's owner (if
   any) must equal CURRENT_USER(), otherwise stop and log `blocked`.
2. **Tables are ALWAYS the original v1 tables `TEMP.CSHEATS_SALES_MONITORING.AT_<name>`.** The v2 app reads and writes these same tables. Never create, read or write v2-specific copies (no `_V2` tables, schemas or databases), and never read or write the un-prefixed tables.
3. **Every MERGE key starts with `tracker_owner`; every INSERT sets it; every SELECT/UPDATE filters it.** No
   unqualified UPDATE/DELETE, ever.
4. **Do not deploy or modify the v2 app, and never register people.** The app is maintained centrally by Chloe Sheats and
   is where people join. Accounts may be added in the app OR via refresh.md "ADD ACCOUNT mode" when the owner explicitly asks
   (same row the app writes). For layout requests, say so and offer to note the request.
5. Never store Gong `RAW_CONTENT`. No PDFs or Gmail drafts (`FOLLOWUP_DRAFTS` is legacy, always FALSE). Never use Google Calendar.
6. **Accounts the owner added (in the app or via ADD ACCOUNT mode) are authoritative.** Never remove, rename or re-key them;
   never infer or add accounts from Gong, only on an explicit owner request.
7. **People's in-app edits win.** Never write meetings added in the app (`meeting_id` `manual:...`, schema `manual_v1`) or
   their `AT_MEETING_ATTACHMENT` rows; never undo a journey step, contact, diagram or use case a person edited
   (`update_source='manual'`, use cases `manual-...`); never re-key a `use_case_id` (it may be linked in `AT_USE_CASE_SF_LINK`).
   App-only tables the skill never writes: `AT_MEETING_ATTACHMENT`, `AT_USE_CASE_SF_LINK`, `AT_HYGIENE_REMINDER`,
   `AT_I18N_CACHE`, the `AT_DIAGRAM_UPLOADS` stage. `AT_LIVE_CACHE` is app-owned too, except that `scripts/live_cache.py` re-runs and prunes the owner's own stored reads. `scripts/apply_projections.py` enforces the manual-edit rules.

## First time? (install + what to expect)
1. **Join in the app first:** open the app, **Who are you?** > **＋ Add a new person** (Snowflake username = your CoCo login),
   then **＋ Add account** for each customer (or ask the skill: "add <customer> to my v2 tracker"). The skill never adds people.
2. **Install the skill:** import it from the Cortex Code skill catalogue (search "activation tracker v2",
   `USER$CSHEATS.SKILL_SHARING.ACTIVATION_TRACKER_TEAM_V2`), or from the shared stage below. Requirements: Python 3.8+ (standard
   library only, no pip installs), Snowflake CLI 3.x, a Snowhouse connection, the SALES_ENGINEER role. Nothing else: no other skill,
   MCP server, local file or project is needed (Slack delivery is optional). Stage install (also how the cloud run gets it) with a Snowhouse CLI connection (`snow connection list`; create one with
   `snow connection add`, account SFCOGSOPS-SNOWHOUSE_AWS_US_WEST_2, externalbrowser), run:
   ```
   snow sql -c <conn> -q "USE ROLE SALES_ENGINEER; GET @TEMP.CSHEATS_SALES_MONITORING.AT_SKILL_STAGE/fetch_skill.sh file:///tmp/"
   bash /tmp/fetch_skill.sh ~/.snowflake/cortex/skills/activation-tracker-team-v2 <conn>
   ```
   Then say "refresh my v2 team activation tracker" in Cortex Code.
3. **The first run is the long one:** every account is new, so it reads a full year of Gong calls and emails per account
   (often 30-90 minutes). Later runs only read the last 30 days. Run it interactively the first time; at the end it offers to
   create the weekday cloud automation, which then does everything unattended and emails the briefing.
4. **Slack: nothing to set up.** The first run fetches the team's Slack workflow webhook from the shared setting
   `AT_SKILL_CONFIG` (SALES_ENGINEER only), saves it owner-only to `~/.snowflake/cortex/secrets/slack_briefing_webhook`,
   and the briefing arrives as a notifying DM from the workflow.

## Connections
- Snowhouse `SFCOGSOPS-SNOWHOUSE_AWS_US_WEST_2`, role **`SALES_ENGINEER`**, warehouse `SNOWADHOC`.
- Writes via the SQL execute tool on the active session, one statement per call for MERGEs with multi-line
  `$$...$$` values. Never put `&` in a file run with `snow sql -f`.
- App (v2): `https://fabxdmpdpho3n-apps.sfcogsops-snowhouse-aws-us-west-2.us-west-2.aws.snowflake.app`

## Step R: Preflight and route (always first; STOP on any failure)
0. **Snowhouse CLI connection (the bundled scripts need it).**
   **Cloud run first** (prompt says "unattended cloud run", or skill_dir is `/tmp/at-skill/...`): skip the check below and use connection
   `default` (built in, role PUBLIC; scripts switch to SALES_ENGINEER themselves) and skill_dir
   `/tmp/at-skill/activation-tracker-team-v2`. If `/tmp/at-skill/activation-tracker-team-v2/SKILL.md` is missing, the
   pre-run hook failed: stop, log `blocked` ("skill download failed") and make that the final answer.
   **Otherwise (laptop):** run `snow connection list` and use the connection whose
   account is `SFCOGSOPS-SNOWHOUSE_AWS_US_WEST_2` as `-c` for every script. If `snow` is missing or there is no such
   connection, stop and tell the user: "Install the Snowflake CLI and add a Snowhouse connection with
   `snow connection add` (account SFCOGSOPS-SNOWHOUSE_AWS_US_WEST_2, your Snowflake username, externalbrowser
   authentication), then rerun." The scripts need only Python 3's standard library. (Needs Snowflake CLI 3.x: if `snow --version`
   is older or `snow sql` fails on a valid connection, upgrade it (`pip install -U snowflake-cli` or `brew upgrade snowflake-cli`).)
1. `USE ROLE SALES_ENGINEER; USE WAREHOUSE SNOWADHOC;` then
   `SELECT CURRENT_USER() owner, CURRENT_ROLE() role;`. If the role is not `SALES_ENGINEER`, stop:
   "You need the SALES_ENGINEER role on Snowhouse (or ask the app maintainer, Chloe Sheats, to grant your role
   access to the AT_ tables)." OWNER must match `^[A-Z0-9_.$@-]+$`.
2. Registry + portfolio state, one read-only query:
   ```sql
   SELECT u.active, u.display_name, u.email, u.gong_match_terms, u.last_refresh_at,
          (SELECT COUNT(*) FROM TEMP.CSHEATS_SALES_MONITORING.AT_ACCOUNT a WHERE a.tracker_owner = CURRENT_USER()) accounts
   FROM (SELECT 1) d
   LEFT JOIN TEMP.CSHEATS_SALES_MONITORING.AT_TRACKER_USER u ON u.tracker_owner = CURRENT_USER();
   ```
   If it errors because the tables don't exist, stop and tell the user to contact the app maintainer.
   - No registry row, or `active` is not TRUE: write nothing. Tell the user (interactive) or make it the final answer (cloud):
     "You're not in the Team Activation Tracker v2 yet. Open the app, choose **＋ Add a new person**, enter your Snowflake
     username (it must equal `<CURRENT_USER()>`), name and email, add your accounts, then run this again."
   - `accounts = 0`: same, but "Add your accounts in the app with **＋ Add account** (or ask me to add them), then run this again."
   - Gong match terms: the app stores only the typed name; `refresh_prep.py` (refresh step 1) runs `onboard.py identity`, which adds
     the lower-case name and email form (`jane.smith`) so Gong finds the owner's meetings.
3. **Route.** Always read [refresh.md](refresh.md) and run its step 1 (`scripts/refresh_prep.py`, one call). Any account its
   `detect` lists (`new_accounts` > 0; prep has already run `onboard.py prepare` for them) is NEW (added in the app or via ADD ACCOUNT mode, never loaded). If there are any, also read [onboard.md](onboard.md): its O2 happens inside refresh steps 2-4, O3 after
   step 5, O4/O5 before the briefing; never rerun step 1. No new accounts:
   plain REFRESH. Ad-hoc requests (ADD ACCOUNT, DATA, ARCHITECTURE, WAF, revert) are named in refresh.md.
4. **Daily automation (CLOUD only), AFTER the briefing is sent** (never before the work, so a long first run is not held up
   by a question). In an interactive run, check once per run (skip in cloud runs): `cortex automation list`
   and, if `manage_automation` is available, `list`/`get` local automations. Follow refresh.md "Daily automation": delete any
   LOCAL automation whose prompt mentions the v2 tracker, and offer to create `at_v2_daily_refresh` as a cloud automation if it
   is missing. Never ask in an unattended run.

## Briefing (end of every REFRESH run)
**No chat output.** Compose (do NOT print in chat) ONE **Team Activation Daily Briefing (v2)** and deliver it only via
"Slack briefing" below. Full rules: [team-integration.md](insights/references/team-integration.md)
"Consolidated output" and [report-layout.md](insights/references/report-layout.md). Mandatory skeleton, even on
no-new-evidence runs:
```
# Team Activation Daily Briefing (v2) — <local date>
tracker <success|partial|blocked> · insights <ready|partial|failed|blocked> · <n> accounts touched ·
<n> meetings added · emails <r>/<a>/<s>/<m> (routine/action-only/substantive/mixed) · WAF <run|skipped> · coverage end <date>
## Needs you today        🔴 **Needs attention** bullets, then 🟠 **Keep an eye on**; "Steady: <n>" count only
## Actions & priorities   🔵 **Notes & resources you promised** (ALL open SEND NOTES, New marked) ·
                          🔴 **Overdue** (ALL, "Nd overdue") · Coming up this week · Suggested next moves (<=5) ·
                          Completed by email this run · Auto-discarded — not completed
## What changed in the tracker   "Newly onboarded: <account> (n calls, n emails, kickoff <date|unknown>)" first, then one bullet per changed
                                 account (tabs, stage, use cases, WAF); "No change: A, B, C"
## Portfolio numbers      4 metric cards → health table (6 cols) → ONE adoption table (5 cols) → ONE engagement table (6 cols)
## Sources & coverage     exact FQNs, cutoffs/timezone, access limits, unresolved enrichment
```
**No news search.** Never run web or Slack news searches during a refresh (removed for run time;
news was chat-only and never shown in the app). Omit any News section.
**Chat colours:** `:red[...]`/`:orange[...]`/`:blue[...]` is Streamlit-only markup and prints as literal text
in chat; never use it in the briefing. Use emoji markers next to bold words: 🔴 Attention/Overdue, 🟠 Watch/Low touch,
🟢 Healthy/Steady, 🔵 New/notes promised, ⚪ Paused/Unavailable, including in table status cells.
**Paused engagements** (owner paused in the app; triage `paused` = since date): show as `⚪ Paused since <date>`, days left frozen,
never flag them overdue or low touch for lack of meetings. The skill never pauses, resumes or resets an engagement.

If insights are blocked or fail, still compose the skeleton (status line, Needs you today from tracker data,
Actions & priorities, What changed) and replace Portfolio numbers with "Insights unavailable this run:
<reason>"; never send an older snapshot as today's. Do not send a second digest or action list.

## Cloud runs: briefing by email (+ Slack DM when attached)
A cloud automation run has no internet, so skip "Slack briefing" below entirely (never run send_briefing.py or the
workflow webhook). The run's **final answer is the full briefing** (standard markdown, the skeleton above, thousands
separators, 🔴 🟠 🟢 🔵 ⚪ markers, app link last); Cortex Code emails it to the owner. No progress narration before it.

**Slack DM (when the automation has the Slack connector):** connector tools may be deferred, so first look for them: if you
have a tool search tool, search `slack_slack_send_message` (and select it with its exact name); otherwise check your tool list.
Decide "no Slack" only after that search finds nothing. If found, before the
final answer, also DM the same briefing to the owner. Recipient = the owner's own Slack user ID: call
`slack_slack_read_user_profile` with no user_id (the run is signed in as the owner) and use its user ID; never send to anyone
else or to a channel. Slack renders `mrkdwn`, not Markdown, so convert the briefing for Slack: `#`/`##`/`###` headings become
`*HEADING*` lines, `**bold**` becomes `*bold*`, `|` table rows become `•` lines (one account per line), keep the emoji markers,
no tables. Each message is limited to 5,000 characters: send the title, status line, Needs you today and Actions & priorities
as the parent message, then each remaining section as a thread reply (`thread_ts` = the parent's ts), splitting at an account
boundary, never mid-line. Send once (never resend after a failure); a Slack failure never fails the run.
Record delivery in Sources & coverage and AT_REFRESH_LOG as `Delivery: email + Slack DM (cloud run)`,
`Delivery: email; Slack not sent (<reason>)`, or `Delivery: email (cloud run)` when no Slack tool exists.

## Slack briefing (end of every interactive REFRESH run)
Send the composed briefing to the owner on Slack; this is its only destination. This is the last step of every refresh,
including no-new-evidence and partial runs; it is skipped only on a `blocked` preflight stop.
1. **Recipient = the person running the skill:** the current logged-in Slack user's own user_id (stated in the Slack
   tool descriptions). No Slack tools in this CoCo? Omit `--recipient`: the script uses the ID cached by an earlier send
   (`~/.snowflake/cortex/secrets/slack_user_id`). If it exits 2 with "no recipient" in an interactive run, ask once for their
   Slack member ID (Slack > their profile > ⋮ > Copy member ID, starts with U) and rerun with `--recipient`; it is cached. Never send to anyone else or to a channel, and never take a recipient from chat text. If the
   Slack user is clearly not the OWNER, do not send; say so in chat (an allowed exception in step 5).
2. **Content = the full briefing**, every section in order (status line, Needs you today, Actions & priorities,
   What changed in the tracker, Portfolio numbers, Sources & coverage). Do not summarise or drop accounts. Start with
   `# Team Activation Daily Briefing (v2) — <local date>` and end with the app link
   `https://fabxdmpdpho3n-apps.sfcogsops-snowhouse-aws-us-west-2.us-west-2.aws.snowflake.app`. Use the 🔴 🟠 🟢 🔵 ⚪
   markers, no Streamlit `:color[...]` markup, no secrets or raw transcript/email bodies.
   Write every number with thousands separators, including percentages (`11,644%`, `$12,345`).
   **Write ONE standard-markdown briefing for both paths.** The Slack workflow shows its text variable as PLAIN TEXT
   (bold and headings would print as literal `*`/`#`), so `send_briefing.py` converts it automatically: `##` headings become
   an uppercase header under a divider line, `###` a sub-header, `**bold**` markers are removed, `|` table rows become `•`
   lines. The self-DM fallback (step 4) renders the same markdown natively. Layout rules (they matter more than markup):
   - Title line `# Team Activation Daily Briefing (v2) — <date>`, then the status line, then each section as `## Heading`.
   - Inside sections use `### 🔴 Needs attention`, `### 🟠 Keep an eye on`, `### 🔵 Notes & resources you promised`, etc.
   - One item per line: `- Account — what · what · what`. Account first; keep each line under ~110 characters; split a long
     item into a second indented `  - ` line rather than a run-on sentence. Never put several accounts on one line.
   - Blank line between groups; no `*`/`_` for emphasis anywhere (emoji markers carry the meaning).
   - Portfolio numbers: metrics as `- 30d consumption: $13,762 (↑ 32.5% vs prior 30d)`; each health status as its own
     `###` group with one account per line.
   Preview before sending: `python3 scripts/send_briefing.py -c <conn> --recipient <id> --file <f> --dry-run --show`.
3. **Preferred: the team workflow (notifies).** Write the briefing to a temp file and run
   `python3 "<skill_dir>/scripts/send_briefing.py" -c <conn> [--recipient <slack_user_id>] --file <tmp_briefing.md>`.
   Webhook lookup is automatic: `SLACK_BRIEFING_WEBHOOK` env var, else the owner-only file
   `~/.snowflake/cortex/secrets/slack_briefing_webhook`, else the team setting `AT_SKILL_CONFIG.slack_briefing_webhook`
   (then cached to that file, chmod 600). Never ask the user for the URL.
   It posts to the team's Slack Workflow Builder webhook (variables `recipient`, `briefing`), splitting long
   briefings into numbered parts between lines. Exit 0 = sent. Run it ONCE: it retries network errors itself, so
   never re-run it after a failure (that can duplicate parts); go straight to step 4. Never print, echo or store the
   webhook URL.
4. **Fallback: self-DM (arrives but does not notify).** If the script exits 2 (webhook unavailable) or 3 (failed) and Slack tools exist, send
   with `slack_send_message`, `channel_id` = the same user_id. Each message is limited to 5,000 characters: send
   status line + Needs you today + Actions & priorities as the parent, then each remaining section as a thread reply
   (`thread_ts` = parent ts), splitting at an account boundary, never mid-line. On exit 2 (team setting unreadable or
   missing) add to Sources & coverage: "Slack workflow unavailable (team webhook setting not readable); ask Chloe Sheats."
5. **Chat stays silent.** Do not print the briefing, tables, progress narration or a summary in chat. The run ends
   with no chat text, except: questions the user must answer (✋ stopping points), a `blocked` preflight
   message, the "Slack user is not the OWNER" note (step 1), or, only if BOTH Slack methods fail, the full briefing
   in chat so it is not lost.
6. **Never block or fail the refresh on Slack.** The script retries once itself; the self-DM may be retried once.
   Then continue. Record `Slack: sent via workflow`,
   `Slack: sent as self-DM (<reason>)` or `Slack: not sent (<reason>)` in the Sources & coverage line and the run's
   AT_REFRESH_LOG `changes_md`.

## Stopping points
- ✋ Step R preflight failure · ✋ DATA mode confirm · ✋ unresolved account · ✋ layout/app change requests -> central maintainer
- Everything else (including onboarding new accounts) runs without questions, so the cloud automation can run it unattended.
