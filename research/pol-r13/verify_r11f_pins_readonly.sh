#!/usr/bin/env bash
# Read-only reconstruction of original R11f development parameters in RAM.
# No production writes, workflow dispatch, provider access, or evaluation.
(
set -euo pipefail
ref=867856ecccefaaa31b2aa4155d6f2c4172222534
repo="$HOME/kb3-r11d"
git -C "$repo" cat-file -e "$ref^{commit}" 2>/dev/null || {
  echo R11F_PINNED_COMMIT_MISSING; exit 1;
}
python="$HOME/KB3/venv/bin/python"
if [[ ! -x "$python" ]]; then
  echo R11F_ORIGINAL_VENV_MISSING; exit 1
fi
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
git -C "$repo" archive "$ref" scripts src | tar -xf - -C "$tmp"
cd "$tmp"
echo "R11F_PYTHON KB3/venv/bin/python"
PYTHONDONTWRITEBYTECODE=1 "$python" - <<'PY'
import json, sqlite3, sys
from pathlib import Path

def deny_network(event, args):
    if event.startswith("socket."):
        raise RuntimeError("NETWORK_BLOCKED")
sys.addaudithook(deny_network)

try:
    from scripts import kb3_r11f_experiment as m
except ModuleNotFoundError as exc:
    raise SystemExit("R11F_VENV_DEPENDENCY_MISSING " + str(exc.name)) from None

p = Path.home() / "KB3/private/soccer-data"
saved = json.loads((p / m.FREEZE_NAME).read_text())
report = json.loads((p / m.REPORT_NAME).read_text())
pins = ("protocol_sha256", "fit_sha256", "development_history_sha256")
if (saved.get("artifact") != "FROZEN_RESEARCH_FIT"
    or saved.get("schema") != m.VERSION
    or any(not isinstance(saved.get(k), str) or
           len(saved[k]) != 64 or saved[k] != report.get(k) for k in pins)):
    raise SystemExit("R11F_EXISTING_PINS_MISMATCH")
if m.prior.digest(m.PROTOCOL) != saved["protocol_sha256"]:
    raise SystemExit("R11F_PROTOCOL_PIN_MISMATCH")

# Defensive guard: only the two original development seasons.
load = m.source.load_season
def development_only(db, catalog, season, **kwargs):
    if season not in m.BASE_SEASONS:
        raise RuntimeError("NON_DEVELOPMENT_SEASON_BLOCKED")
    return load(db, catalog, season, **kwargs)
m.source.load_season = development_only

db_path = p / "history.sqlite"
with sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True) as db:
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")
    catalog = m.source.load_catalog(db)
    rebuilt, history, models = m.fit_models(db, catalog)
    for k in pins:
        print(k.upper() + "_MATCH", rebuilt.get(k) == saved[k])
    full_match = m.prior.digest(rebuilt) == m.prior.digest(saved)
    print("FULL_FREEZE_MATCH", full_match)
    if not full_match or any(rebuilt.get(k) != saved[k] for k in pins):
        raise SystemExit("R11F_RECONSTRUCTION_MISMATCH")
    field = "total_shots"
    if (m.NOMINATED.get(field) != "poisson"
        or float(m.prior.LINES[field]) != 24.5
        or models[field][1] is None
        or "poisson" not in models[field][3]):
        raise SystemExit("R11F_NOMINATION_MISMATCH")
    print("POL_NOMINATION_MATCH", True)
print("POL_R11F_PINS_RECONSTRUCTED_READ_ONLY")
PY
)
