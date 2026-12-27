#!/usr/bin/env bash
# T15.7B: tests + read-only readiness. No live execution route in this runner.
set -euo pipefail
umask 077
repo=karolbarankiewicz1984-ui/kb-score-3
ref=${1:?exact T15.7B research commit}
[[ "$ref" =~ ^[0-9a-f]{40}$ ]]
[[ "$#" == 1 ]]
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
mkdir scripts
fetch() {
  local revision=$1 expected=$2 remote=$3 dest=$4
  gh api "repos/$repo/contents/$remote?ref=$revision" --jq .content | base64 -d > "$dest"
  test "$(git hash-object "$dest")" = "$expected"
}
fetch 7592b904b3f707cacc0d2c1842a44a51667ba3de 1fba0dda8b78e73bcaddf251623c8ee62ca77b5a scripts/kb3_pol_r13_phase_a_audit_readonly.py kb3_pol_r13_phase_a_audit_readonly.py
fetch 4774aa095e88c2923712999e68386cac1c65aa35 93e60bba0c37e12e6cf0c75b387825e9898358ee scripts/kb3_pol_r13_preflight.py kb3_pol_r13_preflight.py
fetch 62aab69e8b4fbd7f36e267cfd9f82d5433ac8bf7 26e12e60ea933f0ae0485955494a8e807bd3f2b2 scripts/kb3_pol_r13_contract.py kb3_pol_r13_contract.py
fetch 62aab69e8b4fbd7f36e267cfd9f82d5433ac8bf7 fd355fed40cacff353c918f1d6e9a0c3dcaba817 tests/test_kb3_pol_r13_contract.py test_kb3_pol_r13_contract.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd b63970f7626788644be5b767d011fabd8c368684 scripts/kb3_soccer_data_schema.py scripts/kb3_soccer_data_schema.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd e85a80e8461be392a7f004b4c910ab6e96975f57 scripts/kb3_soccer_data_collector.py scripts/kb3_soccer_data_collector.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd 721c76381150db830388f5128f4a524257bf8ce1 scripts/kb3_soccer_data_autorun.py scripts/kb3_soccer_data_autorun.py
fetch 8b2ffb8b7877ba57c4afddb9ab66f6c47a416948 6bfe7e57e536a1e69d9a46d04d5ee087f5139b1c research/t15/kb3_t15_7a_pol_referee_forward_plan.py kb3_t15_7a_pol_referee_forward_plan.py
fetch 8b2ffb8b7877ba57c4afddb9ab66f6c47a416948 64aebcb538955e8b95e05e44956fd8a1b9ff1e22 tests/test_t15_7a_pol_referee_forward_plan.py test_t15_7a_pol_referee_forward_plan.py
fetch "$ref" 68fd864b4448a24146310bb0de8ae7a050cc1063 research/t15/kb3_t15_7b_pol_referee_forward_executor.py kb3_t15_7b_pol_referee_forward_executor.py
fetch "$ref" de25b8fe0b1064500d7c6160cf392e3a66119936 tests/test_t15_7b_pol_referee_forward_executor.py test_t15_7b_pol_referee_forward_executor.py
ln -s ../kb3_pol_r13_contract.py scripts/kb3_pol_r13_contract.py
export PYTHONDONTWRITEBYTECODE=1
py="$HOME/KB3/venv/bin/python"
"$py" -m unittest -q test_kb3_pol_r13_contract test_t15_7a_pol_referee_forward_plan test_t15_7b_pol_referee_forward_executor
"$py" kb3_t15_7b_pol_referee_forward_executor.py
