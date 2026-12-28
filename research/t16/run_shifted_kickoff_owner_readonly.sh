#!/usr/bin/env bash
# Read-only owner diagnostic. GitHub GET only; no provider calls, no ledger, no loops stopped.
set -euo pipefail
umask 077
repo=karolbarankiewicz1984-ui/kb-score-3
source_ref=078ab9ddacc88997b8e16e8170c3c71674e5d091
ref=${1:?pinned repair commit required}; shift
[[ "$ref" =~ ^[0-9a-f]{40}$ ]] || { echo INVALID_REPAIR_COMMIT >&2; exit 2; }
case $# in
  0) ;;
  2) [[ "$1" == --owner-key || "$1" == --key-directory ]] && [[ "$2" == /* ]] || { echo INVALID_OWNER_ARGS >&2; exit 2; } ;;
  *) echo INVALID_OWNER_ARGS >&2; exit 2 ;;
esac
python="$HOME/KB3/venv/bin/python"
[[ -x "$python" ]] || { echo KB3_VENV_PYTHON_NOT_FOUND >&2; exit 2; }
command -v gh >/dev/null
command -v git >/dev/null
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
fetch_pins() {
  local commit=$1 sha p
  while read -r sha p; do
    mkdir -p "$d/$(dirname "$p")"
    gh api "repos/$repo/contents/$p?ref=$commit" --jq .content | base64 -d > "$d/$p"
    test "$(git hash-object "$d/$p")" = "$sha"
  done
}
fetch_pins "$ref" <<'KB3_CODE_PINS'
ae3b56f9ed51b4cc2142fa6956ccc8a7579f94d4 research/t16/shifted_kickoff_owner_readonly.py
bb50447d9288326e920020f80fa98d24bfbfbc8c research/t16/evidence/shifted-kickoff-owner-plan-2026-12-28.json
8f3653b901907e05c510ad185e24b11c910a55b3 src/kb3_pitch_uefa_evidence.py
44ed0870a4e2ce2996e457e4473c0d0bd540cd08 src/kb3_pit_ledger.py
KB3_CODE_PINS
fetch_pins "$source_ref" <<'KB3_SOURCE_PINS'
ea7b995495b942d2f0220cd7ae1752f25b7cc35c data/pit_sidecar/m0_720_eight/2026-11-04/forecast/RECEIPT.json
555a466aa19d364af664686c5a89e181854bed05 data/pit_sidecar/m0_720_eight/2026-11-04/forecast/SOURCE.enc
8fe4a242be8ac9ad4be6faa6d0c9330b9aaccba2 data/pit_sidecar/m0_720_eight/2026-11-04/forecast/SOURCE.manifest.json
5617bf7be382350ca0ea1738d2251d6d48c4b075 data/pit_sidecar/m0_720_eight/2026-11-15/forecast-200914768927/RECEIPT.json
bf078bebf271192b50c06d8df762c85cf5d08aa8 data/pit_sidecar/m0_720_eight/2026-11-15/forecast-200914768927/SOURCE.enc
90c51b3a853c5d194fc874b554ee82ac2026c6ca data/pit_sidecar/m0_720_eight/2026-11-15/forecast-200914768927/SOURCE.manifest.json
9067111353c568df4b1028900e4b93166bc221f3 data/pit_sidecar/m0_720_eight/2026-11-30/forecast-034245232104/RECEIPT.json
cfaa679ddc20608660985dfe63e692117b32cf4a data/pit_sidecar/m0_720_eight/2026-11-30/forecast-034245232104/SOURCE.enc
f42920448ed6bac9bf953588e808f5da96a2868b data/pit_sidecar/m0_720_eight/2026-11-30/forecast-034245232104/SOURCE.manifest.json
dc976f921f82564bbee42ed073f6de7ae24df839 data/pit_sidecar/m0_720_eight/2026-12-06/forecast-032945249463/RECEIPT.json
be0eb58dd561a2fa1e9ae60c33e90e97bb030b94 data/pit_sidecar/m0_720_eight/2026-12-06/forecast-032945249463/SOURCE.enc
32a6ae737a5159e8fd39f6bfbea976770c695ce2 data/pit_sidecar/m0_720_eight/2026-12-06/forecast-032945249463/SOURCE.manifest.json
f47860a74a8d4cd2a1e8857400962358482494d7 data/pit_sidecar/m0_720_eight/2026-12-28/settle-021047794182/RECEIPT.json
d5ff778363bab11301638f9c5a084def4fd17eff data/pit_sidecar/m0_720_eight/2026-12-28/settle-021047794182/SOURCE.enc
8035066035319ee5d694fd6054cbfaeecd43b41e data/pit_sidecar/m0_720_eight/2026-12-28/settle-021047794182/SOURCE.manifest.json
KB3_SOURCE_PINS
cd "$d"
PYTHONDONTWRITEBYTECODE=1 "$python" -m research.t16.shifted_kickoff_owner_readonly \
  --plan research/t16/evidence/shifted-kickoff-owner-plan-2026-12-28.json \
  --archive-root "$d" "$@"
