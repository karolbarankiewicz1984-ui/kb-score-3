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

if ! tmux has-session -t '=kb3-p0' 2>/dev/null; then
    tmux new-session -d -s kb3-p0 -c "$code" env -u GH_TOKEN -u GITHUB_TOKEN \
        "$py" -m scripts.kb3_p2_native_owner_cycle --config "$config" --follow
fi

if ! tmux has-session -t '=kb3-ui-p0' 2>/dev/null; then
    args=(--native-state "$state" --port 8767)
    if [[ -n ${KB3_M0_REPORT:-} ]]; then args+=(--report "$KB3_M0_REPORT"); fi
    if [[ -n ${KB3_M0_AUDIT:-} ]]; then args+=(--audit "$KB3_M0_AUDIT"); fi
    if [[ -n ${KB3_TEAM_MAP:-} ]]; then args+=(--teams "$KB3_TEAM_MAP"); fi
    tmux new-session -d -s kb3-ui-p0 -c "$code" \
        "$py" -m scripts.kb3_owner_ui_server "${args[@]}"
fi

tmux list-panes -t '=kb3-p0' -F '#{session_name} #{pane_current_command}'
printf '%s\n' 'Panel: http://127.0.0.1:8767/native.html'
