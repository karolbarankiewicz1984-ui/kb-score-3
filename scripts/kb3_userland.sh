#!/usr/bin/env bash
# Resume the existing writer and owner panel in UserLAnd.
set -euo pipefail

code="$HOME/KB3/code/settlement-p0"
py="$HOME/KB3/venv/bin/python"
config="$HOME/KB3/private/A89_P0_CONFIG.json"
cd "$code"
state=$("$py" - "$config" "$(git rev-parse HEAD)" "$HOME/KB3/native-cycle" <<'PYTHON'
import json
from pathlib import Path
import sys

path, sha, expected = sys.argv[1:]
config = json.loads(Path(path).read_text())
state = Path(config["state"]).resolve()
if state != Path(expected).resolve() or not state.is_dir():
    raise SystemExit("KB3: konfiguracja wskazuje inny katalog stanu.")
if config["code_sha"] != sha:
    raise SystemExit("KB3: code_sha w konfiguracji musi wskazywać zainstalowaną rewizję.")
print(state)
PYTHON
)

ensure_session() {
    local name=$1 pane
    shift
    if tmux has-session -t "=$name" 2>/dev/null; then
        pane=$(tmux list-panes -s -t "=$name" -F '#{pane_id} #{pane_dead}')
        # A session configured with remain-on-exit can outlive its process.
        if [[ $pane =~ ^(%[0-9]+)\ 1$ ]]; then
            tmux respawn-pane -t "${BASH_REMATCH[1]}" -c "$code" "$@"
        fi
    else
        tmux new-session -d -s "$name" -c "$code" "$@" || tmux has-session -t "=$name"
    fi
}

ensure_session kb3-p0 env -u GH_TOKEN -u GITHUB_TOKEN \
    "$py" -m scripts.kb3_p2_native_owner_cycle --config "$config" --follow
args=(--native-state "$state" --port 8767)
if [[ -n ${KB3_M0_REPORT:-} ]]; then args+=(--report "$KB3_M0_REPORT"); fi
if [[ -n ${KB3_M0_AUDIT:-} ]]; then args+=(--audit "$KB3_M0_AUDIT"); fi
# Prefer the explicit legacy override, otherwise reuse the writer's configured
# dictionary. The writer may create the file after the UI starts.
team_map=${KB3_TEAM_MAP:-}
if [[ -z $team_map ]]; then
    team_map=$("$py" - "$config" <<'PYTHON'
import json
from pathlib import Path
import sys
from scripts.kb3_owner_ui_bundle import private_path

config = json.loads(Path(sys.argv[1]).read_text())
path = config.get("team_map")
if path:
    print(private_path(path))
PYTHON
    )
fi
if [[ -n $team_map ]]; then args+=(--teams "$team_map"); fi
ensure_session kb3-ui-p0 "$py" -m scripts.kb3_owner_ui_server "${args[@]}"

tmux list-panes -t '=kb3-p0' -F '#{session_name} #{pane_current_command}'
printf '%s\n' 'Panel: http://127.0.0.1:8767/native.html'
