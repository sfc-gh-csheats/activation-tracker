# Reader brief (for transcript/email reader subagents)

Give a reader subagent THIS file plus its work items from `scripts/diff_sources.py`. It is the only required reading
for a reader; open [transcript-enrichment.md](transcript-enrichment.md) / [email-enrichment.md](email-enrichment.md)
only for an edge case not covered here (oversize email, conflicting quoted history, legacy catch-up).
Readers are READ-ONLY: they write files, never tracker tables. The main session applies everything.

## Inputs you are given
- Connection name (`-c`), owner = `CURRENT_USER()` (display name from `account_state.py` is not needed; the owner's
  display name is passed in the prompt), scratch folder, and per item: `state` (NEW/CHANGED/RETRY/GROWN),
  `account_id`, `activity_id`, `meeting_id` (calls: reuse exactly as given), `in_window`, `fp`, `len`,
  `prior_fingerprint` (GROWN/CHANGED only).

## Steps (one reader owns one or more sources; all categories in one pass)
1. `python3 scripts/account_state.py -c <conn> --account <id> -o <scratch>/state_<acct>.json` once per account.
   Reuse `fact_ids` (same fact again -> same id), existing `use_case_id`s, `step_id`s and contact names.
2. Read the source: `python3 scripts/read_source.py -c <conn> --account <id> --activity <activity_id>`.
   Long sources print truncated: page with `--start N --end M` (3000-char windows) until the footer coverage equals
   `len`. GROWN email: run `--map` first and read only messages newer than the prior synthesis
   (`partial_read='new_messages'`, `prior_fingerprint`, chunks 1..cut-1, limitation containing "grown thread").
   Calls also need `IS_RECAP, IS_PAIN_POINTS, IS_NEXT_STEPS, PARTICIPANT_NAMES, SCHEDULED_DURATION_MINUTES` from
   `SALES.RAVEN.ALL_ENGAGEMENTS_PREPED_VIEW` (never select RAW_CONTENT in SQL output).
3. Build ONE `activation_transcript_v2` synthesis per source and validate it:
   `python3 -c "import sys;sys.path.insert(0,'<skill>');import json;from synthesis_validation import validate_synthesis as v;v(json.load(open('f.json'))['k'])"`
   (emails: `from email_validation import validate_email_synthesis` with `require_applied=False`).
4. Write `<scratch>/synth_<key>.json` = `{"<key>": synthesis}` and `<scratch>/plan_<key>.json` = `{"ops":[...]}`, then
   `python3 scripts/apply_projections.py -c <conn> --dry-run <plan>` (dry run only) and return a short summary.

## Rules that matter most
- Out-of-window account (`in_window=false`): ops limited to `meeting`, `next_step`, `activity` (emails: `next_step`,
  `activity`). Keep every other fact in the synthesis only.
- Owner actions: `owner_name` = owner display name exactly; others' actions are context (recorded, never in
  `my_next_steps`). Speaker evidence decides the owner; an ambiguous "we" does not.
- `priority` is an integer 1/2/3 (the script also accepts high/medium/low). `step_id` = `<OWNER>|<acct>|<slug>`
  unless reusing an existing id. Never reopen done/cancelled actions. Done needs delivery evidence.
- Stage change: `{"op":"stage","account_id","stage","entered_date"}` with the exact vocabulary
  (`Kickoff, Foundations, Use-Case Build, Go-Live, Adoption/Expansion`); never set `stage_status` (the v2 app does not show it).
