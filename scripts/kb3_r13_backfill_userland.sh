#!/usr/bin/env bash
# Owner-operated approval setup. No PitchAPI requests in UserLAnd.
set -eEuo pipefail
trap 'echo "R13_SETUP_STOPPED line $LINENO" >&2' ERR
umask 077
test "$#" = 4 || { test "$#" = 5 && test "$5" = "--recover-recipient"; }
recovery=${5:-}
failed=50597844300
failed_ref=6895456302b6bbb4060d863207d76a84a068e33b
failed_plan=cfd89f4d91684036841ed7412b675e4b6e48d157b811298f7730d87c8388e009
ref=$1
preflight=$2
reuse=$3
cohort=$4
repo=karolbarankiewicz1984-ui/kb-score-3
envname=eng-pitchapi-pilot-v1
wf=kb3-r13-predecessor-stats-once.yml
tag=kb3-r13-predecessors-20261220-reserved
rule_name="KB3 R13 predecessor reservation"
py="$HOME/KB3/private/laliga-venv-128/bin/python"
here="$(cd "$(dirname "$0")/.." && pwd)"
cd "$here"
test "$(gh api user --jq .login)" = karolbarankiewicz1984-ui
test "$(gh api "repos/$repo/git/ref/heads/main" --jq .object.sha)" = "$ref"
verify_history() {
  # Same immutable marker, never delete/replace or create a recovery marker.
  test "$(gh api "repos/$repo/git/matching-refs/tags/$tag" --jq length)" = 0
  local ids
  ids="$(gh run list --repo "$repo" --workflow "$wf" --limit 2 --json databaseId --jq 'map(.databaseId|tostring)|join(",")')"
  if [ "$recovery" = "--recover-recipient" ]; then
    test "$ids" = "$failed"
    test "$(gh api "repos/$repo/actions/runs/$failed" --jq '[.status,.conclusion,.head_sha,(.run_attempt|tostring),.event,.head_branch]|join("|")')" = "completed|failure|$failed_ref|1|workflow_dispatch|main"
    test "$(gh api "repos/$repo/actions/runs/$failed/artifacts" --jq .total_count)" = 0
    test "$(gh run view "$failed" --repo "$repo" --log-failed | grep -c 'RECIPIENT_PUBLIC_KEY_MISMATCH[[:space:]]*$')" = 1
    echo R13_FAILED_BEFORE_RESERVATION_VERIFIED
  else
    test -z "$ids"
  fi
}
verify_history

# Reuse existing environment; do not weaken its approval policy.
gh api "repos/$repo/environments/$envname" | "$py" -c '
import json,sys
d=json.load(sys.stdin)
assert d["deployment_branch_policy"]=={"custom_branch_policies":True,"protected_branches":False}
r=[x for x in d["protection_rules"] if x["type"]=="required_reviewers"]
assert len(r)==1 and r[0]["prevent_self_review"] is False
assert [(x["type"],x["reviewer"]["login"]) for x in r[0]["reviewers"]]==[("User","karolbarankiewicz1984-ui")]
'
test "$(gh api "repos/$repo/environments/$envname/deployment-branch-policies" --jq '.branch_policies | map(.name) | join(",")')" = main
gh secret list --repo "$repo" | grep -q '^PITCHAPI_API_KEY[[:space:]]'
gh secret list --repo "$repo" --env "$envname" | grep -q '^ENG_PILOT_RECIPIENT[[:space:]]'

# Separate exact tag ruleset; never modify ENG or other existing rules.
"$py" - "$here/expected-rule.json" "$tag" "$rule_name" <<'PY'
import json,sys
path,tag,name=sys.argv[1:]
d={"name":name,"target":"tag","enforcement":"active","bypass_actors":[],
   "conditions":{"ref_name":{"include":["refs/tags/"+tag],"exclude":[]}},
   "rules":[{"type":"update","parameters":{"update_allows_fetch_and_merge":False}},{"type":"deletion"}]}
with open(path,"x") as f: json.dump(d,f)
PY
rule="$(gh api "repos/$repo/rulesets" --jq '.[] | select(.name=="KB3 R13 predecessor reservation") | .id')"
if [ -z "$rule" ]; then
  gh api --method POST "repos/$repo/rulesets" --input "$here/expected-rule.json" --silent
  rule="$(gh api "repos/$repo/rulesets" --jq '.[] | select(.name=="KB3 R13 predecessor reservation") | .id')"
fi
test -n "$rule"
gh api "repos/$repo/rulesets/$rule" | "$py" -c '
import json,sys
expected=json.load(open(sys.argv[1])); actual=json.load(sys.stdin)
# GitHub may omit the optional parameters object for a tag update rule.
# The upstream fetch/merge option concerns branches, not tags. Preserve
# exact scope, active enforcement, no bypass and both update/delete rules.
if not all(actual.get(k)==v for k,v in expected.items() if k!="rules"):
    raise SystemExit("R13_RULESET_SCOPE_OR_ENFORCEMENT_MISMATCH")
rules=actual.get("rules")
if not isinstance(rules,list) or len(rules)!=2 or {x.get("type") for x in rules}!={"update","deletion"}:
    raise SystemExit("R13_RULESET_UPDATE_DELETE_REQUIRED")
update=next(x for x in rules if x["type"]=="update")
params=update.get("parameters",{})
if (type(params) is not dict or set(params)-{"update_allows_fetch_and_merge"}
        or params.get("update_allows_fetch_and_merge",False) is not False):
    raise SystemExit("R13_RULESET_UPDATE_PARAMETERS_INVALID")
print("R13_RESERVATION_RULE_VERIFIED")
' "$here/expected-rule.json"

# Check the actual owner-local public key BEFORE changing any secret.
"$py" - "$HOME/KB3/private/eng-239-gpg.CENvun/public.asc" <<'PYKEY'
import pathlib,sys,tempfile
from scripts.kb3_r13_backfill_once import RECIPIENT
from scripts.kb3_eng_pitchapi_pilot import Recipient
with tempfile.TemporaryDirectory() as d:
    Recipient(d, pathlib.Path(sys.argv[1]).read_bytes(), RECIPIENT)
print("R13_LOCAL_RECIPIENT_VERIFIED")
PYKEY
"$py" -m scripts.kb3_r13_backfill_once prepare --preflight "$preflight" --reuse "$reuse" --a7-cohort "$cohort" --out "$here/intake"
sha="$(cat "$here/intake/plan.sha256")"
if [ "$recovery" = "--recover-recipient" ]; then
  test "$sha" = "$failed_plan"
  echo R13_ORIGINAL_PLAN_UNCHANGED
fi
for file in "$here/intake"/R13_BACKFILL_INPUT_B64 "$here/intake"/R13_BACKFILL_APPROVAL; do
  gh secret set "$(basename "$file")" --repo "$repo" --env "$envname" < "$file"
done
test "$(gh api "repos/$repo/git/ref/heads/main" --jq .object.sha)" = "$ref"
verify_history
gh workflow run "$wf" --repo "$repo" --ref main -f plan_sha256="$sha"
echo R13_WORKFLOW_DISPATCHED
echo "Approve the existing environment as repository owner. Do not redispatch."
echo "WORK_DIR=$here"
gh run list --repo "$repo" --workflow "$wf" --limit 1
