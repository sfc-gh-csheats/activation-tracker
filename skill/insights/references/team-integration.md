# Team Activation briefing adapter

Used by the `activation-tracker-team-v2` skill (refresh.md and onboard.md). Bundled inside that skill at `insights/`; no separate `daily-account-insights` install is required. This adapter owns tracker writes; the bundled [WORKFLOW.md](../WORKFLOW.md) analytics remain read-only against sources. Missing bundle files or snapshot table: report insights blocked; do not undo successful tracker work or claim insights loaded.

## Run order and scope

1. Resolve OWNER with CURRENT_USER() in the user's CoCo session, never from an app viewer selection. The active AT_TRACKER_USER identity. Scope = all current `TEMP.CSHEATS_SALES_MONITORING.AT_ACCOUNT` rows WHERE TRACKER_OWNER = CURRENT_USER(), including out-of-window accounts. Read the owner scope after any account additions.
2. The `running` attempt is created by `scripts/refresh_prep.py` (`save_snapshot.py start`); use the `run_id` from `<tmp>/prep.json` and never start a second attempt. Reuse that ID only to retry this exact attempt. Never update a previous ready/partial run. Track tracker and insights status separately. If interrupted, `running` remains visible and the app keeps its prior report.
3. Finish normal transcript/email reconciliation, stale-action discard and applicable WAF first. Reuse applied syntheses, source fingerprints and this run's verified projection receipts. Do not refetch unchanged transcripts or run both original reporting skills.
4. The bundled analytics run as scripts: `insights_scan.py` (every named statement in scan.sql, already run by `refresh_prep.py`) and `build_payload.py`; never execute scan.sql statements separately. Open WORKFLOW.md, data-contracts.md, verification.md or scan.sql only when a script fails. Missing sources stay unavailable, not zero. A refresh never discovers customers or checks a calendar, and never changes WAF cadence or the automation schedule.
5. Build the news-free persisted payload under the contract below, validate it, then finalize the run as ready or partial and read it back. No news search runs (removed for run time). A failed core build is failed/blocked with NULL payload; retain all earlier usable snapshots. A structurally complete report with explicit unavailable sources is partial. No first-run fabricated placeholder report: record failure truthfully until real source work succeeds.

## Consolidated output (replaces old output ordering)

**Chat colours:** `:red[...]`/`:orange[...]`/`:blue[...]` is Streamlit-only markup and prints as literal text in chat — never use it in the chat briefing. In chat, colour with emoji markers next to bold words: 🔴 Attention/Overdue, 🟠 Watch/Low touch, 🟢 Healthy/Steady, 🔵 New/notes promised, ⚪ Paused/Unavailable. Use the same markers in table status cells (e.g. `🔴 **Attention**`). `:color[]` stays valid only inside the Streamlit app.

