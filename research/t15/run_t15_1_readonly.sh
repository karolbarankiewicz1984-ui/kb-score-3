#!/usr/bin/env bash
# Existing pinned artifact only; no sports provider, no process restart.
set -euo pipefail
umask 077
repo=karolbarankiewicz1984-ui/kb-score-3
ref=${1:?exact T15.1 commit}
[[ "$ref" =~ ^[0-9a-f]{40}$ ]]
base=cdf78b60d41dc0536f0d23f801fdf0d30028cc6f
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
mkdir -p src research/t15 archive
fetch() {
  local revision=$1 expected=$2 remote=$3 dest=$4
  gh api "repos/$repo/contents/$remote?ref=$revision" --jq .content | base64 -d > "$dest"
  test "$(git hash-object "$dest")" = "$expected"
}
fetch "$ref" 13105f038f6189d02ab6a19ef50fef7a648d7fdb research/t15/kb3_t15_1_referee_inventory.py research/t15/kb3_t15_1_referee_inventory.py
fetch "$base" 8f3653b901907e05c510ad185e24b11c910a55b3 src/kb3_pitch_uefa_evidence.py src/kb3_pitch_uefa_evidence.py
fetch "$base" 44ed0870a4e2ce2996e457e4473c0d0bd540cd08 src/kb3_pit_ledger.py src/kb3_pit_ledger.py
prefix=data/pit_sidecar/historical_multistat/2026-12-23/run-51302408074-1-b1
fetch "$base" f977002428b182a9fe8a64b787acd370a74d9fd2 "$prefix/HISTORICAL_BACKFILL_REPORT.json" archive/HISTORICAL_BACKFILL_REPORT.json
fetch "$base" 109890fa181dbedfb2b809095d4531f62ce79f4d "$prefix/HISTORICAL_SOURCE.enc" archive/HISTORICAL_SOURCE.enc
fetch "$base" a9f0165f7c99a756244faee989b9479ed0cef177 "$prefix/HISTORICAL_SOURCE.manifest.json" archive/HISTORICAL_SOURCE.manifest.json
py=
for candidate in "$HOME/KB3/venv/bin/python" "$HOME/KB3/private/laliga-venv-128/bin/python"; do
  if [[ -x "$candidate" ]] && "$candidate" -c 'import cryptography,hashlib;assert hasattr(hashlib,"file_digest")' >/dev/null 2>&1; then
    py=$candidate
    break
  fi
done
[[ -n "$py" ]] || { echo T15_1_LOCAL_PYTHON_CRYPTOGRAPHY_MISSING; exit 1; }
PYTHONDONTWRITEBYTECODE=1 "$py" -m research.t15.kb3_t15_1_referee_inventory --archive-dir "$d/archive"
