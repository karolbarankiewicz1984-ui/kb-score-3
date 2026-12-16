#!/usr/bin/env bash
# Run in a new, private checkout of current main. All database inputs are local.
set -euo pipefail
umask 077
export GIT_NO_REPLACE_OBJECTS=1
unset GH_TOKEN GITHUB_TOKEN

repo=karolbarankiewicz1984-ui/kb-score-3
storage_repo="$repo-data"
base=data/forward_m0/kb3_forward_m0.sqlite
pointer="${base%.sqlite}.manifest.json"
python_bin="${KB3_ACTIVATE_PYTHON:-python3}"
capture=data/pit_sidecar/pitchapi_three_league_daily/2026-12-15
forecast=data/forecasts/m0_shadow_1x2/2026-12-15/FROZEN_M0_SHADOW_1X2.json
[[ $# == 2 && -f $1 && -f $2 ]] || { echo 'Podaj ścieżki do odzyskanej SQLite i istniejącego ZIP.' >&2; exit 1; }
[[ $(git remote get-url origin) == "https://github.com/$repo.git" && -z $(git status --porcelain) ]]
expected=$(git rev-parse HEAD)
[[ $(git ls-remote origin refs/heads/main) == "$expected"$'\trefs/heads/main' ]]
if [[ -e $pointer ]] || git cat-file -e "HEAD:$pointer" 2>/dev/null; then
    echo 'KB3_M0_POINTER_ALREADY_PRESENT' >&2
    exit 1
fi
gh api "repos/$storage_repo" --jq 'select(.private and .visibility == "private" and .default_branch == "main" and .permissions.push) | .full_name' |
    { read -r name && [[ $name == "$storage_repo" ]]; }

# Authenticate gh with the owner's local session. The scoped token is only
# for PrivateArchiveStore and the existing Actions secret.
"$python_bin" -m scripts.kb3_m0_storage seed --recovered "$1" --capture-zip "$2" --reconcile-only
read -rsp 'Token z Contents read/write tylko dla kb-score-3-data: ' KB3_M0_PRIVATE_TOKEN </dev/tty
printf '\n'
[[ -n $KB3_M0_PRIVATE_TOKEN ]]
export KB3_M0_PRIVATE_TOKEN KB3_M0_PRIVATE_STORAGE_AUTHORIZED=true
"$python_bin" -m scripts.kb3_m0_storage seed --recovered "$1" --capture-zip "$2"

# Exercise the same prepare entry point Actions will use, then restore the
# checked-in base byte for byte before staging anything.
"$python_bin" -m scripts.kb3_m0_storage prepare
"$python_bin" - "$pointer" "$base" <<'PY'
import json
from pathlib import Path
import sys
from src.kb3_storage import file_hash
pointer, db = map(Path, sys.argv[1:])
if file_hash(db) != json.loads(pointer.read_bytes())["sha256"]:
    raise SystemExit("KB3_PREPARE_SHA_MISMATCH")
PY
git restore --worktree -- "$base"
git add -- "$pointer" "$forecast" "$capture"/THREE_LEAGUE_DAILY_{RECEIPT.json,SOURCE.manifest.json,SOURCE.enc}
git diff --cached --check
git diff --quiet -- "$base"
git diff --cached --quiet -- "$base"
git -c user.name="KB3 owner" -c user.email="kb3-owner@users.noreply.github.com" \
    commit -m 'kb3: activate verified private SQLite with original forecast and capture evidence'

workflows=(kb3-pitchapi-three-league-daily.yml kb3-m0-real-postmatch-calibration.yml
           kb3-m0-shadow-initial-1x2.yml kb3-m0-one-time-initial-freeze.yml)
paused=()
published=false
ready=false
resume() {
    local status=$? workflow
    unset KB3_M0_PRIVATE_TOKEN
    if [[ $published == true && $ready != true ]]; then
        printf '%s\n' 'Sprawdź, czy push dotarł. Jeżeli wskaźnik jest na main, potwierdź zmienną true i sekret przed wznowieniem workflow.' >&2
        printf '%s\n' "${paused[@]}" >&2
        exit 1
    fi
    for workflow in "${paused[@]}"; do
        if ! gh workflow enable "$workflow" --repo "$repo"; then
            printf 'Przywróć wcześniej aktywny workflow: %s\n' "$workflow" >&2
            status=1
        fi
    done
    if [[ $status == 0 && $ready == true ]]; then
        printf '%s\n' 'KB3_M0_PRIVATE_STORAGE_ACTIVATED'
    fi
    exit "$status"
}
trap resume EXIT

# Quiesce the current and historical writers during the ref change.
for workflow in "${workflows[@]}"; do
    state=$(gh api "repos/$repo/actions/workflows/$workflow" --jq .state)
    case "$state" in
        active)
            gh workflow disable "$workflow" --repo "$repo"
            paused+=("$workflow")
            ;;
        disabled_manually|disabled_inactivity|disabled_fork) ;;
        *) printf 'Nieoczekiwany stan workflow %s\n' "$workflow" >&2; exit 1 ;;
    esac
done
printf 'Wcześniej aktywne workflow: %s\n' "${paused[*]}"

deadline=$((SECONDS + 180))
while :; do
    outstanding=0
    for workflow in "${workflows[@]}"; do
        runs=$(gh api "repos/$repo/actions/workflows/$workflow/runs?branch=main&status=waiting&per_page=1" --jq .total_count)
        [[ $runs == 0 ]] || outstanding=1
        runs=$(gh api "repos/$repo/actions/workflows/$workflow/runs?branch=main&per_page=30" \
            --jq '[.workflow_runs[] | select(.status != "completed")] | length')
        [[ $runs == 0 ]] || outstanding=1
    done
    (( outstanding == 0 )) && break
    (( SECONDS < deadline )) || { echo 'Workflow nadal pracuje. Przerwano przed publikacją.' >&2; exit 1; }
    sleep 5
done

# Reject even unrelated main changes during activation. Never rebase a seed.
[[ $(git ls-remote origin refs/heads/main) == "$expected"$'\trefs/heads/main' ]]
printf '%s' "$KB3_M0_PRIVATE_TOKEN" | gh secret set KB3_M0_PRIVATE_TOKEN --repo "$repo"
gh api "repos/$repo/actions/secrets/KB3_M0_PRIVATE_TOKEN" --jq .name
published=true
git -c credential.helper= -c 'credential.helper=!gh auth git-credential' push origin HEAD:refs/heads/main
gh variable set KB3_M0_PRIVATE_STORAGE_AUTHORIZED --body true --repo "$repo"
[[ $(gh api "repos/$repo/actions/variables/KB3_M0_PRIVATE_STORAGE_AUTHORIZED" --jq .value) == true ]]
remote_blob=$(gh api "repos/$repo/contents/$pointer?ref=main" --jq .sha)
[[ $remote_blob == "$(git rev-parse HEAD:"$pointer")" ]]
ready=true
