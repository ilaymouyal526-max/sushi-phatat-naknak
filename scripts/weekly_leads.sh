#!/usr/bin/env bash
# Weekly lead run: no questions, free (OpenStreetMap + website checks), no AI tokens or credits.
# Picks the next city + business type from rotation.json and writes the usual files to ./leads
# (or $LEAD_AGENT_HOME). See lead_agent/README.md, "Weekly run".
#
#   scripts/weekly_leads.sh            # run this week's search
#   scripts/weekly_leads.sh --dry-run  # only show what is next
#
# cron example (Sunday 08:00):
#   0 8 * * 0  cd /path/to/sushi-phatat-naknak && scripts/weekly_leads.sh >> leads/weekly.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -m lead_agent weekly "$@"
