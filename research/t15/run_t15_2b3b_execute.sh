#!/usr/bin/env bash
# T15.2B3b one-use executor; --audit is strictly read-only.
set -euo pipefail
umask 077
repo=karolbarankiewicz1984-ui/kb-score-3
ref=${1:?exact T15.2B3b execution commit}
mode=${2:-execute}
[[ "$ref" =~ ^[0-9a-f]{40}$ ]]
[[ "$#" -le 2 && ("$mode" == execute || "$mode" == --audit) ]]
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
mkdir scripts
fetch() {
  local revision=$1 expected=$2 remote=$3 dest=$4
  gh api "repos/$repo/contents/$remote?ref=$revision" --jq .content | base64 -d > "$dest"
  test "$(git hash-object "$dest")" = "$expected"
}
fetch 8ff9735fed4be8888403bb5b79f6efe1d11467b1 04abe69990ee130bffff0efca556e0d599626663 research/t15/kb3_t15_2b3a_stats.py kb3_t15_2b3a_stats.py
fetch 8ff9735fed4be8888403bb5b79f6efe1d11467b1 4e50c549058d98298193afa90773de2b291d31c1 tests/test_t15_2b3a_stats.py test_t15_2b3a_stats.py
fetch 23180fd2f62ac9aa0ff6394236eb0392b3d79ee9 6780c44afffaf89fb6da50f7f745388ceab3b2be research/t15/kb3_t15_2b2_suffix_execute.py kb3_t15_2b2_suffix_execute.py
fetch 23180fd2f62ac9aa0ff6394236eb0392b3d79ee9 58db8797106fcc106505c06857209a33eef5265f tests/test_t15_2b2_suffix_execute.py test_t15_2b2_suffix_execute.py
fetch b335352912c4d4708be7feb2e1559868ea83b7f6 e40a0123aa7cb917126c9a8a257d5e4fa3cd7e4c research/t15/kb3_t15_2b2_stop_review.py kb3_t15_2b2_stop_review.py
fetch 1ce00d4d56ed027d0cdd5614dd4edc48ae287cf7 4046d4baa1e6bde8ba1910fd20b40c179a031437 research/t15/kb3_t15_2b2_execute.py kb3_t15_2b2_execute.py
fetch 1ce00d4d56ed027d0cdd5614dd4edc48ae287cf7 463b03419ca85dc35017e44866ec826ae12fb6fd tests/test_t15_2b2_execute.py test_t15_2b2_execute.py
fetch c2da5cc69b5886cf368d28dc7ef1fcca1c08c693 9100eb5d32c2fb4519868d1f06d6787e95abfa6e research/t15/kb3_t15_2b2_plan.py kb3_t15_2b2_plan.py
fetch bde33165c45d922ebf52ae22292ab909860e6dc8 6a1dc79c6754ccc40a0b24a3c450da22ec36ba39 research/t15/kb3_t15_2b1_coverage.py kb3_t15_2b1_coverage.py
fetch 56d2bd7f96e47ee260aea42487c4a6f42799fcb4 0c5ae2dd103e253612c8a78d5745353099da62eb research/t15/kb3_t15_2b_cache_inventory.py kb3_t15_2b_cache_inventory.py
fetch 0cf7957be24836f3c84e0a17bfa89dacb7b15b52 21b74544cb03e3fbb50d6934c993158bd80d91de research/t15/kb3_t15_2_pol_referee_execute.py kb3_t15_2_pol_referee_execute.py
fetch 0cf7957be24836f3c84e0a17bfa89dacb7b15b52 e7cf30db4221f5a95d643b3e51936b015c4f0b0e research/t15/kb3_t15_2_pol_referee_plan.py kb3_t15_2_pol_referee_plan.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd b63970f7626788644be5b767d011fabd8c368684 scripts/kb3_soccer_data_schema.py scripts/kb3_soccer_data_schema.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd e85a80e8461be392a7f004b4c910ab6e96975f57 scripts/kb3_soccer_data_collector.py scripts/kb3_soccer_data_collector.py
fetch 7e291e984952e4196a999fa253c24d680c2636cd 721c76381150db830388f5128f4a524257bf8ce1 scripts/kb3_soccer_data_autorun.py scripts/kb3_soccer_data_autorun.py
fetch 5782b517a38cfa94659a50b2d6f446da31709139 ddb820a92d32ff360c1af5d0c89728c68464dd24 research/t15/kb3_t15_pol_context_audit.py kb3_t15_pol_context_audit.py
fetch 4774aa095e88c2923712999e68386cac1c65aa35 93e60bba0c37e12e6cf0c75b387825e9898358ee scripts/kb3_pol_r13_preflight.py kb3_pol_r13_preflight.py
fetch d74dc45a28204ad0bff21d17272484a78673503d 09c958f45c1917846fee52a3f8f5bbfe2eca06ed research/t15/kb3_t15_2b3b_plan.py kb3_t15_2b3b_plan.py
fetch d74dc45a28204ad0bff21d17272484a78673503d c55bfaffd5bf15c212aa8812e1308b7c3a1103d1 tests/test_t15_2b3b_plan.py test_t15_2b3b_plan.py
fetch "$ref" 1200b8a33a6227d99188758f159b44f460d15b9d research/t15/kb3_t15_2b3b_execute.py kb3_t15_2b3b_execute.py
fetch "$ref" 7c0e767356f3711591da890793b3805c2c0ae07f tests/test_t15_2b3b_execute.py test_t15_2b3b_execute.py
ln -s scripts/kb3_soccer_data_schema.py kb3_soccer_data_schema.py
export PYTHONDONTWRITEBYTECODE=1
py="$HOME/KB3/venv/bin/python"
"$py" -m unittest -q test_t15_2b3a_stats test_t15_2b3b_plan test_t15_2b3b_execute
args=(--approved-plan 1238b06e3a77508ffd9cbdbbfec42a1758ba4720fe28801ada04de0d9c26b298)
if [[ "$mode" == --audit ]]; then args+=(--audit); fi
"$py" kb3_t15_2b3b_execute.py "${args[@]}"
