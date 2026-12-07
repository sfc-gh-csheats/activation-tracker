# Reference (shared by onboard.md and refresh.md)

Read only the sections a step names. Refresh normally needs *Source data model* and *App field requirements*.

## App field requirements for AT_NEXT_STEP (Action Items page)
The app groups actions only from these fields, so set them on every owner action:
- `ACTION_KIND` from the allowed list; `send_information` for any promise to send notes/resources.
- For `follow_up` that promises content, `SOURCE_SIGNALS.promises_content = true` (otherwise it will not appear
  under **Notes & resources you promised**).
- `DUE_DATE` when a date was stated or clearly implied; otherwise `TIMING_TEXT` (e.g. "after next workshop").
- `RECOMMENDATION` is the short action text shown as the item; `RATIONALE` is the one-line hover context.
- `OWNER_NAME` exactly equal to the registry display_name; `OWNER_PARTY` not `customer`/`partner` for owner items.

## Complete update surface
| App area | AT_ table.column(s) |
|---|---|
| Sidebar dot | healthy-consumption pace (`AT_HEALTHY_CONSUMPTION`, else snapshot `health.values`); not stage_status |
| Portfolio stage chart and stage columns | `AT_ACCOUNT.current_stage` (people can also drag stages in the app) |
- Portfolio Accounts grid columns: Status (Pre Activation = no kickoff_date and no past non-email meeting after any reset_date; Paused = PAUSED_AT set; Post Activation = owner ticked Handed over; else Active), healthy-consumption %, Actual End (handed-over date), Account Name, AE Name (read live from D_SALESFORCE_ACCOUNT_CUSTOMERS.salesforce_owner_name; stored owner_ae is only a fallback), Activation Start Date (kickoff_date), End Date (today + Days Left), Days Left (90 − (days since kickoff − PAUSED_DAYS − days in the current pause), negative past the window, never clamped; kickoff = kickoff_date, else the first past non-email meeting after reset_date), Actual Consumption YTD / Base Renewal ACV / % Consumed (read live by the app from SALES.RAVEN.DD_SALESFORCE_ACCOUNT_A360 total_revenue / capacity_purchased / perc_capacity_purch, current contract), Patch (SALES.RAVEN.D_SALESFORCE_ACCOUNT_CUSTOMERS.territory). AT_ACCOUNT needs only account_id, account_name and kickoff_date for this grid. The Home page shows the same table for every registered owner (extra ACE column, "Filter by person"), so a newly set-up ACE's accounts appear there automatically once their AT_TRACKER_USER row exists.
| Portfolio Account pulse + account header banner | snapshot `health.status/values`, `engagement` Recap/Status/last touch, open `AT_NEXT_STEP`, `last_activity_date`, kickoff_date |
| Account header cards | `AT_ACCOUNT.current_stage/kickoff_date/target_go_live_date/last_activity_date`, latest `AT_CONSUMPTION_METRIC.last30/days31_60` |
| Consumption & adoption page | snapshot `health.values` only, all in USD: 30d consumption $ and change vs prior 30d (% hidden when no positive baseline), consumed on contract, base renewal ACV (Salesforce `ACCOUNT_BASE_RENEWAL_ACV_C`), % of ACV consumed, contract end, forecast at end (overage/underuse), health; caption "Last updated <generated_at>" + data-through date; plus `adoption`. Credits are not shown on this page |
| Action Items page | `AT_NEXT_STEP` fields listed under *App field requirements* + snapshot recommendations |
| Healthy consumption (deployed app) | `AT_HEALTHY_CONSUMPTION(tracker_owner,account_id,actual_consumption,healthy_target,contract_start,as_of)`, written by `housekeeping.py healthy` each run |
| Use cases added in the app | `AT_USE_CASE` rows whose `use_case_id` starts with `manual-` were added by a person (pipeline, `delivery_state='future_opportunity'`). When a transcript/email describes the same use case, update that row (same `use_case_id`) instead of inserting a duplicate; never delete or rename it. |
| Overview: Key contacts | `AT_CONTACT(name,role,is_primary,notes,email,email_source)` (email only from exact Gong attendee matches; never guessed); rows with `update_source='manual'` were added or edited by a person in the app: never overwrite them |
| Overview: Business and industry | `AT_ACCOUNT.business_description` |
| Overview: Use case summary + list | `AT_ACCOUNT.use_case_summary` + `AT_USE_CASE` |
| Overview: edition / AE / SE / manager | live in v2 (see *Read live by the v2 app*); `AT_ACCOUNT.snowflake_edition/owner_ae/se/manager` are fallbacks |
| Customer Journey | `AT_CUSTOMER_JOURNEY_STEP(status,decision,notes,manual_checks_met,manual_by)`; people tick/untick steps in the app (`update_source='manual'`, either direction); automation only moves a step forwards (`apply_projections.py` enforces it) 24 steps; checks derived live by the app's `JOURNEY_CHECKS` from meetings, contacts, use cases, data sources, pipeline, architecture, WAF telemetry, consumption and adoption |
| Architecture | `AT_ARCHITECTURE(diagram_dot,summary,diagram_dot_prev)`, `AT_DATA_SOURCE`, `AT_PIPELINE_LAYER`, `AT_ARCHITECTURE_DECISION` |
| Meetings | `AT_MEETING.notes_rich` (meeting_gong_v1) + `AT_MEETING_KEY_DATE` |
| Emails | `AT_TRANSCRIPT_EXTRACTION.synthesis.source.email` and applied-only ledger entries; full-body cross-tab projection receipts |
| Roadmap | cumulative `AT_USE_CASE.HANDOVER` (+ use case go_live_date); AT_CUSTOMER_NOTE is not read by v2 |
| Meetings added in the app | `AT_MEETING` rows `manual:<uuid>` (schema `manual_v1`) + `AT_MEETING_ATTACHMENT`: app-owned, never written |
| Salesforce use-case links, hygiene, translations, diagram uploads | `AT_USE_CASE_SF_LINK`, `AT_HYGIENE_REMINDER`, `AT_I18N_CACHE`, stage `AT_DIAGRAM_UPLOADS`: app-owned, never written (hygiene reads AT_MEETING and AT_USE_CASE first_identified_on/delivery_state/eacv) |
| Consumption | `AT_CONSUMPTION_METRIC(credits,run_rate,trend,last30,days31_60,days61_90)` |
| Daily Insights | `AT_INSIGHT_SNAPSHOT` owner-scoped versioned briefing and attempt status |
| Stage audit / last refreshed | `AT_STAGE_HISTORY`, `AT_REFRESH_LOG` |

