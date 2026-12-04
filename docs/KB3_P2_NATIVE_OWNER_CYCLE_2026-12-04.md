# KB3 A8/A9 native owner cycle — 04.12.2026

A8/A9 consumes the existing eight-league Step17 xG encrypted archive. The
collector is not changed, so the existing 33-call ceiling remains unchanged.
The source selects at most one predecessor per league per run; count outcomes
will therefore be incomplete and unmatched forecasts stay pending. No source
definition or Superbet approval is implied.

## Local activation (after A7)

The existing A7_SETUP checkout on Windows is a pinned ZIP, not a live Git
checkout. Update the necessary files from the reviewed merge SHA before use.
The owner must keep PEM, PRIVATE_COHORT.json, COHORT_REPORT.json and
A7_REPORT.json locally, outside the code directory. Do not copy any of those
files into the public GitHub repository. The cycle rechecks cohort/report SHA
and recomputes the A7 fits from the private retrospective TRAIN rows.

Install GitHub CLI if missing, then run `gh auth login --hostname github.com`
as the repository owner. No API key needs to be pasted into ChatGPT. The
existing login must authorize reading Actions artifacts and dispatching the
new hash-only workflow. No PitchAPI or bookmaker calls are made by this cycle.

Create an owner-local JSON config outside the repository:

```json
{
  "state": "C:/Users/OWNER/AppData/Local/KB3/native-cycle",
  "owner_key": "C:/OWNER_PRIVATE/key.pem",
  "private_cohort": "C:/OWNER_PRIVATE/PRIVATE_COHORT.json",
  "cohort_report": "C:/OWNER_PRIVATE/COHORT_REPORT.json",
  "a7_report": "C:/OWNER_PRIVATE/A7_REPORT.json",
  "code_sha": "REVIEWED_40_HEX_MERGE_SHA"
}
```

Use actual paths and the verified revision. Run with the configured Python
3.12 virtual environment from the project root:

```powershell
& $python -m scripts.kb3_p2_native_owner_cycle --config $config
```

After the first real successful run, use
`scripts/install_kb3_native_cycle.ps1 -Python $python -Repo $repo -Config $config`
to register the local hourly task. It runs in the owner's interactive Windows
session when the computer is available; it is not an always-on server. When
A7 inputs/key are missing, the runner returns WAITING_FOR_A7_OR_KEY before
calling GitHub. Do not install a private key in Actions secrets.

## Cycle and trust boundaries

- Read the latest successful main Step17 workflow artifact by its exact
  workflow/name; check GitHub server digest and timestamp via the existing
  artifact verifier; restore original archive receipts in memory locally.
- Derive native fixture identity and source proofs from these exact archive
  bytes; never interpret an author timestamp as host publication. Only recent
  schedule observations and the four-day horizon qualify.
- Submit only SHA-256 commitments to the new manual-dispatch host workflow,
  verify returned original ZIP bytes and timestamp. Persist local immutable
  candidates and verified proof receipts; the local cache must remain trusted.
  No raw source, forecast, key, report or ledger is sent to GitHub.
- Use NativeResearch and NativeLedger (#206), the fixed A7 parameters and
  explicit research thresholds (corners 9.5, fouls 24.5, shots 24.5, SOT 8.5).
  These are chosen baseline research lines, not bookmaker offers. Reject late
  publication; preserve exact match identity. Retry without duplicated freezes.
- Reconcile only the actual mature, identity-matched, verified native stats.
  Missing data and changed fixture identity stay pending. Exact periods and
  shot consistency are checked by the existing native contract.
- Produce separate local audit, temperature calibration candidate (100/50)
  and parameter refit candidate (original RETRO_TRAIN plus first 30 new
  settled matches, 50 later forecasts captured after cutoff). The refit
  comparison is retrospective, not independently frozen candidate forecasts.
  Never auto-activate or modify M0/operational pins. No odds or ROI.
- latest-report.json is the last successful report; last-attempt.json
  records current status including failure. Separate SQLite by A7 model pin.
  No claim of live activation until the owner runs the real cycle.

Local source snapshots are encrypted ZIPs and cached with verified digests.
Proof cache is owner-local and does not magically reauthenticate expired
artifacts; its trust depends on the original verified download and local
integrity. Source coverage and first real result remain to be measured.
