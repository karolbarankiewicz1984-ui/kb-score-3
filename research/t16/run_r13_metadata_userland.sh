#!/usr/bin/env bash
# Stage only repository files at the two immutable revisions. Replay owner files offline.
set -euo pipefail
umask 077
ref=${1:?full research commit required}
[[ "$ref" =~ ^[0-9a-f]{40}$ ]]
mode=${2:---retained-806}
case "$mode" in
    --retained-806|--kickoff-review) ;;
    *) echo R13_USERLAND_UNKNOWN_MODE >&2; exit 2 ;;
esac
repo=$(git rev-parse --show-toplevel)
source=5a53ee364d81d228243b444db399519e1db5656c
private="$HOME/KB3/private"
py="$private/laliga-venv-128/bin/python"
[[ -x "$py" ]] || { echo R13_USERLAND_PYTHON_MISSING >&2; exit 2; }
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT

stage_pins() {
    local commit=$1 sum path
    local -a paths=()
    cat > "$stage/pins"
    while read -r sum path; do
        paths+=("$path")
    done < "$stage/pins"
    git -C "$repo" archive "$commit" -- "${paths[@]}" | tar -xf - -C "$stage"
    (cd "$stage" && sha256sum --status -c pins)
    rm -- "$stage/pins"
}
stage_pins "$ref" <<'KB3_SHA256'
7338dcde5134bce1fe83657be4417db02efcfa8c510015e4cf98a1ee5c1f08e0  data/forward_m0_720_eight/kb3_forward_eight.sqlite
e6304a35e474b0048e25465494a971e342902e631f9ef7c925854eb1aaf22ff2  data/forward_step17_xg_eight/observed_xg.sqlite
a244dcf2afb2df3708a77bc420c321a3c9c8ad34fbdfb03ccde066b0b076785c  research/t16/forward_cohort_guard.py
853eb528e5f69cb06ef9825f5d7d21b91e50fdd80ad8b9634c7697f392a8b25e  research/t16/owner_attestation.py
1e726e68016096b5c0b5a277fe9779876d32563e5cf4752a009a0a72fe77accc  research/t16/r13_metadata_reconciliation.py
3f2287fb3bfe06360d94f7ea6836d792548d7dc984bb1ab8d119cdd45338e112  research/t16/r13_retained_sources.py
6aa6115373028e5c3699c96463b48d0b59b5eeb57155343d35cdf575ca098cc0  research/t16/shifted_kickoff_append.py
e66148f06120d0e0b5ee1413bf9d242c902ca27a720117d8a37d2ef973506f3c  research/t16/shifted_kickoff_owner_readonly.py
6d3f285d0c5b1337abf6e91cded8e5cb6b8014472f1af762049641d5b6913c8b  research/t16/userland_cohort_overlap.py
e7d5718231f462cb1c9f9b8faa4ba7a2ae2d6f12c65f83dfe47918941773a8d4  research/t16/userland_inventory.py
KB3_SHA256
if [[ "$mode" == --kickoff-review ]]; then
    stage_pins "$ref" <<'KB3_SHA256'
