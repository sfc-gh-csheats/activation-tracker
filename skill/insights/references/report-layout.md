# Report layout and visual contract

## Display order

# Daily Account Insights — [date]
*Scope: [source, owner, count] · Consumption: [cutoff or source snapshot] · Products: [cutoff] · Engagement: [timestamp/timezone]*

1. **Portfolio pulse:** four native metric cards, or compact bold metrics if unavailable.
2. **Account health:** the main table, every account once.
3. **Product adoption & AI/ML:** exactly one combined table, grouped by account.
4. **Meetings & engagement:** exactly one concise table, every account once.
5. **Priority actions:** at most five numbered items, the ONLY recommendation list.
6. Short source/coverage note.

No narrative account scans, largest-account deep dive, MTD comparison by default, separate feature-growth/new-feature/AI weekly tables, biographies, calendar agenda or repeated charts.

## Colour and typography

Use semantic colours in native metric cards if supported: red #C0392B attention, amber #B7791F watch, green #238636 healthy, blue #1F6FEB informational, neutral default for paused/unavailable. Never rely solely on colour. Chat Markdown does not guarantee custom text colour or cell backgrounds; do not embed HTML/CSS to force them.

Use **Attention**, **Watch**, **Healthy**, **New**, **Paused**, **Unavailable** as bold status labels. In chat, always prefix them with the coloured markers 🔴 Attention, 🟠 Watch, 🟢 Healthy, 🔵 New, ⚪ Paused, ⚪ Unavailable (marker + bold word, including in table cells). Never use Streamlit `:red[]`-style markup in chat; it renders as literal text. Neutral Paused and Unavailable are separate meanings. Engagement status **Low touch** (no confirmed meeting in 30 days) uses 🟠, like Watch; never label an engagement gap as Watch. Use **↑**, **↓**, **→** for numeric direction, always accompanied by the amount/percentage. A spend increase can be a risk; a spend decrease can be an optimization. Do not colour direction green/red without assessing context.

Bold account names, material deltas and key blockers sparingly. Use uppercase short labels **NEW**, **2x+ GROWTH**, **ACTIVE**, **RESOLVED** within signal cells. One legend, short headers, section dividers and whitespace; avoid decorative symbols. Align numeric cells right. Format consumption $ as $1,234 (whole dollars at $100+) / $12.40 (cents under $100), always with thousands commas, percent 12.3%. All money is USD: say so once in the scope line or legend, never append USD to values. Prefer $ over credits in every table. When a change has no positive baseline, show only the arrow and $ delta (e.g. ↑ $3.32) with no explanatory text; show < $0.01 rather than falsely rounding nonzero usage to zero. All mock examples must be labelled illustrative, not live evidence.

## Four metric cards

- Accounts covered: numerator/denominator if any source missing; do not silently drop accounts.
- 30d consumption: same-source covered total; show missing count.
- Portfolio change: sum delta / sum prior, not mean of account percentages. Null/zero denominator -> N/A.
- Accounts needing attention: count distinct health Attention accounts after documented criteria/context review. Do not count anomaly windows or sum separate risk counts with overlap.

## Account health

| Account / status | 30d consumption | vs prior 30d | Consumed / base renewal ACV | % of ACV consumed | Contract ends · forecast at end | Warehouse / user signal |
|---|---:|---:|---:|---:|---|---|

Every account appears, attention-first then alphabetical. Consumed cell: `$17,420 of $60,000` from health.values contract_consumed/contract_value. Contract cell: end date plus forecast (Overage $X from <date> / Underuse $X) from forecast_overage/overage_date, or — when no contract. Short evidence-led cells, no paragraphs or recommended actions. No material change is a finding; missing data is not that finding.

Display the strongest operational signal (identifier, magnitude, active/resolved). If more than one material exception needs detail, reference an exception table rather than repeating the full finding:

| Account | Type / identifier | Magnitude | State / confidence |
|---|---|---:|---|

At most three warehouse and three user changes per account under equal rules, with additional count disclosed. Omit this table if unnecessary. Do not label missing user names as a person or invent who owns service accounts.

## Unified adoption

| Account | Product / feature | 30d usage | Change signal | Verified users / attribution |
|---|---|---:|---|---|

Include established AI adoption and meaningful changes across other products. Every account has visible coverage, including a single No observed AI / No material product change / Unavailable row when appropriate. No obligation to list every unused product. One row per exact account/product-feature grain; if grain differs by use case, preserve that qualifier.

Change cell: label plus baseline -> current and percentage/multiple when valid. NEW means new in the 14-day comparison window, not first-ever. Add complete-week context only when it explains a sustained shift or one-off burst. Keep units/date legend near the table. Do not list four numbers on every row.

Default minor-movement filter: <$5 absolute delta without corroboration is suppressed from headline non-AI signals. Keep small verified experiments and established AI footprint if decision-relevant; call them Early exploration, not major adoption. Sum/count minor signals in one sentence rather than dozens of rows. No portfolio top-N truncation; if a large book exceeds chat limits, paginate by account and disclose remaining pages.

Attribution: top 2–3 directly observed users for the feature/window. Otherwise Attribution unavailable; optionally a verified contact to validate, explicitly distinguished from usage attribution. A user's email is not invented from an account username.

## Engagement

| Account | Last confirmed meeting / call | Meetings/calls · emails, 30d | One-sentence recap | Status |
|---|---|---|---|---|

Held counts require reviewed evidence, not merely expired invites. Label unreviewed content-bearing counts as candidates or confirmed minimums. Distinguish account-team engagement from engagement involving the running user; do not claim they attended based on invite participants. Use relevant recap/blocker only. Status: Active / Low touch (no confirmed meeting in 30d and no agreed pause) / Agreed pause / Handover / Coverage unavailable. Do not turn an agreed pause into an engagement emergency.

## News

Removed (no news search, no News section).

## Priorities

1. **[Account] — [action verb and recommendation].** Why now: [brief evidence]. **Contact:** [verified person or owner to confirm].

Up to five. Rank urgent risk before growth opportunities while respecting customer goals. Do not fill a quota. Avoid repeating full metrics; cite only what justifies action. No identical recommendations elsewhere in the report.

## Footer

Name exact relied-on source FQNs compactly, state observed cutoffs, incomplete sources and SALES.RAVEN row-access limitations. Sparse dated records do not prove refresh lag.
