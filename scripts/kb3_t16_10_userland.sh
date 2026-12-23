#!/usr/bin/env bash
# Install an isolated, loopback-only read-only owner UI; never start/stop P0 or R13.
set -euo pipefail
umask 077
ref=${1:?pass exact T16.10 commit SHA}
[[ "$ref" =~ ^[0-9a-f]{40}$ ]]
repo=karolbarankiewicz1984-ui/kb-score-3
py="$HOME/KB3/venv/bin/python"
private="$HOME/KB3/private"
code="$HOME/KB3/code/t16-10-$ref"
cache="$private/t16-10"
mkdir -p "$HOME/KB3/code" "$cache"
scratch=$(mktemp -d "$HOME/KB3/code/.t16-10.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
files=(
 scripts/kb3_owner_ui_server.py scripts/kb3_owner_ui_bundle.py scripts/kb3_owner_native_panel.py
 scripts/kb3_owner_research_leaders.py scripts/kb3_p2_native_settlement.py
 scripts/pitchapi_step06_audit.py src/kb3_pit_ledger.py src/kb3_p2_count_research.py
 src/kb3_p2_source_contract.py src/kb3_pitch_native.py
 ui/owner-panel/native.html ui/owner-panel/index.html ui/owner-panel/panel-common.js
 ui/owner-panel/research-leaders.js ui/owner-panel/sw.js ui/owner-panel/icon.svg
 ui/owner-panel/manifest.webmanifest
)
for f in "${files[@]}"; do
 mkdir -p "$scratch/$(dirname "$f")"
 gh api "repos/$repo/contents/$f?ref=$ref" > "$scratch/response.json"
 expected=$("$py" - "$scratch/response.json" "$scratch/$f" <<'PY'
import base64,json,sys
from pathlib import Path
obj=json.loads(Path(sys.argv[1]).read_bytes())
assert obj["encoding"]=="base64" and obj["type"]=="file"
Path(sys.argv[2]).write_bytes(base64.b64decode(obj["content"]))
print(obj["sha"])
PY
 )
 test "$(git hash-object "$scratch/$f")" = "$expected"
 if [[ -d "$code" ]]; then test "$(git hash-object "$code/$f")" = "$expected"; fi
done
rm -- "$scratch/response.json"
if [[ ! -d "$code" ]]; then mkdir "$code"; cp -a "$scratch/." "$code/"; fi

# Refresh only from an already successful, scheduled Step16 run. No workflow dispatch.
artifact=KB3_STEP16_M0_720_EIGHT_LEAGUE_FREEZE_SETTLEMENT_SOURCE_EVIDENCE
run=$(gh run list --repo "$repo" --workflow kb3-step16-m0-720-eight-forward.yml \
 --branch main --event schedule --status success --limit 1 --json databaseId --jq '.[0].databaseId // empty' || true)
if [[ "$run" =~ ^[0-9]+$ && "$(cat "$cache/run-id" 2>/dev/null || true)" != "$run" ]]; then
 mkdir "$scratch/artifact"
 if gh run download "$run" --repo "$repo" --name "$artifact" --dir "$scratch/artifact"; then
   # Only accept a single archived immutable SQLite. Ignore all other extracted files.
   mapfile -t dbs < <(find "$scratch/artifact" -type f -name kb3_forward_eight.sqlite)
   if [[ ${#dbs[@]} == 1 ]]; then
     # Copy to a private path outside code before verification.
     tmpdb=$(mktemp "$cache/.step17.XXXXXX")
     cp -- "${dbs[0]}" "$tmpdb"
     if (cd "$code" && PYTHONDONTWRITEBYTECODE=1 "$py" - "$tmpdb" "$cache/step17.sqlite" <<'PY'
import sys
from pathlib import Path
from datetime import datetime,timezone
from scripts.kb3_owner_research_leaders import cat_rows
at=datetime.now(timezone.utc)
new=cat_rows(Path(sys.argv[1]),at)
old=Path(sys.argv[2])
assert new, "NO_VERIFIED_CATBOOST"
if old.is_file():
    before=cat_rows(old,at)
    assert {v["freeze_sha256"] for v in before}<={v["freeze_sha256"] for v in new}, "SNAPSHOT_REGRESSION"
print("T16_10_CATBOOST_VERIFIED",len(new))
PY
     ); then
       mv -f -- "$tmpdb" "$cache/step17.sqlite"
       printf '%s\n' "$run" > "$cache/run-id"
     else
       rm -f -- "$tmpdb"
       echo "T16_10_CATBOOST_ARCHIVE_REJECTED_KEEP_PREVIOUS"
     fi
   fi
 fi
fi
# Read existing P0 configuration, do not modify it or change its pinned writer.
state=$("$py" - "$private/A89_P0_CONFIG.json" "$HOME/KB3/native-cycle" <<'PY'
import json,sys
from pathlib import Path
p=Path(json.loads(Path(sys.argv[1]).read_text())["state"]).resolve()
assert p==Path(sys.argv[2]).resolve() and p.is_dir()
print(p)
PY
)
team_map=$("$py" - "$private/A89_P0_CONFIG.json" "$private/team-map.json" <<'PY'
import json,sys
from pathlib import Path
cfg=json.loads(Path(sys.argv[1]).read_text())
print(Path(cfg.get("team_map") or sys.argv[2]).expanduser().resolve())
PY
)
# Separate server/session; never respawn an existing session. Rerun to refresh CatBoost.
if ! tmux has-session -t '=kb3-ui-t16-10' 2>/dev/null; then
 tmux new-session -d -s kb3-ui-t16-10 -c "$code" env PYTHONDONTWRITEBYTECODE=1 \
 "$py" -m scripts.kb3_owner_ui_server --native-state "$state" --teams "$team_map" \
 --r13-state "$private/r13-shadow-v1" --step17-ledger "$cache/step17.sqlite" --read-only --port 8768
fi
"$py" - <<'PY'
import time,json
from urllib.request import Request,urlopen
for _ in range(10):
    try:
        req=Request("http://127.0.0.1:8768/native-panel.json",headers={"X-KB3-Local":"1"})
        with urlopen(req,timeout=10) as r:d=json.load(r)
        assert d.get("read_only") is True
        x=d["research_leaders"]
        print("T16_10_PANEL_READ_ONLY",x["status"],"R13",len(x["r13"]),"CATBOOST",len(x["catboost"]))
        break
    except Exception:
        time.sleep(1)
else:
    raise SystemExit("T16_10_PANEL_NOT_VERIFIED; old panel unchanged")
PY
printf '%s\n' 'Panel T16.10: http://127.0.0.1:8768/native.html' 'Panel P0: http://127.0.0.1:8767/native.html'
