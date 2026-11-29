#!/usr/bin/env bash
# Daily new-business leads: only businesses no earlier run delivered, one CSV per day.
#
#   CITIES=chicago,nyc TYPES="restaurant,salon" ENRICH=1 ./daily-leads.sh
#
# Settings (environment variables):
#   CITIES   licence feeds, comma-separated (scrape-any --licenses list)   default: chicago
#   TYPES    business-type keywords, comma-separated (empty = all)        default: empty
#   SINCE    look-back window; overlap is safe because of --new-only      default: 3d
#   ENRICH   1 = check each new business on Google Maps (lead_status)     default: 0
#   OUT      folder for the CSVs and run reports                          default: ~/leads
set -uo pipefail

CITIES="${CITIES:-chicago}"
TYPES="${TYPES:-}"
SINCE="${SINCE:-3d}"
ENRICH="${ENRICH:-0}"
OUT="${OUT:-$HOME/leads}"
BIN="${SCRAPE_ANY:-$(command -v scrape-any || echo "$HOME/.local/bin/scrape-any")}"

mkdir -p "$OUT"
day="$(date +%F)"
csv="$OUT/new-$day.csv"              # one file per day; later runs that day append to it
run="$(mktemp "$OUT/.run-XXXXXX")"
trap 'rm -f "$run"' EXIT
args=(--licenses "$CITIES" --since "$SINCE" --new-only -F csv -o "$run" --report "$OUT/report-$day-$(date +%H%M).json" -q)
IFS=',' read -r -a types <<< "$TYPES"
for t in "${types[@]}"; do [ -n "$t" ] && args+=(--license-type "$t"); done
[ "$ENRICH" = "1" ] && args+=(--licenses-enrich)

"$BIN" "${args[@]}"
status=$?

rows=$(( $(wc -l < "$run" 2>/dev/null || echo 1) - 1 ))
if [ "$rows" -le 0 ]; then
  echo "$(date '+%F %T') no new businesses"
elif [ -s "$csv" ]; then
  tail -n +2 "$run" >> "$csv"        # same day, second run: keep the header once
  echo "$(date '+%F %T') $rows new business(es) appended -> $csv"
else
  mv "$run" "$csv"
  echo "$(date '+%F %T') $rows new business(es) -> $csv"
fi
exit "$status"