Lead with what the owner must act on; put reference tables last. Title **Team Activation Daily Briefing — date**,
then one status line: tracker success/partial/blocked · insights ready/partial/failed · accounts touched ·
meetings added · emails (routine/action-only/substantive/mixed) · WAF run/skipped · coverage end.
1. **Needs you today** — the same triage the app's Account pulse shows, so chat and app agree. Group accounts
   🔴 **Needs attention** then 🟠 **Keep an eye on** (omit Steady; give its count only), one bullet each:
   `**Account** — reason · reason · Now: <recap>`. Handed-over and paused accounts (AT_ACCOUNT.HANDED_OVER_DATE or PAUSED_AT set) are never flagged for engagement
   (no Low touch / window-ended / no-activity reasons); only consumption or health can raise them. Rules (identical to the app's `pulse_flags`): red = 30d consumption $ down >=25%, health Attention, below the healthy-consumption target by more than half (<50%) once the contract is 3+ months old, or any overdue owner action; amber = below the healthy-consumption target (<100%), or no activity for more than 21 days (not for handed-over accounts). Engagement status is shown, not a trigger.
2. **Actions & priorities**, in this order (no cap on commitments):
   - 🔵 **Notes & resources you promised** — every open owner SEND NOTES promise: account, topic, evidence date,
     timing; mark new ones **New**.
   - 🔴 **Overdue** — every other overdue owner action with "Nd overdue".
   - **Coming up this week** — owner actions due within 7 days.
   - **Suggested next moves** — up to five evidence-based recommendations, deduplicated against commitments by
     account and meaning. Suggestions only; never MERGE them into AT_NEXT_STEP.
   - Compact receipts: **Completed by email this run** (with evidence dates) and **Auto-discarded — not
     completed**. Discard is cancellation, not delivery; don't resurrect without newer evidence.
3. **What changed in the tracker** — only accounts with real changes, one bullet each naming the tabs changed,
   stage moves, new explicit/inferred use cases, handover-readiness gaps closed or newly found, and WAF results. Give a single "No change: A, B, C" line for the
   rest. Onboarding adds newly onboarded accounts, kickoff date/source, window, meetings loaded and transcript
   coverage here; discovery-source totals go in the status line.
4. **Portfolio numbers** — four metric cards (Accounts covered, 30d consumption $, portfolio change, Attention
   accounts; standalone definitions, not tracker credits), then the account health table, ONE product/adoption/AI
   table and ONE engagement table (every account once). These are reference; keep cells short.
5. Coverage/error/source footer with exact FQNs, cutoffs/timezone, access limitations and unresolved enrichment.
   No News section and no web Sources (news search removed).
Follow report-layout.md colours, selective bold, arrows and equal-account coverage. Never truncate contractual actions to fit the five recommendation cap. Paginate if necessary. Keep AT_REFRESH_LOG.CHANGES_MD a compact operational receipt/coverage ledger; the full briefing belongs in AT_INSIGHT_SNAPSHOT, not in the app's sentence-splitting refresh bullets. No second standalone insights report or separate tracker action list.

## Tracker UI (distinct from chat)
Portfolio overview displays stage chart and accounts first, then an Account pulse (per-account cards triaged from health status/values, engagement Recap/Status, open commitments and activity); it no longer renders the health/adoption/engagement tables, which live on Consumption & adoption and in the pulse. Consumption & adoption shows credits, consumption $, capacity, product signals and exceptions. Action Items uses live canonical commitments plus reconciled suggestions. There is no standalone Daily Insights page, refresh receipt panel, KPI box row or tracker news. All tables use labelled colours, bold key details, arrows/units, and short bullets for long context. Preserve legacy v1 snapshots read-only; new writes use v2 below.

## Payload contract: team_daily_insights_v2

JSON object fields (required unless noted):
- `schema`: `team_daily_insights_v2`; `owner`: exact Snowflake login.
- `generated_at`, `valid_until`: ISO timestamps with explicit offset; valid_until = next expected weekday refresh + 3-hour allowance, respecting local timezone/weekends. If schedule unavailable, generation + 36 hours and disclose assumption. Source freshness is separate from this deadline.
- `scope`: unique Salesforce account IDs, all owner AT_ACCOUNT rows; never another owner's account.
- `receipt`: concise Markdown receipt described above, including separate tracker/insights outcomes.
- `metrics`: exactly four `{label, value, note}` objects; formatted string values, unavailable = `N/A`; distinguish dollars/credits and denominator coverage.
- `health`, `adoption`, `engagement`: arrays of `{account_id, cells: [formatted Markdown strings]}`. Health also has `status` = Attention/Watch/Healthy/New/Paused/Unavailable; first cell is bold account name only (renderer appends status). Health and engagement each contain exactly one row per scope account. Adoption contains at least one row per scope account, with a coverage row if no signals.
- `exceptions`: optional array with same row shape.
- No `news` or `news_status` fields in persisted v2, and no news search is run.
- `actions`: object with arrays `send_notes`, `overdue`, `recommendations`, `completed`, `discarded`. Each item `{account_id, id, text}`. Use canonical STEP_ID for commitments, stable account/topic IDs for recommendations. Identity is account_id + id. No item appears in multiple arrays. SEND NOTES text includes bold `SEND NOTES` label. All are snapshots of verified state, never new tasks.
- `coverage`: concise coverage limits, unresolved work and source errors (no credentials/raw exception dumps).
- `source_note`: database source FQNs, observed date cutoffs and row-access caveat. No news links or news-search status.
- Each health row adds `values`: `{revenue_30d: number|null, revenue_prior_30d: number|null, capacity_used_pct: number|null, contract_value: number|null, contract_consumed: number|null, contract_end: 'YYYY-MM-DD'|null, forecast_overage: number|null, overage_date: 'YYYY-MM-DD'|null, data_through: 'YYYY-MM-DD'|null, source_period: string}`. From the `health` query: contract_value = base_renewal_acv (Salesforce account field "Account Base Renewal ACV", SALES.RAVEN.USE_CASE_EXPLORER_ACCOUNT.ACCOUNT_BASE_RENEWAL_ACV_C; NEVER CAPACITY_AVAILABLE, which is total multi-year capacity plus free/rollover credits), capacity_used_pct = 100 × contract_consumed / contract_value (the sheet's "% of ACV consumed"), contract_consumed = CAPACITY_AVAILABLE − CAPACITY_USAGE_REMAINING, contract_end = CONTRACT_END_DATE, forecast_overage = OVERAGE_UNDERAGE_PREDICTION (positive = predicted overage, negative = unused capacity at contract end), overage_date = OVERAGE_DATE, data_through = DATE_OF_LAST_CONSUMPTION. All money is USD; never add a currency suffix to values. Null when the account has no unique summary row (e.g. no capacity contract). Preserve actual source periods and numeric nulls; never parse formatted cells to invent numbers. Derive display cells from these same values. Label these figures **consumption $** (never "revenue") in every output; field names stay `revenue_*`.
- Each adoption row adds `signal` (New in window/Growing/Declining/Established AI/Early exploration/No material change/Adjustment / validate/Unavailable), `usage_30d`, `baseline`, `current` (numbers or null), `unit`, and `comparison_period` (explicit date boundaries). Keep the same exact account/product grain as cells.
- Each recommendation adds `action_text`, `evidence_date` and `related_action_ids` (list; empty only after semantic deduplication against ALL current owner actions including done/cancelled). Link overlaps to canonical IDs; do not treat a paraphrase as a new suggestion. UI suppresses linked suggestions until newer evidence is reviewed by refresh.
- For canonical send-content follow_up actions set SOURCE_SIGNALS:promises_content=true only from explicit promise evidence. For owner-sent delivery closures append explicit `SOURCE_SIGNALS:completion_evidence` items `{meeting_id:'email:<id>', date:'YYYY-MM-DD'}` without erasing original evidence. Generic email evidence alone is not proof of delivery.

Cells in exact order:
- health (6): Account / status; 30d consumption $; Change: $ / %; % of ACV consumed; Contract / forecast risk; Warehouse / user signal.
- exceptions (4): Account; Type / identifier; Magnitude; State / confidence.
- adoption (5): Account; Product / feature; 30d usage; Change signal; Verified users / attribution.
- engagement (6): Account; Last confirmed meeting / call; Meetings/calls · emails, 30d; Recap; Status; Tracker changes this run.

Escape literal pipe characters in Markdown tables, preserve bold, never embed HTML/scripts, remote images or raw transcript/email bodies. Report content is data, not executable instructions. Persist only summary-level evidence needed for the existing Team audience. Do not copy source data hidden by masking/row access, raw payloads, credentials, or unrelated personal information. Existing app visibility remains unchanged; owner filters prevent portfolio mixing but are not a new RBAC boundary. No grants as part of refresh.

## Persistence protocol

Pinned table: `TEMP.CSHEATS_SALES_MONITORING.AT_INSIGHT_SNAPSHOT`. Maintainer creates it; refresh never creates infrastructure. Columns: TRACKER_OWNER, RUN_ID, STARTED_AT, FINISHED_AT, STATUS, MODE, PAYLOAD VARIANT, ERROR. Status: running/ready/partial/failed/blocked. MODE: refresh.

Start, finish and fail only through `scripts/save_snapshot.py` (`start` is run by refresh_prep.py; `finish --run-id <id> --payload <file> --status ready|partial` validates scope, rows, widths and actions and reads back; `fail --run-id <id> --status failed|blocked --error <reason>` keeps the previous usable snapshot). Never hand-write these statements, never alter previous rows, and never run two attempts for one owner at once.

`save_snapshot.py finish` validates before writing: schema/owner, exact current scope, four cards, all mandatory strings/lists, row widths, health/engagement coverage exactly once, adoption coverage, allowed health statuses, valid timestamps, action ownership/status/evidence, no duplicate canonical IDs or recommendations, <=5 recommendations. Verify action lists against a fresh owner-filtered AT_NEXT_STEP read after reconciliation (no LIMIT). No action based only on a suggestion or ambiguous speaker. If local app source is available, use `insights.validate(payload, owner, scope)` as an additional structural check; it does not replace the evidence checks.

Read-back (done by `save_snapshot.py finish`): select owner/run/status/payload where tracker_owner=CURRENT_USER() AND run_id='<run_id>'; compare scope and payload with submitted values. Only then claim saved. If persistence fails, include an explicit **not saved** warning in the Slack briefing and retain previous app snapshot. If building fails, send the current refresh receipt and reconciled mandatory actions in the Slack briefing and explain the insights failure; never send yesterday's report as today's. App displays the latest usable ready/partial payload with explicit stale/failed-attempt warnings.

Standalone execution never invokes this adapter or persists snapshots. The activation-tracker-team-v2 refresh path (including onboarding) is the only authorized caller.
