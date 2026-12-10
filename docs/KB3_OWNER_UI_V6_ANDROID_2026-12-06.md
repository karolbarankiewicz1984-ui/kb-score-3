# KB3 UI 0.6 — native fixture grouping and local names

## Kontynuacja #208 · wspólny panel, 10.12.2026

Panel M0 i A8/A9 używa jednego serwera loopback. Na urządzeniu z istniejącymi prywatnymi plikami można przekazać razem `--report`, `--native-state`, `--audit` i `--teams`. Czytnik M0 bierze przyczyny oczekujących rozliczeń, gotowość FIT/HOLDOUT oraz metryki z dokładnego, wcześniej zweryfikowanego receipt. Widok A8/A9 liczy opisowe ECE z poświadczonych rozliczeń tej samej ligi, rynku i modelu. Nazwy drużyn pochodzą ze zweryfikowanego słownika lokalnego. Brak przypisania pozostawia identyfikator źródłowy.

Przeglądarka pobiera najnowszy dostępny raport M0 po wejściu do widoku. Przycisk odświeżenia obu widoków odbiera lokalne migawki, a przycisk rozliczenia A8/A9 zgłasza żądanie do istniejącego writera. Pamięć offline zawiera wyłącznie statyczne pliki panelu. Odbiór fizycznego Androida i jego prywatnej kolejki odbywa się oddzielnie od testu Chromium.

06.12.2026; continuation of PR #208, not deployed.

Native screen: one card per exact league / fixture / home / away / kickoff identity; all selected markets in that card. Two explicit models, maximum of the two opposite-side probabilities is used for the minimum-probability filter (never averages models or invents a consensus). Name map keyed by league + exact native ID; absent/unresolved names stay as IDs. Manual local import or optional server --teams file. Independent source freshness warning after 24 h; cycle age warning after 2 h. Source time is archive host time, not provider publication time. A8 remains league-level research, not a bookmaker offer. No changes to writer, history, model, protected TEST, schedules or paid API.

## Local team map + coverage diagnostic
scripts/kb3_owner_native_team_map.py reads only the archive named in the current COMPLETE report, verifies its cached SHA/metadata and uses the existing authenticated restore function. It extracts only explicit team name fields from fixture receipts, omits conflicting names, writes private team-map.json outside state/repo, prints aggregate coverage only. No raw records, keys or team names printed. If fields are absent, do not infer names. No network. Source cache is owner-local, not a newly independent host verification. Run with the existing owner key on the owner's device only; use a complete compatible code checkout. Check aggregate counts; then use --teams on the local server. Coverage counts distinguish distinct mature pending fixture identities, finished identities and matching stats receipt presence; presence is not proof of eligible settlement. No settlement is attempted by this tool.

## Source diagnosis
05.12 receipt: 31/33 calls; seven selected match pairs, six verified xG observations, 41 future targets, 0 complete last5 both-team xG. The Step17 workflow selects at most eight prior matches and prioritizes xG research, not all pending A8 fixtures. 06.12 receipt absent in main at inspection; cannot infer whether today's run failed, was delayed, or is not yet persisted. Inspect real workflow history/artifacts and owner-local coverage before changing any schedule/provider budget. No new provider calls authorized for diagnosis.

## Acceptance
Synthetic browser test: two markets/one fixture, selected model and threshold, partial dictionary, zero settled, failed refresh preserves previous data. Unit tests: local map extraction, conflict and missing name, source clock. Actual device, team-map coverage, current workflow outcome, M0 live reader, and release remain pending. Keep 0.5 and current engine running until tested replacement.