4df903613a7dd8fc719eda707c8fcda756dd52e969cfaf4439ac0c860ebb3553  research/t16/r13_kickoff_review.py
KB3_SHA256
fi
stage_pins "$source" <<'KB3_SHA256'
549fa0bb45c9fd7041807017c41e2cd1ac64ac0d4f8e33dc070f48382fd05c62  scripts/kb3_eng_pitchapi_pilot.py
f20a8b714fa3a7de7faee2b046b2d5a6e5438a4e56b3373d6e747e55752f420c  scripts/kb3_p1_historical_eligibility_split.py
b4fac5cc7f2ee8fdb3e6299f970e202fbf94cf8e433a371a75c360ff89183236  scripts/kb3_p1_prospective_six_train.py
eb12b593d739dbf981a202404202d27e9f8bfcf5fc7adc6342703f3e84a94154  scripts/kb3_p1_retro_catboost_1007_376.py
f01cc0def14c2873fee5eb607e32fb4886faa99573d22d2a29cbf074196b0fd2  scripts/kb3_p2_host_cohort.py
f60d4aeab314d2a6fe31e4259a50cd3197b808b59fcb1a0bda8a059c30c5a850  scripts/kb3_p2_native_host_bridge.py
2fa03a64cd24025cf00407ddd817de7387899c0deefcf8dbb848d395848fa5e6  scripts/kb3_p2_native_retro_train.py
0be5c922da41d10b46e70eab9b26063b36aa16fb368c9935120fb269a7db1a21  scripts/kb3_p2_period_evidence.py
30634e08b9dce0fb3600fd2a222648bd5a6224f04e55bf0698f0d573e29a0089  scripts/kb3_p2_source_audit.py
18ad70a1c87308a64ffcbb9d3c39e65c76d1e65d0e5fd8da6bfb42f1f70932f4  scripts/kb3_p2_source_value_review.py
62970924f5d26a0b24fad5eccaf48b9e962180f2043fc99694d2f1c645806e19  scripts/kb3_r13_backfill_once.py
2bdfd6473d99632bf582446b7a9b92043f0e60c15e5c1d5a095bffcfc2d2d189  scripts/kb3_r13_multileague_preflight.py
5714016f241bf030e46b0d8cc934e776586da1a69fa80959089d2f0a3c2dc2de  scripts/kb3_r13_received_review.py
cc2b946492686220ec2b9c74a2623671431d47b3765a95168896ee6ebfb3aaca  scripts/kb3_settle_snapshot.py
b7ac470dbe7b818b7b86925dd058a54397590e82dcea228478e49c83a00c1d68  scripts/pitchapi_step06_audit.py
27caf2c1b8af59a07000711e5fa351daabb9b4230029a1a5c11b51789e81f2d6  scripts/step14_three_league_pitchapi_actual_audit.py
06870002e15c6b2b1f1e34bec7f0f8e02d07943200486afcd0cfd1c1c8e31c59  scripts/step16_additional_leagues_audit.py
55021e6f54cdfc650a5ae488157f0ce7f71864601885974cbfce215fb315eee5  src/kb3_features.py
764219991f029f3bda779362c2e23b41b77ecf9b4c7566838bc45771d02332cd  src/kb3_historical_feature_quality.py
2f6b893ebe5cbf62815ea1d93903657f70b7fe20e7fd7e0493ae44993bcece15  src/kb3_p1_prospective_shadow_six_v1.py
6967ad892f353bf849512276fb07beec5ca89cf16cb9e9deae782fde541a1a6e  src/kb3_p1_shadow_host_provenance.py
349e84e1c4b65aafd101913f9ef57c1de283919b42fe7031498582082082ed32  src/kb3_p1_shadow_live_gate.py
7a862b9224a92421818615fdc101b38029fa8af0503523736c976583b1dcb108  src/kb3_p1_shared_asof_features_v2.py
6c7514ab32fc4197717ef6a38a7c0217f3efeed6e41836d59d77604d8c7d5504  src/kb3_p2_count_ledger.py
af65d44b77d13641c68f0fcf359271843c5972bad8a92c8372934696ce85f551  src/kb3_p2_count_research.py
8577b3b30d6914422a94c30aa0cc4fba7e0314949d1721cce621392f91761af6  src/kb3_p2_native_forward.py
fe565c7853e38fbe36f9242411fc2d390d2bc53ac06f917b9a554f25d1b047c5  src/kb3_p2_source_contract.py
451eb5aa057096e6eaa8c54a668ed3da959ee0c457d8ae11dbb7dcc613849d5d  src/kb3_pit_ledger.py
38711b91ba53170c3be8c950b52062a8fb369432beb65fb71733fab6fe894f96  src/kb3_pitch_native.py
c4ae79ebb2dfa69a798a82c7df76e4fcab999ab45314d07620c980cc7e435678  src/kb3_pitch_uefa_evidence.py
c6911cbfda899df60915df438c2f1695e54fb71e0e6e76ed1b800908d7463d63  src/kb3_step11_field_audit.py
d60d9cedddc1e72894f15d031228b7bc1ae7aff11cf1f34f7fa49fd542ad825e  src/kb3_step13_baseline.py
b6861e6d72a0cbcb3c523102adae1c8dcab37e0621ac46a6970bdc300d81af2a  src/kb3_step14_m1_math_calibration.py
271cea3b8fe968647a33796ca2ab29b1784bd5351f508e34520be6f9e6154da7  src/kb3_step14_pitchapi_xg_semantics.py
d42f6632e343f869243b2d2cf430ab1199b021c9a408734b7eeaeed9604ba62c  src/kb3_step15_goal_markets.py
4c6bce88ffd4b5986982268a0b97be512d4ecad01ba7280867be1b5bdbb9c13b  src/kb3_step16_m0_720_calibration.py
b9f02e810e7dfbad9fd834c98acaaa9140c7a3f9802dedac2642b019f1f24f32  src/kb3_step16_m0_720_eight_forward.py
1f140bb3a7ab0d17ee1960905644d4d18b4b3eda9b350efceb575046626f598c  src/kb3_step16_run_policy.py
fd66df51901bf7d4fa4756e83117e494cf6e4e26406b131811bfc9e3158e572a  src/kb3_step17_challenger_provenance.py
f010a5f06f8e8a0dd167f2f1379f58f2f0c617f661782e9f4f4117d08fc24887  src/kb3_step17_engine_comparison.py
fe72e8ddbd315336c7e9f01958a5d086306a3c1a693b39837b58f5eb0b78d41d  src/kb3_step17_forward_challengers.py
2d8bf1dceb1134a52d4b345b324d51b2d56eb5f42fe626c3323a19402d310854  src/kb3_xg_forward_research.py
KB3_SHA256

# Explicit packages keep imports within the verified staging tree.
for package in research research/t16 scripts src; do
    touch "$stage/$package/__init__.py"
done
"$py" -I -B -c '
import sys
if sys.version_info < (3, 11):
    sys.exit("R13_USERLAND_PYTHON_311_REQUIRED")
sys.path.insert(0, sys.argv[1])
if sys.argv[3] == "--kickoff-review":
    from research.t16.r13_kickoff_review import main
    raise SystemExit(main(["--private-root", sys.argv[2]]))
from research.t16.r13_metadata_reconciliation import main
raise SystemExit(main(["--retained-806", "--private-root", sys.argv[2]]))
' "$stage" "$private" "$mode"
