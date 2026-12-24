#!/usr/bin/env bash
# Explicit owner run. A single pinned, five-attempt approval, no retry.
set -euo pipefail
umask 077
repo=karolbarankiewicz1984-ui/kb-score-3
ref=${1:?exact T15.2A execution commit required}
[[ "$ref" =~ ^[0-9a-f]{40}$ ]]
shift
if (( $# > 1 )); then exit 2; fi
if (( $# == 1 )) && [[ "$1" != "--audit" ]]; then exit 2; fi
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
mkdir scripts
fetch() {
  local revision=$1 expected=$2 remote=$3 dest=$4
  gh api "repos/$repo/contents/$remote?ref=$revision" --jq .content | base64 -d > "$dest"
  test "$(git hash-object "$dest")" = "$expected"
}
fetch "$ref" 21b74544cb03e3fbb50d6934c993158bd80d91de research/t15/kb3_t15_2_pol_referee_execute.py kb3_t15_2_pol_referee_execute.py
fetch "$ref" ea9c03ff87c5c92e808376b71b7d2c0bd026cfdc tests/test_t15_2_pol_referee_execute.py test_t15_2_pol_referee_execute.py
fetch "$ref" e7cf30db4221f5a95d643b3e51936b015c4f0b0e research/t15/kb3_t15_2_pol_referee_plan.py kb3_t15_2_pol_referee_plan.py
fetch "$ref" 49b2c62dace492dee4c9b23ae54cc8d463e8a579 tests/test_t15_2_pol_referee_plan.py test_plan.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd b63970f7626788644be5b767d011fabd8c368684 scripts/kb3_soccer_data_schema.py scripts/kb3_soccer_data_schema.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd e85a80e8461be392a7f004b4c910ab6e96975f57 scripts/kb3_soccer_data_collector.py scripts/kb3_soccer_data_collector.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd 721c76381150db830388f5128f4a524257bf8ce1 scripts/kb3_soccer_data_autorun.py scripts/kb3_soccer_data_autorun.py
fetch 5782b517a38cfa94659a50b2d6f446da31709139 ddb820a92d32ff360c1af5d0c89728c68464dd24 research/t15/kb3_t15_pol_context_audit.py kb3_t15_pol_context_audit.py
fetch 4774aa095e88c2923712999e68386cac1c65aa35 93e60bba0c37e12e6cf0c75b387825e9898358ee scripts/kb3_pol_r13_preflight.py kb3_pol_r13_preflight.py
ln -s scripts/kb3_soccer_data_schema.py kb3_soccer_data_schema.py
export PYTHONDONTWRITEBYTECODE=1
py="$HOME/KB3/venv/bin/python"
"$py" -m unittest -q test_plan test_t15_2_pol_referee_execute
"$py" kb3_t15_2_pol_referee_execute.py --approved-plan 2a8dd3a447a2c9b2806a6762fee75e4ef6e5a1e4ebacaaefb5ab3629ab22ff3b "$@"
