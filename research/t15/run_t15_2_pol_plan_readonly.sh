#!/usr/bin/env bash
# No sports API, no private writes, no P0/R13 stop.
set -euo pipefail
umask 077
repo=karolbarankiewicz1984-ui/kb-score-3
ref=${1:?exact T15.2A commit}
[[ "$ref" =~ ^[0-9a-f]{40}$ ]]
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
fetch() {
  local revision=$1 expected=$2 remote=$3 dest=$4
  gh api "repos/$repo/contents/$remote?ref=$revision" --jq .content | base64 -d > "$dest"
  test "$(git hash-object "$dest")" = "$expected"
}
fetch "$ref" e7cf30db4221f5a95d643b3e51936b015c4f0b0e research/t15/kb3_t15_2_pol_referee_plan.py kb3_t15_2_pol_referee_plan.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd b63970f7626788644be5b767d011fabd8c368684 scripts/kb3_soccer_data_schema.py kb3_soccer_data_schema.py
fetch 5782b517a38cfa94659a50b2d6f446da31709139 ddb820a92d32ff360c1af5d0c89728c68464dd24 research/t15/kb3_t15_pol_context_audit.py kb3_t15_pol_context_audit.py
fetch 4774aa095e88c2923712999e68386cac1c65aa35 93e60bba0c37e12e6cf0c75b387825e9898358ee scripts/kb3_pol_r13_preflight.py kb3_pol_r13_preflight.py
PYTHONDONTWRITEBYTECODE=1 "$HOME/KB3/venv/bin/python" kb3_t15_2_pol_referee_plan.py
