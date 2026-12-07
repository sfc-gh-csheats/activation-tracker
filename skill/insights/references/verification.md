# Verification and release checklist

## Authoring checks

- Bundled copy: WORKFLOW.md and all relative reference links inside `insights/` resolve.
- Query templates are one SELECT/WITH per named marker, read-only, with no CREATE/INSERT/MERGE/UPDATE/DELETE/GRANT/USE/SET side effects.
- All placeholders documented; dates validated, literals bound or escaped, scope unique and derived from an approved source.
- Neither original skill edited; no account data or transcripts embedded in reusable files.
- Use current metadata to validate exact SQL before presenting it as verified. Record executed versus compile-only coverage separately.

## Runtime gates

1. Scope account count equals health and engagement row counts; missing data accounts remain explicit. All-account query ranking precedes display limits.
2. Health account grain is unique. Reject ambiguous summaries rather than summing capacity. Portfolio totals and deltas reconcile on the same source cohort.
3. Last observed source dates are measured; do not claim fixed refresh lag. Report incomplete products as provisional. No current partial-day data in complete-period trends.
4. Revenue and credits labelled distinctly. Product revenue is not silently added to account revenue. No double-counting SI inside agents or additive DISTINCT_SESSIONS.
5. User identity includes physical account and ID. Null usernames remain unidentified service/user rows, not invented people. Null prior credit window stays unknown unless definitions establish zero.
6. Adoption includes declines to zero and established AI; zero-to-positive means NEW IN WINDOW, not first-ever. Negative billing adjustments labelled for review. Missing weeks are unknown unless completeness establishes zero.
7. Exactly one adoption table, one health table and one engagement table. Exception-only detail is optional and not repeated in main cells.
8. Meetings counted as held require reviewed completion/recap/transcript evidence. Dedupe activity IDs; exclude OPPORTUNITY from engagement and future invites from held count. No capped candidate set presented as a complete count.
9. Later customer emails supersede stale open actions; pauses/handovers not automatically urgent. Email volume is not status.
10. No news search is run and no News section is printed (removed).
11. At most five priorities, each supported by evidence and a verified contact or clear owner-to-confirm label. No repeated action lists or generic AI pitch against explicit policy.
12. Colour always paired with text. Arrows indicate metric direction, not business judgement. Short table cells, selective bold, four metric cards, no raw HTML/CSS, no excessive symbols or duplicate charts.

## Regression scenarios and expected results

| Scenario | Expected |
|---|---|
| Eleven scope accounts; ten capacity summaries | Eleven health rows; missing summary marked unavailable; metrics state covered cohort |
| Duplicate summary rows for one account | AMBIGUOUS_SUMMARY_GRAIN, no multiplied totals |
| High z-score DROP, multiplier 0.7 | Never labelled SPIKE; no invented HIGH DROP threshold |
| Same-day active warehouse drop | Excluded from complete-period default; provisional if explicitly investigated |
| Feature 0 -> $0.01 | NEW IN WINDOW candidate, suppressed unless corroborated; never massive percentage growth |
| Feature $20 -> $0 | DECLINING included despite zero current revenue |
| Null source value / no source rows | Incomplete/unavailable or no observed usage, not blanket zero |
| Product end is Wednesday | Four full weeks end preceding Monday, not current partial week |
| User has identical name across two physical accounts | Distinct identity retained; no guessed person merge |
| CoCo sessions repeat across models | No summed distinct-session claim |
| General agents user has requests and zero Analyst/Search requests | No Analyst or Search attribution from total requests |
| Future meeting has participant list | Not counted as held or confirmed attendance |
| Meeting has TAKEAWAYS='{}' | Not confirmation |
| Six meeting candidates, five reviewed | Retrieve sixth or label verified minimum |
| Same activity repeated for use-case attribution | Count once per account/type/activity ID |
| Latest email delivers promised notes | Do not recommend sending them again |
| Explicit agreed pause with no meeting in 30d | Paused, not automatic emergency |
| AI telemetry absent on restricted customer | Respect independently evidenced policy; no automatic whitespace pitch |
| Any run | No web/Slack news search; no News section |
| Flat account has no exceptions | Short health/engagement rows still present, no padded narrative |

## Initial implementation validation

Authoring validation on 2026-10-14 (read-only):

- Inspected 404 column metadata rows across 11 named SALES.RAVEN sources; checked the selected owner-filtered tracker has 11 distinct accounts and the dimension is unique for those accounts.
- Executed health (11 rows; 10 summaries, one explicit missing row), revenue fallback (11 rows), user changes (27 rows, sampled identity_rows=1), freshness (31 source/account rows), category-gated warehouse queries, adoption (final corrected cutoff: 103 candidate rows), weekly AI, CoCo attribution, SI attribution and general agent attribution. The generic sales-book resolver compiled/executed but returned zero for this user; the explicitly selected tracker scope was retained.
- Recent engagement candidate query and targeted detail query compiled. Engagement inventory executed and retained all 11 accounts; confirmed-held counts still require content review, by design.
- Final agent template compiled after removing ambiguous replicated credit values. CoCo retrieval was changed to return all physical identities before verified-email contact ranking, avoiding three slots being consumed by the same person.
- Six SQL edge-case assertions passed: zero-to-small, decline-to-zero, negative adjustment, exact doubling, stable signal and ISO Monday boundary.
- Corrected product cutoff to 2026-10-12 exclusive after observing product dates through 2026-10-11. No guaranteed ingestion watermark was available; completeness remains provisional.
- Reviewed all five file paths, reference links, frontmatter and visual/nonduplication contract; SKILL.md is under 500 lines. Source skills were not edited.

Limitations: this was query/template validation, not a fresh full briefing run. All meeting-content classification, final rendered report and historical user-credit business-definition verification were not rerun end-to-end. The remaining scenario checklist is an acceptance specification, not a claim that every scenario was executed. A first full run must perform these runtime checks before presenting customer conclusions.

## Fast-path suitability

The parameterized SQL retrieval is a future fast-path candidate. The full skill is not a deterministic compile candidate: meeting completion, evidence reconciliation and priorities require open-ended multi-source reasoning. Do not add an executor/automation until separately requested.