`snowflake_edition` is filled once by `scripts/onboard.py prepare`: a refresh never changes it.

### Read live by the v2 app (not from the stored copies)
The v2 app no longer depends on these stored values; it reads the upstream tables on every view (cached 5 minutes) and
uses the stored column only as a fallback when the upstream has no row. The skill still writes the columns at onboarding because
the original v1 app shares the same tables, but a refresh never needs to keep them current.

| Shown in v2 | Live source | Stored fallback |
|---|---|---|
| AE, SE, region, country, industry | `SALES.RAVEN.D_SALESFORCE_ACCOUNT_CUSTOMERS` (`salesforce_owner_name`, `lead_sales_engineer_name`, `geo`, `country`, `industry`) | `AT_ACCOUNT.owner_ae/se/region/country/industry` |
| Snowflake edition | `SALES.RAVEN.DD_SUBSCRIPTION_A360.SERVICE_LEVEL` (highest per account; the daily revenue fact is too slow for a live read) | `AT_ACCOUNT.snowflake_edition` |
| Contract ACV, contract start | `SALES.RAVEN.DD_SALESFORCE_ACCOUNT_A360.capacity_purchased`, `SDA_CONSUMPTION_SUMMARY_VIEW.CONTRACT_START_DATE` | `AT_ACCOUNT.cap1_contract_acv/first_contract_start` |
| Current 30/60/90-day credits | `SNOW_CERTIFIED.SNOWFLAKE_ACCOUNT_DEPLOYMENT.AGG_SNOWFLAKE_ACCOUNT_CREDIT_USAGE_TRAILING` | latest `AT_CONSUMPTION_METRIC` row |
| Consumption tiles, health status, contract/forecast, adoption rows, portfolio metric cards | `SDA_CONSUMPTION_SUMMARY_VIEW`, `USE_CASE_EXPLORER_ACCOUNT`, `A360_*` views (same rules as `build_payload.py`) | `AT_INSIGHT_SNAPSHOT.payload` health/adoption/metrics |
| Weekly Pulse, Salesforce use cases, grid contract figures | `A360_*`, `SDA_USE_CASE_VIEW`, `DD_SALESFORCE_ACCOUNT_A360` | none (always live) |

