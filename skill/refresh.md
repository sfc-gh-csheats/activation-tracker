# Refresh and ad-hoc modes

Reached from SKILL.md Step R once the owner is registered in the app and has accounts. SKILL.md's hard rules and preflight have
already run (role set, OWNER resolved, registry row loaded: use its `GONG_MATCH_TERMS` for Gong filters and `display_name` for
OWNER_NAME). New accounts the owner added in the app are onboarded first per [onboard.md](onboard.md); every step below then
covers them like any other account.

## Mode detection
- **REFRESH** ("refresh my v2 team activation tracker", scheduled runs, vague asks, "I added <customer> to my v2 tracker",
  "onboard my new v2 accounts"): the run below, including onboarding of any NEW account.
- **DATA** (a chat fact: meeting, contact, use case, stage, "set kickoff date of <customer>"; there are no notes, the v2 app
  has no notes surface): targeted upsert, ✋ confirm first. DATA mode never changes the account list (only the app does) and
  never starts or finishes an insights snapshot; the next REFRESH picks the change up.
- **ARCHITECTURE** ("populate the architecture for <customer> in my v2 team activation tracker", the prompt the
  app shows under "No architecture captured yet"): see ARCHITECTURE mode below.
- **WAF** ("run the waf in my v2 team tracker"): WAF assessment mode below.

## Required detailed enrichment default
Every REFRESH uses `activation_transcript_v2`. **Speed rule:** the main session does not read
transcript-enrichment.md / email-enrichment.md at all on a normal refresh; reader subagents get [READER.md](READER.md)
and open the full contracts only for edge cases. A no-new-evidence run skips readers entirely. If v2 is unavailable, log `blocked`; never continue with a
summary-only workflow. Reuse applied ledger entries; never reread unchanged transcripts. Completion gate:
compare eligible transcript versions with applied AT_TRANSCRIPT_EXTRACTION entries. Incomplete work is
logged partial/blocked with the remaining IDs, never as success. For emails also load
[email-enrichment.md](email-enrichment.md) and the bundled [email_validation.py](email_validation.py) (which runs the bundled [synthesis_validation.py](synthesis_validation.py) base checks).
Applied legacy emails without `gong_email_v1` projection receipts require the one-time email review;
unchanged meeting transcripts do not. Reconcile calls/emails by evidence date, not processing order.

## Daily Insights dependency and output
The full Daily Insights workflow is BUNDLED in this skill's `insights/` folder; the separate
`daily-account-insights` skill is not required and must not be invoked. The scripts already implement the insight queries and payload rules (`insights_scan.py` runs every named statement in scan.sql; `build_payload.py` applies data-contracts.md; `save_snapshot.py finish` runs the verification.md structural checks). So on every REFRESH read only [team-integration.md](insights/references/team-integration.md) ("Consolidated output": triage rules, engagement status/recap, overrides) and [report-layout.md](insights/references/report-layout.md) before composing. Open WORKFLOW.md, data-contracts.md, verification.md or scan.sql ONLY when a script fails or a judgement case is not covered there. Missing bundle files or snapshot storage block insights only; finish unaffected tracker work, log partial and say so in the briefing. `refresh_prep.py` starts the owner-scoped `running` insight attempt; finalize it in step 7. No schedule change or publication is implied.

## REFRESH mode
Steps run in this order. Each reads the previous step's results; nothing is queried twice. Bundled scripts take
`-c <Snowhouse connection>` (name from `snow connection list`); keep every scratch file in ONE temp folder.
**Never print large query results into chat:** scripts write JSON files and print compact summaries; read only
what a step needs. Generate files with emoji/non-ASCII from the file-write tool or Python, never a shell heredoc.

**Handed-over accounts** (the owner ticked "Handed over" in the app, `AT_ACCOUNT.HANDED_OVER_DATE` set; only offered
after day 90): consumption + insights ONLY. No reading of their calls/emails (diff_sources marks them `HANDED_OVER`
and counts them), no meetings/actions/journey/architecture/window catch-up writes, no WAF. Report their unread
evidence in the briefing's Sources & coverage as "handed over, not read: <account> <n>" so a returning customer is
visible. Engagement status is `Handover`; never Low touch or "window ended" for them. Accounts past 90 days that are
NOT ticked stay fully active (refresh as normal). Never set or clear HANDED_OVER_DATE from a refresh; only the
owner does that in the app.

