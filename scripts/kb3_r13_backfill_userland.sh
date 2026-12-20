#!/usr/bin/env bash
# Owner-operated approval setup. No PitchAPI requests in UserLAnd.
set -eEuo pipefail
trap 'echo "R13_SETUP_STOPPED line $LINENO" >&2' ERR
umask 077
test "$#" = 4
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
test "$(gh api "repos/$repo/git/matching-refs/tags/$tag" --jq length)" = 0
test "$(gh run list --repo "$repo" --workflow "$wf" --limit 1 --json databaseId --jq length)" = 0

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

"$py" -m scripts.kb3_r13_backfill_once prepare --preflight "$preflight" --reuse "$reuse" --a7-cohort "$cohort" --out "$here/intake"
for file in "$here/intake"/R13_BACKFILL_INPUT_B64 "$here/intake"/R13_BACKFILL_APPROVAL; do
  gh secret set "$(basename "$file")" --repo "$repo" --env "$envname" < "$file"
done
test "$(gh api "repos/$repo/git/ref/heads/main" --jq .object.sha)" = "$ref"
test "$(gh api "repos/$repo/git/matching-refs/tags/$tag" --jq length)" = 0
test "$(gh run list --repo "$repo" --workflow "$wf" --limit 1 --json databaseId --jq length)" = 0
sha="$(cat "$here/intake/plan.sha256")"
gh workflow run "$wf" --repo "$repo" --ref main -f plan_sha256="$sha"
echo R13_WORKFLOW_DISPATCHED
echo "Approve the existing environment as repository owner. Do not redispatch."
echo "WORK_DIR=$here"
gh run list --repo "$repo" --workflow "$wf" --limit 1