Still stored (judgement or history): `AT_CONSUMPTION_METRIC` past days (trend chart), `AT_INSIGHT_SNAPSHOT` engagement/actions/recommendations,
`manager` (no upstream column identified), everything LLM-derived, and all in-app state.

## Derivation rules (from Gong transcripts and substantive emails)
- **business_description**: one short markdown paragraph on what the company does.
- **use_case_summary**: current delivery only. Future opportunities get separate 1-2 sentence
  SHORT_DESCRIPTION entries (Overview) and cumulative HANDOVER (Roadmap), labelled discussed vs AI-inferred.
- **CONTACT**: customer attendees + named decision-makers. Never room/device/`Unknown Representative`
  names. Strip `UNSPECIFIED`. `is_primary=TRUE` for the main sponsor.
- **current_stage** uses EXACT vocabulary (anything else drops the account off the Portfolio chart):
  `Kickoff`, `Foundations`, `Use-Case Build`, `Go-Live`, `Adoption/Expansion` (`Discovery` is retired; treat as `Kickoff`). Stage meanings: Kickoff = pre-activation and the initial kickoff meeting; Foundations = READY phase (security and account set up, no data ingested yet); Use-Case Build = building the use case (ingestion, data, workloads); Go-Live = use case essentially built, rolling out to test users; Adoption/Expansion = live in production and rolled out company-wide. **Stage moves are forward-only for automation**: people may drag an account to any stage in the app, and a refresh may then advance it, but never move it backwards (`scripts/apply_projections.py` enforces this; backward-looking evidence is reported, not applied).
- **stage_status** is legacy: the v2 app never shows it, so the skill never sets it. On every stage set/change append AT_STAGE_HISTORY and set `stage_entered_date`.
- **PIPELINE_LAYER**: medallion Bronze/Silver/Gold (+ orchestration), `purpose`, `tooling`, `layer_order` 1..N.
- **target_go_live_date** only if discussed. **CUSTOMER_JOURNEY_STEP.decision**: one current-state
  sentence mapped to the closest step; NOTES as labelled `(Evidence: date)`, one `Owner:`, one `Remaining:`.
  Choosing a design is not implementation; Done needs completion evidence.

## Freshest-wins update policy
The newest information wins. `update_source` is provenance only, not a write lock. Safety net: **enrich,
never erase** — never blank, truncate or downgrade an existing value without an explicit newer signal.
When adding to journey notes, append new `(Evidence: date)` lines; replace the single `Owner:`/`Remaining:` lines in place.


## Source data model (copy-paste)
`<ids>` = comma-quoted SFDC account ids.

