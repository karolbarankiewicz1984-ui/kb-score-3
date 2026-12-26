#!/usr/bin/env bash
# Exact-hash T15.2B1 runner. First execution <=8 HTTP; --audit only reads.
set -euo pipefail
umask 077
repo=karolbarankiewicz1984-ui/kb-score-3
ref=${1:?exact T15.2B1 commit}
mode=${2:---execute}
[[ "$ref" =~ ^[0-9a-f]{40}$ ]]
[[ "$mode" == --execute || "$mode" == --audit ]]
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
mkdir scripts
fetch() {
  local revision=$1 expected=$2 remote=$3 dest=$4
  gh api "repos/$repo/contents/$remote?ref=$revision" --jq .content | base64 -d > "$dest"
  test "$(git hash-object "$dest")" = "$expected"
}
fetch "$ref" 6a1dc79c6754ccc40a0b24a3c450da22ec36ba39 research/t15/kb3_t15_2b1_coverage.py kb3_t15_2b1_coverage.py
fetch "$ref" ba844c29cbc4459bca6e2eead035098e6d9e32a8 tests/test_t15_2b1_coverage.py test_t15_2b1_coverage.py
fetch 56d2bd7f96e47ee260aea42487c4a6f42799fcb4 0c5ae2dd103e253612c8a78d5745353099da62eb research/t15/kb3_t15_2b_cache_inventory.py kb3_t15_2b_cache_inventory.py
fetch 56d2bd7f96e47ee260aea42487c4a6f42799fcb4 53274226dcc0345fcb51d6f229b49c2a00e98d37 tests/test_t15_2b_cache_inventory.py test_t15_2b_cache_inventory.py
fetch 0cf7957be24836f3c84e0a17bfa89dacb7b15b52 21b74544cb03e3fbb50d6934c993158bd80d91de research/t15/kb3_t15_2_pol_referee_execute.py kb3_t15_2_pol_referee_execute.py
fetch 0cf7957be24836f3c84e0a17bfa89dacb7b15b52 e7cf30db4221f5a95d643b3e51936b015c4f0b0e research/t15/kb3_t15_2_pol_referee_plan.py kb3_t15_2_pol_referee_plan.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd b63970f7626788644be5b767d011fabd8c368684 scripts/kb3_soccer_data_schema.py scripts/kb3_soccer_data_schema.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd e85a80e8461be392a7f004b4c910ab6e96975f57 scripts/kb3_soccer_data_collector.py scripts/kb3_soccer_data_collector.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd 721c76381150db830388f5128f4a524257bf8ce1 scripts/kb3_soccer_data_autorun.py scripts/kb3_soccer_data_autorun.py
fetch 5782b517a38cfa94659a50b2d6f446da31709139 ddb820a92d32ff360c1af5d0c89728c68464dd24 research/t15/kb3_t15_pol_context_audit.py kb3_t15_pol_context_audit.py
fetch 4774aa095e88c2923712999e68386cac1c65aa35 93e60bba0c37e12e6cf0c75b387825e9898358ee scripts/kb3_pol_r13_preflight.py kb3_pol_r13_preflight.py
ln -s scripts/kb3_soccer_data_schema.py kb3_soccer_data_schema.py
export PYTHONDONTWRITEBYTECODE=1
py="$HOME/KB3/venv/bin/python"
"$py" -m unittest -q test_t15_2b1_coverage test_t15_2b_cache_inventory
args=(--approved-plan ffbd57a1a93b1ecaf12d3381fa0a2b02bd19efb573fb7d9fdc44f2b39a773989)
if [[ "$mode" == --audit ]]; then args+=(--audit); fi
"$py" kb3_t15_2b1_coverage.py "${args[@]}"
