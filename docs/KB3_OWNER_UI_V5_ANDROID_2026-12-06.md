# KB3 owner UI 0.5 – local Android A8/A9 preview

06.12.2026 · existing draft PR #208; no live deployment.

The existing M0 panel remains intact and links to a separate native screen. The native page works without an M0 report, allowing first acceptance on the current UserLAnd device without a full Git clone. Only reads the completed report and model-pinned SQLite using query_only/mode=ro. Checks local hashes, stored host digest and clocks, counts and probabilities; does not independently retrieve host artifacts. No PEM, cohort, provider requests, writer or model promotion. Refuses mismatching report/ledger (e.g. active writer has not published the new complete report); retains previous browser snapshot on error. Last attempt and last successful cycle shown separately. No verified team map for native rows yet, displays IDs. Native UI is research only, no odds or ROI. Forecasts, history, accuracy by fixed league/market/model, stored Brier/log loss and calibration sample sizes. No combined cohorts, no fake scores for zero results.

## Preview command (from a full checkout of the tested UI revision)
```bash
"$HOME/KB3/venv/bin/python" -m scripts.kb3_owner_ui_server --native-state "$HOME/KB3/native-cycle"
```
Open http://127.0.0.1:8765/native.html in Android browser, not UserLAnd Firefox. Do not start a second A8/A9 writer. Optional --report existing M0 report, --follow-report requires a full git clone with dependencies and existing read access. Never expose the local port via tunnel. Other local processes are not authenticated; no private cache. A separate preview installation and user-device verification are required. No claim of Android auto-start, reliable background operation, M0 live reader or successful native settlement.

Acceptance: new offline synthetic regression (read-only, counts, tamper, pending/error, HTTP); JS syntax; existing UI regression. Actual device must check forecast/history/audit/calibration and distinguish 216 freezes / 0 settled at latest known owner screenshot from a later live count. No need to repeat A7 or move data. 48h scheduler observation remains pending.