**Consumption:**
```sql
SELECT SALESFORCE_ACCOUNT_ID,
       ROUND(SUM(CREDITS_COMPUTE_WAREHOUSE_TRAILING_30_DAY),1)       AS c30,
       ROUND(SUM(CREDITS_COMPUTE_WAREHOUSE_TRAILING_30_DAY_PRIOR),1) AS c30_prior,
       ROUND(SUM(CREDITS_COMPUTE_WAREHOUSE_TRAILING_90_DAY),1)       AS c90
FROM SNOW_CERTIFIED.SNOWFLAKE_ACCOUNT_DEPLOYMENT.AGG_SNOWFLAKE_ACCOUNT_CREDIT_USAGE_TRAILING
WHERE SALESFORCE_ACCOUNT_ID IN (<ids>) GROUP BY 1;
```
`run_rate=round(c30)`, `credits=last30=c30`, `days31_60=c30_prior`, `days61_90=c90-c30-c30_prior`;
`trend`=`Up` if c30>1.1*c30_prior, `Down` if c30<0.9*c30_prior, else `Flat`. Sanity-check new credits
against the prior snapshot (never write inflated multiples).

**Gong two-pass** (`SALES.RAVEN.ALL_ENGAGEMENTS_PREPED_VIEW`). Pass 1:
```sql
SELECT ACTIVITY_ID, ACTIVITY_DATE, SALESFORCE_ACCOUNT_ID, CRM_ACCOUNT_NAME, SUBJECT, SCHEDULED_DURATION_MINUTES
FROM SALES.RAVEN.ALL_ENGAGEMENTS_PREPED_VIEW
WHERE TYPE='MEETING' AND RAW_CONTENT IS NOT NULL
  AND (LOWER(PARTICIPANT_NAMES) LIKE '%<term1>%' OR LOWER(PARTICIPANT_NAMES) LIKE '%<term2>%')
  AND ACTIVITY_DATE >= DATEADD(day,-<lookback_days>,CURRENT_DATE()) AND SALESFORCE_ACCOUNT_ID IN (<ids>)
QUALIFY ROW_NUMBER() OVER (PARTITION BY SALESFORCE_ACCOUNT_ID, ACTIVITY_ID ORDER BY LENGTH(RAW_CONTENT) DESC)=1
ORDER BY ACTIVITY_DATE DESC;
```
`<lookback_days>`: 365 for accounts being onboarded, 30 for every other account (refresh.md REFRESH step 1, `scripts/diff_sources.py` picks per account).
Never check a calendar.
Pass 2 (new ids): `IS_RECAP, IS_PAIN_POINTS, IS_NEXT_STEPS, PARTICIPANT_NAMES`, plus `RAW_CONTENT` once per
missing/changed transcript version for deep enrichment.
Gotchas: `IS_NEXT_STEPS` is `[{owner,task,due_date}]` or owner-prefixed strings; owners can be rooms/devices
or `Unknown Representative`; strip `UNSPECIFIED`; duplicate rows differ only in PARTICIPANT_NAMES order (use
the QUALIFY); `IS_PAIN_POINTS` is often ```json-fenced; transcripts lag ~2 weeks.

**Kickoff metadata query (Gong-backed accounts):** use the same owner match terms and approved account IDs,
but do not require `RAW_CONTENT IS NOT NULL`; return `ACTIVITY_ID`, `ACTIVITY_DATE`, `SALESFORCE_ACCOUNT_ID`,
`CRM_ACCOUNT_NAME`, `SUBJECT`, and `PARTICIPANT_NAMES`, then choose the earliest confirmed matching meeting date.
This metadata-only lookup may search the full available history for the approved account so an old first meeting is
not mistaken for a recent kickoff. If the source does not retain enough history, record that limitation and leave
the date unknown rather than substituting a later meeting.


**Deployments / edition:**
```sql
SELECT SALESFORCE_ACCOUNT_ID, SNOWFLAKE_DEPLOYMENT, SNOWFLAKE_ACCOUNT_NAME AS LOCATOR, SNOWFLAKE_ACCOUNT_ID AS DEPLOY_ID
FROM finance.customer.salesforce_snowflake_mapping WHERE SALESFORCE_ACCOUNT_ID IN (<ids>);

