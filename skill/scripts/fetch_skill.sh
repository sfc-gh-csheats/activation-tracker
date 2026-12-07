#!/bin/bash
# Rebuild the skill folder from the shared stage (GET flattens folders, so one GET per folder).
#   Cloud pre-run hook:  bash /tmp/fetch_skill.sh                      (-> /tmp/at-skill/..., connection "default")
#   Laptop install:      bash /tmp/fetch_skill.sh <target_dir> <snow connection>
#                        e.g. bash /tmp/fetch_skill.sh ~/.snowflake/cortex/skills/activation-tracker-team-v2 my_snowhouse
# Downloads into a temp folder first; the existing install is only replaced when the download is complete.
S=${1:-/tmp/at-skill/activation-tracker-team-v2}
C=${2:-default}
P=@TEMP.CSHEATS_SALES_MONITORING.AT_SKILL_STAGE/activation-tracker-team-v2
case "$S" in *" "*) echo "target path must not contain spaces" >&2; exit 2;; esac
case "$S" in */activation-tracker-team-v2) ;; *) echo "target must end in /activation-tracker-team-v2" >&2; exit 2;; esac
W=$(mktemp -d)/activation-tracker-team-v2
mkdir -p "$W/scripts" "$W/insights/queries" "$W/insights/references"
snow sql -c "$C" -q "USE ROLE SALES_ENGINEER;
GET $P/ file://$W/ PATTERN='.*/activation-tracker-team-v2/[^/]+';
GET $P/scripts/ file://$W/scripts/ PATTERN='.*/scripts/[^/]+';
GET $P/insights/ file://$W/insights/ PATTERN='.*/insights/[^/]+';
GET $P/insights/queries/ file://$W/insights/queries/;
GET $P/insights/references/ file://$W/insights/references/" > /tmp/at-skill-get.log 2>&1
RC=$?
MISSING=""
for f in SKILL.md refresh.md onboard.md reference.md READER.md email_validation.py synthesis_validation.py \
         scripts/at_common.py scripts/refresh_prep.py scripts/live_cache.py insights/WORKFLOW.md insights/queries/scan.sql \
         insights/references/team-integration.md insights/references/report-layout.md; do
  test -f "$W/$f" || MISSING="$MISSING $f"
done
if [ "$RC" -ne 0 ] || [ -n "$MISSING" ]; then
  echo "Missing:$MISSING" >&2
  echo "Download failed; existing install left unchanged. Log:" >&2; tail -20 /tmp/at-skill-get.log >&2; exit 1
fi
rm -rf "$S" && mkdir -p "$(dirname "$S")" && mv "$W" "$S" && echo "Installed the v2 tracker skill in $S"