- There is no `note` op (the v2 app has no notes surface): put roadmap facts in the use case `handover`.
- Use cases: set `go_live_date` on the `use_case` op when a go-live date is evidenced (the app's journey checks need it).
- Never plan ops on meetings whose id starts `manual:` (added by a person in the app).
  Only on explicit evidence (e.g. formal handover); never speculative.
- Email-justified ops carry `"sources": ["email:<activity_id>"]` so receipts can be filled automatically.
- Routine emails have NO facts or actions (all category lists empty). action_only = commitments only.
  substantive/mixed need evidenced domain facts.
- Excerpts <= 600 chars, email recap <= 1200 chars; never store RAW_CONTENT or long transcript text.
- Journey: `decision` = one current-state sentence; `evidence` lines `(Evidence: YYYY-MM-DD) ...`; one owner, one
  remaining. Done only on implementation evidence. Data source status vocabulary:
  `Live | In Progress | Planned | Discussed | Discovered | Abandoned`.

## Worked example: call synthesis (trimmed; every list key must exist, use [] when empty)
```json
{"edge_1008": {"schema": "activation_transcript_v2",
  "source": {"account_id": "001VI00000iUt49YAC", "meeting_id": "d195...ec0f", "activity_id": "d195...ec0f",
    "meeting_date": "2026-10-08", "fingerprint": "341c1637...", "length": 17331, "chars_read": 17331,
    "chunks": [{"start": 1, "length": 3000}, {"start": 3001, "length": 3000}, {"start": 6001, "length": 11331}]},
  "commitments": [{"id": "edge-de-skills-2026-10-08", "text": "Anthony will send the data engineering skills.",
    "kind": "explicit", "owner_name": "Anthony Schneider", "owner_party": "snowflake", "due_date": null,
    "timing_text": "after the call", "action_kind": "send_information", "status": "open", "explicit_promise": true,
    "evidence": [{"meeting_id": "d195...ec0f", "date": "2026-10-08", "excerpt": "I'll send those skills over after this.", "speaker": "Anthony"}]}],
  "opportunities": [], "timelines": [], "journey_updates": [], "data_sources": [], "architecture_changes": [],
  "risks": [], "open_questions": [], "stakeholders": [], "account_updates": []}}
```
Opportunity facts additionally need `title, short_description, delivery_state, origin, validation_state,
first_identified_on, last_evidence_on, proposed_by, confidence, confidence_rationale, handover{...}` (handover
sections: business_context, outcomes, scope, data_sources, architecture, stakeholders, decisions, timelines,
dependencies, risks, actions, open_questions, next_steps; each a list of evidenced facts). Inferred ideas stay
`future_opportunity`/`unvalidated` with a `next_steps` validation fact.

## Worked example: email source block
```json
"source": {"source_type": "gong_email", "account_id": "001Do000008OfFPIA0", "activity_id": "1a142e2fb1b4d00f",
  "meeting_id": "email:1a142e2fb1b4d00f", "meeting_date": "2026-10-18", "fingerprint": "3f2571eb...",
  "length": 17055, "chars_read": 17055, "chunks": [{"start": 1, "length": 17055}],
  "email": {"subject": "Gordon- Snowflake Signed Order form", "sender": "Mark Friesen <mark.friesen@snowflake.com>",
    "direction": "snowflake_colleague", "sent_at": "2026-10-18T22:14:00+00:00", "recap": "<=1200 chars, body-grounded",
    "policy_version": "gong_email_v1", "classification": "substantive", "reason": "why this class",
    "limitations": [], "reviewed_categories": ["opportunities","timelines","commitments","journey_updates",
      "data_sources","architecture_changes","risks","open_questions","stakeholders","account_updates"]}}
```
Do NOT write `projection_review`; `apply_projections.py --syntheses` fills it after the real apply.
`direction`: `sent_by_owner` when the newest From: address is the owner's email, `snowflake_colleague` for other
@snowflake.com authors, `customer_or_partner` for confirmed external authors, else `unknown`.

## Worked example: plan ops
```json
{"ops": [
 {"op": "meeting", "account_id": "A", "meeting_id": "<as given>", "meeting_date": "2026-10-08", "title": "...",
  "duration_minutes": 30, "notes_rich": {"schema": "meeting_gong_v1", "duration_min": 30,
   "attendees": {"snowflake": ["<owner display name>"], "customer": ["<customer name>"]}, "summary": "one paragraph",
   "topics": ["Label: description"], "my_next_steps": [{"text": "...", "done": false, "action_id": "<step_id>"}]}},
 {"op": "next_step", "account_id": "A", "step_id": "<OWNER>|A|slug", "recommendation": "...", "rationale": "...",
  "status": "open", "action_kind": "follow_up", "owner_name": "<owner display name>", "owner_party": "snowflake",
  "source_meeting_id": "<meeting_id>", "due_date": "2026-10-23", "timing_text": "this week", "priority": 2,
  "promises_content": false, "evidence": [{"meeting_id": "...", "date": "2026-10-08", "excerpt": "..."}]},
 {"op": "stage", "account_id": "A", "stage": "Adoption/Expansion", "entered_date": "2026-10-08"},
 {"op": "activity", "account_id": "A", "date": "2026-10-08"}]}
```
Other ops (use_case, journey, journey_note, data_source, contact, arch_decision, architecture): see the docstring of
`scripts/apply_projections.py`.

## Return to the main session (short)
Files written, 3-5 bullet summary, ops by type, new owner SEND NOTES promises (topic, timing), stage suggestion,
whether data sources/pipeline changed (architecture redraw yes/no), kickoff-date evidence if the account has none.