-- edition (the mapping table has no edition column; this table has future-dated rows)
-- highest edition by rank, NOT MAX(text): MAX picks 'Standard' over 'Business Critical' alphabetically
SELECT SALESFORCE_ACCOUNT_ID,
       MAX_BY(SERVICE_LEVEL, DECODE(SERVICE_LEVEL,'Virtual Private Snowflake',4,'Business Critical',3,'Enterprise',2,'Standard',1,0)) AS snowflake_edition
FROM SNOW_CERTIFIED.SNOWFLAKE_ACCOUNT_DEPLOYMENT.FCT_DAILY_SNOWFLAKE_ACCOUNT_DEPLOYMENT_REVENUE
WHERE SALESFORCE_ACCOUNT_ID IN (<ids>) AND DATE_AT BETWEEN DATEADD(day,-30,CURRENT_DATE()) AND CURRENT_DATE()
GROUP BY 1;
```
Financial columns (Cap1/ACV) are masked for SALES_ENGINEER.

## Upsert conventions + gotchas
- Dollar-quote long text (`$$...$$`); VARIANT via `PARSE_JSON`. Markdown renders via `st.markdown`.
- `AT_CUSTOMER_JOURNEY_STEP` and `AT_PIPELINE_LAYER` timestamp column is `UPDATED_AT`; ARCHITECTURE,
  DATA_SOURCE, USE_CASE, CONTACT use `LAST_UPDATED_AT`.
- `AT_DATA_SOURCE` key is (tracker_owner, account_id, source_name). Inspect existing names before inserting variants.
- Numeric ids (DECISION_ID, KEY_DATE_ID, HISTORY_ID): `ABS(HASH('<OWNER>|<acct>|<natural text>'))`.
- Never `&` in files run with `snow sql -f`. Multi-line `$$` MERGEs: inline, one per call, check row counts.
- **Preferred write path:** use the bundled `scripts/apply_projections.py` (tracker tabs), `scripts/write_ledger.py`
  (ledger) and `scripts/save_snapshot.py` (insights) instead of hand-written statements; they batch in one session,
  use CURRENT_USER(), escape literals (including `&`) and read every target back. Hand-written SQL is only for
  surfaces the scripts do not cover (AT_PIPELINE_LAYER, AT_MEETING_KEY_DATE, WAF). Stage changes always use the `stage` op
  (AT_ACCOUNT stage fields + AT_STAGE_HISTORY, forward-only).
- Architecture DOT: Graphviz `rankdir=LR`; planned nodes `fillcolor="#FADBD8", color="#C0392B", style="rounded,filled,dashed"`.

- **Ledger uniqueness:** AT_TRANSCRIPT_EXTRACTION has one row per (tracker_owner, meeting_id,
  source_fingerprint, extraction_version). Always MERGE on that key (never INSERT); a retry updates the same row.
  Before applying, collapse existing duplicates keeping the best status (applied > extracted > failed, then newest EXTRACTED_AT):
  `DELETE FROM ...AT_TRANSCRIPT_EXTRACTION t USING (SELECT tracker_owner, meeting_id, source_fingerprint,
  extraction_version, account_id, extracted_at, ROW_NUMBER() OVER (PARTITION BY tracker_owner, meeting_id, source_fingerprint,
  extraction_version ORDER BY DECODE(status,'applied',1,'extracted',2,3), extracted_at DESC) rn FROM
  ...AT_TRANSCRIPT_EXTRACTION WHERE tracker_owner='<OWNER>') d WHERE d.rn>1 AND t.tracker_owner=d.tracker_owner
  AND t.meeting_id=d.meeting_id AND t.source_fingerprint=d.source_fingerprint
  AND t.extraction_version=d.extraction_version AND t.account_id=d.account_id AND t.extracted_at IS NOT DISTINCT FROM d.extracted_at;`
  Run it only when a `GROUP BY` key `HAVING COUNT(*)>1` check finds groups whose rows differ in account_id or
  EXTRACTED_AT (otherwise the keeper would also match); report fully identical duplicates instead of deleting.
- **SQL portability:** `ILIKE ANY (...)` is not supported in every context; use `(c ILIKE 'a' OR c ILIKE 'b')`.
  Avoid correlated scalar subqueries in SELECT/WHERE (often "unsupported subquery type"); use a JOIN, a CTE with
  GROUP BY, or `UNION ALL` of independent counts.

## Shell execution rules (WAF loop, staging, batches)
- Write multi-account loops to a **bash** script file and run `bash file.sh`; zsh does not word-split unquoted
  variables, so `for x in $LIST` silently runs once.
- Inside `while read` loops, run every `snow sql ...` with `< /dev/null`, otherwise `snow` consumes the loop's
  stdin and later accounts are skipped.
- The WAF `CALL pst.svcs.sp_set_account_context` and its telemetry SELECT must run in ONE `snow sql` invocation
  (same session), e.g. `snow sql -q "CALL ...; SELECT ..." < /dev/null`.
- Never put emoji or non-ASCII text in shell heredocs (they corrupt). Generate such files from Python using
  `\u` escapes, or stage JSON and load via `TMP_AT_JSON_FF`.
- Delete scratch files and `@~/` staged files at the end of the run.

## JSON schemas
**meeting_gong_v1:** `{"schema":"meeting_gong_v1","duration_min":29,"attendees":{"snowflake":[...],"customer":[...]},"summary":"one paragraph (IS_RECAP)","topics":["Label: description (IS_PAIN_POINTS)"],"my_next_steps":[{"text":"...","done":false,"action_id":"<AT_NEXT_STEP.step_id>"}]}`
— `my_next_steps` holds the **owner's own** actions only. **waf_rich_v1:** see refresh.md "WAF assessment mode".

## Reference: journey framework (seed all 24 as 'Not Started')
| phase_order | phase | step_order: step |
|---|---|---|
| 1 | Introduction and Kickoff | 1 Intro Call; 2 Kickoff Call (activation-led) |
| 2 | Phase 1 READY: Security and Account Setup | 3 Cortex Code (CoCo); 4 SSO and MFA; 5 SCIM; 6 Network policy; 7 Private connectivity; 8 RBAC design; 9 Resource monitors and cost optimization |
| 3 | Phase 2 RUN: Ingestion and Transformation | 10 Ingestion patterns; 11 Pipeline pattern selection; 12 Data architecture design; 13 BI tool integration and validation |
| 4 | Phase 3 REFINE: Advanced Use Cases and Go-Live | 14 Cost optimisation; 15 Warehouse performance tuning; 16 Security review; 17 Advanced capabilities; 18 Production readiness validation; 19 Explore additional use cases and expansion; 20 Final performance, security and cost review |
| 5 | Handoff and Roll-off | 21 Notify account team; 22 Prepare handoff docs; 23 Account team joins final call; 24 Update Salesforce final status |
Copy exact phase/step labels and descriptions from an existing owner's rows if present:
`SELECT DISTINCT phase, phase_order, step, step_order, description FROM TEMP.CSHEATS_SALES_MONITORING.AT_CUSTOMER_JOURNEY_STEP ORDER BY step_order;`

## Engagement clock
Sidebar buckets: Pre-kickoff / Days 0-30 / 30-60 / 60-90 / Days 90+ Active Engagement, and Post Activation only when the owner
ticked Handed over; anchored on the resolved
`kickoff_date`. The buckets are display only: journey, architecture, roadmap, pipeline and stage keep refreshing
for the **365-day refresh window** when `COALESCE(kickoff_date, reset_date)` is set and under 365 days old (`reset_date` = the owner reset the engagement to Pre Activation in the app; the skill never writes it).
Kickoff comes from the date the owner typed in the app, else the earliest past Gong meeting the owner attended (`scripts/onboard.py prepare`). If no
date can be evidenced, leave kickoff_date NULL and keep
progress eligibility unknown rather than substituting `MIN(meeting_date)`. (The app's display clock alone
falls back to the first meeting; report every NULL kickoff in the digest so the owner can set it.)
