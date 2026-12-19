#!/usr/bin/env bash
# Owner-operated setup and dispatch. No provider requests occur in this script.
set -euo pipefail
umask 077
if [[ $# != 4 ]]; then
  echo "Usage: $0 PLAN COHORT DIAGNOSTIC_REPORT PUBLIC_FINGERPRINT" >&2
  exit 1
fi
plan=$1 cohort=$2 reuse=$3 fingerprint=$4
repo=karolbarankiewicz1984-ui/kb-score-3
envname=eng-pitchapi-pilot-v1
wf=kb3-eng-historical-full-stats.yml
sha=5a07240802066391e82b6e9c15cbc1c7fb9f89d176afdec29b67d9ab20c15952
prefix=kb3-eng-hist-2023-2026-retro-v1
here="$(cd "$(dirname "$0")" && pwd)"
test "$(gh api user --jq .login)" = karolbarankiewicz1984-ui
test "$(gh api "repos/$repo/git/matching-refs/tags/$prefix-reserved" --jq length)" = 1
test "$(gh api "repos/$repo/git/matching-refs/tags/$prefix-shots-diagnostic-reserved" --jq length)" = 1
test "$(gh api "repos/$repo/git/matching-refs/tags/$prefix-full-stats-batch-" --jq length)" = 0
# A previous dispatch must be reviewed, not repeated.
test "$(gh run list --repo "$repo" --workflow "$wf" --limit 1 --json databaseId --jq length)" = 0
python3 -I "$here/kb3_eng_full_counts.py" prepare --plan "$plan" --cohort "$cohort" \
  --reuse "$reuse" --fingerprint "$fingerprint" --out "$here/intake"

rule="$(gh api "repos/$repo/rulesets" --jq '.[] | select(.name=="KB3 ENG pilot reservation") | .id')"
test -n "$rule"
gh api "repos/$repo/rulesets/$rule" > "$here/rule-before.json"
python3 - "$here/rule-before.json" "$here/rule-updated.json" "$prefix" <<'PY'
import json,sys
source,target,prefix=sys.argv[1:]
r=json.load(open(source))
assert r["target"]=="tag" and r["enforcement"]=="active"
assert r["bypass_actors"]==[]
assert {x["type"] for x in r["rules"]}=={"update","deletion"}
refs=r["conditions"]["ref_name"]
assert refs["exclude"]==[]
assert set([f"refs/tags/{prefix}-reserved",f"refs/tags/{prefix}-shots-diagnostic-reserved"])<=set(refs["include"])
refs["include"]=list(dict.fromkeys(refs["include"]+[f"refs/tags/{prefix}-full-stats-batch-{i:02d}-reserved" for i in range(6)]))
with open(target,"w") as f:
    json.dump({k:r[k] for k in ("name","target","enforcement","bypass_actors","conditions","rules")},f)
PY
gh api --method PUT "repos/$repo/rulesets/$rule" --input "$here/rule-updated.json" --silent
gh api "repos/$repo/rulesets/$rule" > "$here/rule-after.json"
python3 - "$here/rule-updated.json" "$here/rule-after.json" <<'PY'
import json,sys
a,b=[json.load(open(p)) for p in sys.argv[1:]]
assert all(a[k]==b[k] for k in a)
PY
for file in "$here/intake"/ENG_FULL_INPUT_* "$here/intake"/ENG_FULL_APPROVAL; do
  gh secret set "$(basename "$file")" --repo "$repo" --env "$envname" < "$file"
done
test "$(gh api "repos/$repo/git/matching-refs/tags/$prefix-full-stats-batch-" --jq length)" = 0
gh workflow run "$wf" --repo "$repo" --ref main -f cohort_sha256="$sha"
echo "FULL_WORKFLOW_DISPATCHED"
echo "Approve the existing environment as repository owner, then wait for the run."
echo "WORK_DIR=$here"
gh run list --repo "$repo" --workflow "$wf" --limit 1