1. **Prep (ONE call, replaces separate identity/detect/onboard-prepare/work-list/consumption/healthy/snapshot-start/scan calls):** `python3 scripts/refresh_prep.py -c <conn> -o <tmp> --today <owner's local date YYYY-MM-DD>` (parallel sessions; writes `<tmp>/prep.json` with the insights `run_id`, `<tmp>/worklist.json` and `<tmp>/scan.json`; exit 1 lists any failed step, which you report or rerun on its own). The work list (from `scripts/diff_sources.py`) returns every
   Gong call (owner matched on GONG_MATCH_TERMS) and every email on owner accounts (NO participant filter) with
   `state`: calls are matched to the ledger by **fingerprint under any meeting_id** (tracker meetings are often
   calendar ids), so `applied` is reliable; `NEW`/`CHANGED`/`RETRY` calls carry the `meeting_id` to use (an existing
   same-day AT_MEETING row is reused: confirm its subject matches); emails are `NEW`/`GROWN` (with
   `prior_fingerprint`)/`RETRY`; each item has `in_window` and `oversize`. Never hand-write this diff.
   **New accounts (`is_new`, see onboard.md) are returned with a full 365 days of calls AND emails.** Accounts with NULL kickoff_date: fill it from the earliest evidenced kickoff call/email found in this run's
   evidence (never from scheduled future meetings). `in_window` = COALESCE(kickoff_date, reset_date) set and < 365 days ago (reset_date = owner reset the engagement in the app) (never fall
   back to MIN(meeting_date) for progress eligibility; that fallback is only the app's display clock).
2. **Readers start immediately** after prep (step 4). Consumption, healthy figures, the snapshot start and the insights scan are already done by prep; never rerun them.
3. **Stop early if nothing changed:** `to_read = 0` and no due WAF -> skip steps 4-5, go to step 6 (housekeeping) and 7 (insights) — report "no new
   evidence".
4. **Readers (calls and emails together):** group work items by account and give each read-only subagent
   [READER.md](READER.md) (its ONLY required reading), the connection name, owner display name, scratch folder
   and its items verbatim from worklist.json. Readers run `scripts/account_state.py` once per account, read with
   `scripts/read_source.py`, validate, write `synth_*.json` + `plan_*.json` and dry-run. Fetch RAW_CONTENT only
   for NEW/CHANGED/RETRY/GROWN items. Out-of-window accounts get meetings and actions only. The full progress
   surface (journey append-only, AT_USE_CASE/AT_DATA_SOURCE, AT_PIPELINE_LAYER, AT_MEETING_KEY_DATE,
   AT_ARCHITECTURE_DECISION, exact delivery_state / Live status / primary contact, roadmap, stage via the `stage`
   op, target_go_live_date) is defined in transcript-enrichment.md; readers consult it only for edge cases.
   Emails follow email-enrichment.md: full-body classification, owner-sent deliveries close matching actions,
   answers to open Roadmap / handover-readiness questions recorded, legacy coverage caught up once.

   **Write path (central, scripts only, never hand-written per-row SQL):** merge all `synth_*.json` into
   `<tmp>/syntheses.json` and all plans into `<tmp>/plan.json`; `scripts/write_ledger.py -c <conn> <tmp>/syntheses.json --status extracted`; then
   `scripts/apply_projections.py <tmp>/plan.json --syntheses <tmp>/syntheses.json` (one session, owner =
   CURRENT_USER(), handovers merged with safe_merge_handover, every target read back, exit 1 on a 0-row op; it also
   fills every email's `projection_review` receipts in place from the read-back); then
   `scripts/write_ledger.py --status applied <tmp>/syntheses.json`.
5. **Per changed account, once:** last_activity_date via `activity` ops (never future, never regress); **redraw the
   architecture only if AT_DATA_SOURCE/AT_PIPELINE_LAYER changed in a way the current DOT does not already show**
   (`architecture` op backs up into `diagram_dot_prev`). **Window catch-up (no rereads):** in-window accounts with
   applied extractions but no `diagram_dot` (or a progress surface skipped under the old 90-day rule) are
   re-projected from stored SYNTHESIS; report accounts with no applied extraction as "no usable transcript".
6. **Actions housekeeping (after ALL emails are applied):**
   - Every owner AT_NEXT_STEP written this run satisfies the **App field requirements** in
     [reference.md](reference.md) (ACTION_KIND, `SOURCE_SIGNALS.promises_content=true` for content-promising
     follow_ups, DUE_DATE or TIMING_TEXT, RECOMMENDATION, RATIONALE, exact OWNER_NAME, OWNER_PARTY).
   - **One call for the three housekeeping writes:** `python3 scripts/housekeeping.py -c <conn> post --today <owner's local date YYYY-MM-DD>` (always pass `--today` in a
     cloud run: the sandbox clock is UTC, not the owner's timezone) (stale discard, then contact emails and checklist done-sync in parallel). What each does:
   - **Stale discard:** (`discard` on its own) (open/in_progress actions whose age basis,
     earliest `SOURCE_SIGNALS:evidence[].date` else CREATED_AT, is >14 days before local today with no due_date on
     or after today -> `cancelled`, RATIONALE note, `auto_discarded_on`; never DELETE; `--dry-run` to preview).
     Reopen (same ID) only when evidence dated after the discard repeats it.
   - **Contact emails:** (`contact-emails`) fills `AT_CONTACT.email` only from an exact-name Gong attendee on the same account with exactly one customer email. Never guess or construct an email (e.g. firstname.lastname@domain), and never copy masked Salesforce values.
   - **Checklist sync:** (`sync-done`) ticks `done` on MEETING.my_next_steps
     items whose action is done (cancelled items stay done=false; the app reads status).
   - **Weekly WAF:** Mondays (`DAYOFWEEKISO(CURRENT_DATE())=1`) or on request, WAF assessment mode for every Skip accounts already assessed today (an AT_WAF_ASSESSMENT row with run_date = today, e.g. new accounts onboarded this run).
     in-window account that is not handed over, reusing one deployment-mapping query for all of them.
7. **Daily Insights:** the bundled read-only [insights/WORKFLOW.md](insights/WORKFLOW.md) for ALL owner accounts (the consumption same-day skip
   does not skip this). Re-run `insights_scan.py` only if step 1's (prep) scan predates a tracker change that matters
   (scan sources are SALES.RAVEN, so tracker writes don't change them). Then
   `python3 scripts/build_payload.py -c <conn> --scan <tmp>/scan.json --overrides <tmp>/overrides.json --run-start <ISO> -o <tmp>/payload.json`.
   It builds metrics, health (status by data-contracts.md heuristics, contract `values`), adoption, engagement
   (last confirmed = latest meeting with an applied transcript; default Active / Low touch) and the action lists from
   live AT_NEXT_STEP, and prints triage inputs for Needs-you-today. Write `overrides.json` with ONLY judgement:
   health status overrides (Paused etc.), engagement status/recap/changes per account (e.g. `Handover`), up to five
   recommendations (deduplicated against all owner actions; `related_action_ids`), receipt and extra coverage.
   Save with `scripts/save_snapshot.py finish --run-id <prep.json run_id> --payload <tmp>/payload.json --status ready|partial` (validates scope,
   rows, widths, actions; reads back) or `fail`. If `finish` reports "expected exactly one 'running' row", check
   whether the run is already `ready` before retrying. Engagement **Status** cells start with one of `Active`,
   `Active / independent build`, `Low touch`, `Handover`, `Blocked`, `Pause requested`, `Coverage unavailable`;
   `Low touch` = no confirmed meeting in 30 days and no agreed pause (never `Watch` for engagement). On failure keep
   the previous usable snapshot and log failed/blocked.
8. **Log (write it AFTER the briefing is delivered, so the Slack/email result is in it):** update `AT_TRACKER_USER.last_refresh_at`; one AT_REFRESH_LOG row (`run_ts=CURRENT_TIMESTAMP()`, the app's "Last refreshed"; `mode='refresh'`,
   counts, compact `changes_md`, email classification counts, coverage end, insights run_id/status). Columns: TRACKER_OWNER, RUN_TS, MODE, STATUS, ACCOUNTS_TOUCHED,
   MEETINGS_ADDED, METRICS_UPDATED, ARCHITECTURE_REDRAWN (these four are NUMBER counts, never TRUE/FALSE),
   WAF_RUN (BOOLEAN), RUN_BY, CHANGES_MD, ERROR. Advance
   email coverage only when complete. Status is partial if tracker or insights is incomplete; say which.
9. **Compose (do not print) ONE Team Activation Daily Briefing** in the adapter's consolidated output format (needs-you-today
   first). Never mark a promise done because it was displayed; completion needs delivery evidence or the owner's
   say-so. Recommendations never auto-write AT_NEXT_STEP.


**Order at the end: compose (step 9) -> deliver -> log (step 8) -> delete the scratch folder.** Deliver exactly as SKILL.md
says: interactive runs send it to Slack ("Briefing", "Slack briefing") and print nothing in chat; cloud runs skip the webhook,
DM it via the Slack connector if attached, and make the full briefing the final answer ("Cloud runs"). Then (interactive runs only) do SKILL.md Step R4, the cloud
automation check; on a first run it offers to create it.

## Complete update surface
See [reference.md](reference.md) "Complete update surface" (read only when writing a surface you're unsure of).
`snowflake_edition` is filled once at onboarding (`scripts/onboard.py prepare`): never refresh it.

## Derivation rules + stage vocabulary
- `current_stage` EXACT values only: `Kickoff`, `Foundations`, `Use-Case Build`, `Go-Live`, `Adoption/Expansion` (`Discovery` is retired; treat as `Kickoff`). Stage meanings: Kickoff = pre-activation and the initial kickoff meeting; Foundations = run phase of the build (security set up, no data ingested yet); Use-Case Build = building the use case (ingestion, data, workloads); Go-Live = use case essentially built, rolling out to test users; Adoption/Expansion = live in production and rolled out company-wide. **Stage and journey-step moves are forward-only for automation**: people may drag an account to any stage in the app, and a refresh may then advance it, but never move it backwards (`scripts/apply_projections.py` enforces this; backward-looking evidence is reported, not applied). `stage_status` is legacy (the v2 app never shows it): never set it. On stage change append
  AT_STAGE_HISTORY and set `stage_entered_date`.
- CONTACT: never room/device/`Unknown Representative` names; strip `UNSPECIFIED`.
- use_case_summary = current delivery only. Future opportunities: short Overview summary, detailed Roadmap
  handover, explicit vs inferred labels. Hypotheses never change stage or committed dates.
- Journey: one current-state `decision` sentence (rewrite in delivered terms when done) + NOTES as labelled
  `(Evidence: date)` lines, one `Owner:`, one `Remaining:` (transcript-enrichment.md journey rule).
  Agreement is not implementation.

## Freshest-wins policy
Newest information wins; `update_source` is provenance only. **Enrich, never erase**: never blank, truncate
or downgrade without an explicit newer signal. No `<>'manual'` guards. MERGE on natural keys.

## DATA mode
1. Resolve: `SELECT account_id, account_name FROM TEMP.CSHEATS_SALES_MONITORING.AT_ACCOUNT WHERE tracker_owner='<OWNER>' AND account_name ILIKE '%<name>%'`.
   ✋ STOP if not found: offer to add it via ADD ACCOUNT mode below (or the user can use **＋ Add account** in the app), then continue.
2. Tell the user which AT_ table(s) and values you'll write. ✋ Confirm.
3. Upsert with `update_source='manual'` (provenance only). The v2 app does not show `stage_status`, so status requests are answered from the Account pulse rules (team-integration.md), not written. 4. Verify with a SELECT. No redeploy needed.

## ADD ACCOUNT mode (owner explicitly asks to add an account)
Writes exactly the row the app's ＋ Add account writes. Only for OWNER (CURRENT_USER()), only when asked; never from Gong.
1. Search Salesforce:
   `SELECT salesforce_account_id ACCOUNT_ID, salesforce_account_name ACCOUNT_NAME, salesforce_owner_name OWNER_AE, geo REGION, country COUNTRY, industry INDUSTRY FROM SALES.RAVEN.D_SALESFORCE_ACCOUNT_CUSTOMERS WHERE salesforce_account_name ILIKE '%<name>%' ORDER BY 2 LIMIT 25`.
   ✋ If several match (e.g. a parent group and the operating company), show them and ask which; prefer the one with a linked Snowflake account
   (`SALES.RAVEN.D_SALESFORCE_ACCOUNT_CUSTOMERS` + `D_SNOWFLAKE_ACCOUNT`, `snowflake_account_id IS NOT NULL`). If none, stop.
2. Kickoff date only if the user gave one (else NULL: the app shows Pre Activation until the first meeting).
3. One MERGE (no-op if the owner already has it):
   ```sql
   MERGE INTO TEMP.CSHEATS_SALES_MONITORING.AT_ACCOUNT t
   USING (SELECT '<OWNER>' tracker_owner, '<ACCOUNT_ID>' account_id, '<ACCOUNT_NAME>' account_name, '<OWNER_AE>' owner_ae,
                 '<REGION>' region, '<COUNTRY>' country, '<INDUSTRY>' industry, TRY_TO_DATE('<kickoff or empty>') kickoff_date) s
   ON t.tracker_owner = s.tracker_owner AND t.account_id = s.account_id
   WHEN NOT MATCHED THEN INSERT (tracker_owner, account_id, account_name, owner_ae, region, country, industry,
        current_stage, stage_status, kickoff_date, update_source, last_updated_by, last_updated_at)
   VALUES (s.tracker_owner, s.account_id, s.account_name, s.owner_ae, s.region, s.country, s.industry,
        'Kickoff', 'On-Track', s.kickoff_date, 'manual', '<OWNER>', CURRENT_TIMESTAMP());
   ```
   Escape single quotes in values. Verify with a SELECT. It is now a NEW account: the next refresh onboards it per onboard.md
   (or run a refresh now if the user asks). Context the user supplies in the same request is then written via DATA mode.

## ARCHITECTURE mode (single account, on demand)
1. Resolve the account under OWNER as in DATA mode (✋ STOP if not found).
2. Use applied AT_TRANSCRIPT_EXTRACTION syntheses first. Then read any of the owner's Gong transcripts for
   that account from the last 365 days with no applied ledger entry (full contiguous chunks per
   transcript-enrichment.md, never store RAW_CONTENT) and apply them through the normal ledger. Also review
   the account's Gong emails under email-enrichment.md; architecture evidence need not be a meeting.
3. If there is still no usable meeting or email evidence, ask the user for the sources, ingestion, layers and
   consumers, and write them with `update_source='manual'`.
4. MERGE AT_DATA_SOURCE / AT_PIPELINE_LAYER / AT_ARCHITECTURE_DECISION, then AT_ARCHITECTURE (`summary`,
   `components`, 4-cluster `diagram_dot`, prior DOT into `diagram_dot_prev`). No confirmation needed for
   this write: running the prompt is the request. Verify with a SELECT and log AT_REFRESH_LOG
   (`mode='architecture'`).
5. Ongoing refresh: in-window accounts (365 days) are redrawn by every REFRESH automatically. If the account
   is past 365 days, say so: the daily refresh will not maintain it unless `kickoff_date` is set to a more
   recent true engagement start.

## Revert architecture
```sql
UPDATE TEMP.CSHEATS_SALES_MONITORING.AT_ARCHITECTURE
SET diagram_dot=diagram_dot_prev, diagram_generated_at=CURRENT_TIMESTAMP(), last_updated_at=CURRENT_TIMESTAMP()
WHERE tracker_owner='<OWNER>' AND account_id='<id>' AND diagram_dot_prev IS NOT NULL;
```
Revert restores ONLY `diagram_dot`; `summary` and `components` keep the latest version (there are no backup
columns for them), and `diagram_dot_prev` then equals the current diagram, so a second revert is a no-op (only one
level of undo). Tell the user both, and that the next redraw (refresh on a changed in-window account, or
ARCHITECTURE mode) rebuilds the diagram from current AT_DATA_SOURCE/AT_PIPELINE_LAYER. Verify with a SELECT and
log AT_REFRESH_LOG (`mode='architecture'`).
If `diagram_dot_prev` is NULL there's no prior version; tell the user.

## WAF assessment mode
1. Choose the account's **most active deployment** by trailing-30 credits:
   ```sql
   SELECT m.SNOWFLAKE_DEPLOYMENT, m.SNOWFLAKE_ACCOUNT_ID AS DEPLOY_ID, m.SNOWFLAKE_ACCOUNT_NAME AS LOCATOR,
          SUM(a.CREDITS_COMPUTE_WAREHOUSE_TRAILING_30_DAY) AS c30
   FROM finance.customer.salesforce_snowflake_mapping m
   LEFT JOIN SNOW_CERTIFIED.SNOWFLAKE_ACCOUNT_DEPLOYMENT.AGG_SNOWFLAKE_ACCOUNT_CREDIT_USAGE_TRAILING a
     ON a.SALESFORCE_ACCOUNT_ID = m.SALESFORCE_ACCOUNT_ID AND a.SNOWFLAKE_ACCOUNT_ID = m.SNOWFLAKE_ACCOUNT_ID
   WHERE m.SALESFORCE_ACCOUNT_ID IN ('<id>', <merged/duplicate SFDC ids>)
   GROUP BY 1,2,3 ORDER BY c30 DESC NULLS LAST, LOCATOR LIMIT 1;
   ```
   (Confirm the join columns at run time if the query errors.) Include duplicate SFDC ids that map to the same
   customer (e.g. AGD `0013r00002folmEAAQ` -> `0013r00002XXRIVAA5`). If every deployment has 0/NULL credits,
   do NOT pick arbitrarily: reuse the deployment from the account's most recent AT_WAF_ASSESSMENT row; if none
   exists, ask the user (interactive) or skip with a digest note (unattended).
2. Same session:
   ```sql
   CALL pst.svcs.sp_set_account_context(<DEPLOY_ID>,'<SNOWFLAKE_DEPLOYMENT>');  -- DEPLOY_ID is numeric, unquoted
   SELECT 'user_total' m, COUNT(*) v FROM pst.svcs.users WHERE DELETED_ON IS NULL AND DISABLED='false'
   UNION ALL SELECT 'mfa', COUNT(*) FROM pst.svcs.users WHERE DELETED_ON IS NULL AND DISABLED='false' AND HAS_MFA='true'
   UNION ALL SELECT 'pwd_no_mfa', COUNT(*) FROM pst.svcs.users WHERE DELETED_ON IS NULL AND DISABLED='false' AND HAS_PASSWORD='true' AND HAS_MFA='false'
   UNION ALL SELECT 'aa', COUNT(*) FROM pst.svcs.grants_to_users WHERE ROLE='ACCOUNTADMIN' AND DELETED_ON IS NULL
   UNION ALL SELECT 'net', COUNT(*) FROM pst.svcs.network_policies WHERE DELETED IS NULL
   UNION ALL SELECT 'mask', COUNT(*) FROM pst.svcs.masking_policies WHERE DELETED IS NULL
   UNION ALL SELECT 'row', COUNT(*) FROM pst.svcs.row_access_policies WHERE DELETED IS NULL
   UNION ALL SELECT 'rm', COUNT(*) FROM pst.svcs.resource_monitors;
   ```
   Store every telemetry value as a NUMBER in `findings.header.telemetry` with keys
   user_total/mfa/pwd_no_mfa/aa/net/mask/row/rm (the app's journey checks compare numerically).
   `HAS_MFA`/`DISABLED` are strings. Not in telemetry: SSO/SAML, SCIM, auto-suspend, failover (mark 🔸
   self-reported from transcripts, not 🔹 automated). If the CALL fails for permissions, skip and note it.
3. MERGE `waf_rich_v1` + `pillar_*` + `overall_rating` into AT_WAF_ASSESSMENT (key tracker_owner,
   account_id, run_date). Ratings 🔴🟡🟢.
4. **Always propagate to AT_CUSTOMER_JOURNEY_STEP** (enrich, never erase, **never move a step backwards** (Not Started < In Progress < Done; only people can untick a step in the app, recorded as `update_source='manual'`);
   record the finding in `decision`, `update_source='waf'`). The app derives the journey checks
   directly from the stored telemetry (the app's `JOURNEY_CHECKS`), so always keep `findings.header.telemetry`
   populated; do not write SUBSTEPS.
   Set step status to match the app's checks (Done only when ALL hold; any met → In Progress):
   | Step | Done requires |
   |---|---|
   | 4 SSO and MFA | pwd_no_mfa = 0 AND Authentication domain 🟢 (SSO confirmed) |
   | 6 Network policy | net ≥ 1 AND Network domain 🟢 |
   | 8 RBAC design | 2 ≤ aa ≤ 3 AND user_total > aa AND Privileged access 🟢 AND delivered-terms decision |
   | 9 Resource monitors | rm ≥ 1 AND Controls domain 🟢 |
   | 14 Cost optimisation | rm ≥ 1 AND Cost pillar 🟢 AND delivered-terms decision |
   | 16 Security review | mask + row ≥ 1 AND Security pillar 🟢 AND delivered-terms decision |
   Rate domains honestly (🟢 only when fully in place); use pillar names starting `Security`,
   `Reliability`, `Performance`, `Cost`, `Operational` and the domain names Authentication, Network, Privileged access
   and Controls (under Cost) so the app can match them.
5. Log AT_REFRESH_LOG (`mode='waf'`, `waf_run=TRUE`).

**waf_rich_v1:** `{"schema":"waf_rich_v1","header":{"account","mode","scope","goals","pillars_run","legend","telemetry":{"user_total":0,"mfa":0,"pwd_no_mfa":0,"aa":0,"net":0,"mask":0,"row":0,"rm":0}},"executive_summary":[...],"pillars":[{"pillar","rating","rows":[{"domain","rating","finding"}]}],"backlog":[{"label","items":[...]}],"automation":[...],"closing_note":"..."}`


## Daily automation (CLOUD only)
The daily refresh is a **cloud** automation (a Snowflake AGENT TASK created with `cortex automation`, name
`at_v2_daily_refresh` / `COCO_ROUTINE_AT_V2_DAILY_REFRESH`), so it runs even when the laptop is off. **Never create a local
Cortex Code Desktop automation (`manage_automation create`) for it.** Run every `cortex automation` command as one plain bash
command (no pipes, `&&`, `;` or redirects). Check once per interactive run (SKILL.md Step R4); never in a cloud run:

**How a cloud run works (verified):** it runs in a Snowflake sandbox as the owner, with no access to this laptop. The `snow` CLI
there has a built-in connection `default` (role PUBLIC); scripts run with `-c default` and switch to SALES_ENGINEER themselves.
The skill is not installed there: a pre-run hook downloads the current skill from the shared stage
`@TEMP.CSHEATS_SALES_MONITORING.AT_SKILL_STAGE` into `/tmp/at-skill/activation-tracker-team-v2/` at the start of every run, so every
owner always runs the maintainer's latest version. The sandbox has no internet, so the briefing is the run's final answer and
the automation emails it to the owner; with the Slack connector attached it is also DMed to the owner (SKILL.md "Cloud runs").

1. **Remove local automations for this tracker (no confirmation).** If `manage_automation` is available: `list`, `get` each, and
   `delete` only those whose **prompt** mentions the **v2** team activation tracker (e.g. `Refresh my v2 team activation tracker app`),
   whatever their id. Never delete by id alone (`team-app-daily-kickoff` is also the v1 tracker's id), never delete a prompt without
   "v2", never touch any other automation. If it is unavailable, tell the user to delete "ACE Tracker App - Daily Kickoff" themselves.
2. **Reuse or create the cloud automation.** `cortex automation list` (empty = none).
   - If `COCO_ROUTINE_AT_V2_DAILY_REFRESH` exists: `cortex automation describe at_v2_daily_refresh` and compare schedule, timezone,
     prompt and pre-run hook with the settings below; if any differ, ✋ offer to recreate it (drop, then create), showing old vs new.
     Never change a schedule silently and never create a duplicate.
   - If an older cloud automation for this tracker exists (e.g. `TEAM_ACTIVATION_DAILY`, or a prompt mentioning the team activation
     tracker), ✋ offer to drop it so the refresh does not run twice.
   - Otherwise ✋ offer to create it (skip the offer and just create it when the user's request already approves it, e.g. the
     app's one-time setup prompt says "I approve creating it"; then also run it once and confirm it succeeded):
   ```
   cortex automation create --name at_v2_daily_refresh --schedule "weekdays at 9am" --timezone <IANA tz> \
     --with-restricted-session-scope TEMP.CSHEATS_SALES_MONITORING.AT_V2_REFRESH_RSS --pre-run-hook "<HOOK>" --prompt "<PROMPT>" \
     --mcp 'SNOWFLAKE$OPS.MCP.SLACK'
   ```
   `--mcp` adds the Slack DM: include it only if `cortex automation env` lists `SNOWFLAKE$OPS.MCP.SLACK` under `mcp.connectors`
   (connected); otherwise omit it (email only) and tell the user to connect Slack in Snowsight to get the DM. Single-quote it so the
   shell keeps `$OPS`. `update` cannot add a connector: to add Slack to an existing automation, drop and recreate it.
   Timezone = the user's IANA name (macOS: `readlink /etc/localtime`, part after `zoneinfo/`; ask if unclear).
   `<HOOK>` (verbatim, no `$` variables):
   ```
   snow sql -c default -q 'USE ROLE SALES_ENGINEER; GET @TEMP.CSHEATS_SALES_MONITORING.AT_SKILL_STAGE/fetch_skill.sh file:///tmp/' > /tmp/at-fetch.log 2>&1; bash /tmp/fetch_skill.sh
   ```
   `<PROMPT>` (verbatim):
   ```
   Refresh my v2 team activation tracker app. This is an unattended cloud run: read /tmp/at-skill/activation-tracker-team-v2/SKILL.md and follow it for REFRESH, including onboarding any new accounts (skill_dir = /tmp/at-skill/activation-tracker-team-v2, Snowhouse CLI connection = default). Owner = CURRENT_USER(). Owner timezone = <TZ>: pass --today with today's date in that timezone (e.g. TZ=<TZ> date +%F). Never ask questions. Your final answer is emailed to me, so make it the full Team Activation Daily Briefing.
   ```
   Replace `<TZ>` with the same IANA timezone passed to `--timezone` (e.g. Australia/Melbourne); it is the only
   placeholder in the prompt. Without it the cloud sandbox dates everything in UTC.
   Keep the email on (do not pass `--no-email`).
   **The restricted session scope is mandatory.** Automations default to a READ-ONLY session scope, so without it every
   write is denied and the run ends `partial` ("tracker blocked, no changes saved"). `AT_V2_REFRESH_RSS` (owned by SALES_ENGINEER,
   shared by everyone with the role) allows data read and program usage everywhere and data write ONLY in schema
   `TEMP.CSHEATS_SALES_MONITORING`. Never use `--without-read-only`. If an existing automation lacks the
   scope (`describe` shows no `restricted_session_scope`), offer to recreate it. If the scope object is missing, tell the user to
   ask the app maintainer (Chloe Sheats) to recreate it:
   `CREATE OR ALTER RESTRICTED SESSION SCOPE TEMP.CSHEATS_SALES_MONITORING.AT_V2_REFRESH_RSS AS $$ extend: [SNOWFLAKE$DATA_READ_WITH_AI] privilege_scopes: {allowed_privileges: [{privileges: [data read, program usage], account: [all]}, {privileges: [data write], schemas: [TEMP.CSHEATS_SALES_MONITORING]}]} $$`
   (no `role_scopes`: that makes runs fail at start).
3. **Verify.** `cortex automation describe at_v2_daily_refresh` must show state `started`, the schedule/timezone, prompt, hook and `restricted_session_scope`.
   ✋ Offer one test run (`cortex automation execute at_v2_daily_refresh`; check with `cortex automation doctor at_v2_daily_refresh`).
   Tell the user it runs weekdays at 09:00 their time even when the laptop is off, and the briefing arrives by email (and Slack DM).

**In a cloud run:** skill_dir is `/tmp/at-skill/activation-tracker-team-v2`, the CLI connection is `default`, and there is no laptop
file access and no internet (Slack only through the attached connector). A scheduled REFRESH needs no confirmations; onboarding runs unattended; finish with the
briefing and log partial/blocked truthfully. If the run cannot finish every source, leave unfinished new accounts `Onboarding: pending`
(the next run continues).

**Maintainer note (Chloe Sheats only):** after changing the skill, upload it to the stage per folder, e.g.
`PUT 'file://<skill_dir>/*.md' @TEMP.CSHEATS_SALES_MONITORING.AT_SKILL_STAGE/activation-tracker-team-v2/ AUTO_COMPRESS=FALSE OVERWRITE=TRUE`
(and the same for `*.py`, `scripts/*.py`, `scripts/*.sh`, `insights/*.md`, `insights/queries/*.sql`, `insights/references/*.md`),
plus `PUT 'file://<skill_dir>/scripts/fetch_skill.sh' @TEMP.CSHEATS_SALES_MONITORING.AT_SKILL_STAGE/ AUTO_COMPRESS=FALSE OVERWRITE=TRUE`.
Remove files from the stage that no longer exist in the skill (e.g. `setup.md`).

## Source data model
Use [reference.md](reference.md) "Source data model" for the consumption query, Gong two-pass (filter
PARTICIPANT_NAMES on the owner's `GONG_MATCH_TERMS`, `<lookback_days>` = 30) and deployment lookup, and
"Upsert conventions + gotchas" (HASH ids prefixed with OWNER, `UPDATED_AT` vs `LAST_UPDATED_AT`, no `&` in
`-f` files, inline one-per-call `$$` MERGEs). Read just those two sections on a refresh.

## Engagement clock
Pre-kickoff / Days 0-30 / 30-60 / 60-90 / Days 90+ Active Engagement; Post Activation ONLY when the owner ticked Handed over. The app's display clock anchors on
`COALESCE(kickoff_date, MIN(meeting_date))`. Progress eligibility is the separate **365-day refresh window** and
requires a real `kickoff_date` (see REFRESH step 1); a missing kickoff is reported as unknown, not inferred.

