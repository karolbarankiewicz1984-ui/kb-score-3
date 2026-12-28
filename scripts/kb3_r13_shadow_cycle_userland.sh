#!/usr/bin/env bash
# Run one owner-local cycle, or an explicitly started foreground hourly loop.
set -euo pipefail
umask 077
private="$HOME/KB3/private"
state="$private/r13-shadow-v1"
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
py="$private/laliga-venv-128/bin/python"
[[ -x "$py" && -f "$state/protocol.json" ]]
one() {
  local -a files
  mapfile -t files < <(find "$@" -type f)
  if [[ ${#files[@]} != 1 ]]; then
    echo "R13_CYCLE_INPUT_NOT_UNIQUE" >&2
    return 1
  fi
  printf '%s\n' "${files[0]}"
}
inputs=$(one "$private" -path '*/r13-protocol.*/r13-protocol-inputs.json')
pre=$(one "$private" -path '*/r13-review.*/r13-report.json')
reuse=$(one "$private" -path '*/r13-reuse.*/r13-reuse.json')
result=$(one "$private" -path '*/r13-result.*/report.json')
archive=$(one "$private" -path '*/r13-verified.*/receipt.zip')
cohort=$(one "$HOME/KB3" -name PRIVATE_COHORT.json)
receipt=$(one "$HOME/KB3" -name COHORT_REPORT.json)
cd "$root"
run() {
  "$py" -m scripts.kb3_r13_shadow_cycle \
    --inputs "$inputs" --config "$private/A89_P0_CONFIG.json" \
    --state "$state" --preflight "$pre" --reuse "$reuse" \
    --received "$result" --archive "$archive" \
    --a7-cohort "$cohort" --a7-receipt "$receipt" \
    --refresh-existing --publish-next
}
case "${1:-once}" in
  once) run ;;
  loop)
    while :; do
      run
      printf 'R13_NEXT_CYCLE_IN_3600_SECONDS (Ctrl+C to stop)\n'
      sleep 3600
    done ;;
  *) printf 'Use once or loop\n' >&2; exit 2 ;;
esac
