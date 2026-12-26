# T16.10 — czerwone prognozy liderów badań, owner panel

**T16_10_CODE_AND_OFFLINE_VERIFICATION_COMPLETE / OWNER_DEVICE_ACCEPTANCE_PENDING / NO_PROMOTION.**
Decision właściciela: istniejące prognozy pozostają, dodatkowe rzeczywiste prognozy liderów oznaczone czerwonym tekstem i czerwonym tłem (jasny i ciemny motyw). Czerwony oznacza pochodzenie badawcze, nie rekomendację ani trafność. Nie wytrenowano ani nie wybrano nowego championa.

## Zakres
- Native A8/A9: domyślnie dotychczasowe + liderzy; dodatkowo tylko liderzy lub tylko dotychczasowe. R13 dokładne złączenie na liga, fixture, obie strony, kickoff UTC, rynek, linia i pełny regulaminowy okres. Brak pasującego A8/A9: osobna karta R13 z jawnym statusem, bez podstawiania p. Model i wartości dodatkowe na czerwono. CatBoost 1X2 i rzeczywisty M0 w jednej tabeli z tego samego parent freeze. Osobna karta gdy brak rynku 1X2 w A8/A9. Filtry ligi/daty/rynku/minimum, osobna selekcja źródła. Nie wliczać kandydatów w liczniki lub scoring P0.
- R13 dokładny protokół `4d2d8cbd932591b21059e48af3301858ca3a75d9bdf6ce822306dc17387319d8`, forecast code b2445f21a5bdbf63a5b24a5b0751ebe84bb0d5d1, odczyt zgodny z cycle code z 18ca93a830d8c5bee6511cdd9acbd3e14ce122a1 (#249). 8 nominacji: ESP P15 faule 24.5 / strzały 24.5 / celne 8.5; GER NB15 faule / P15 strzały; FRA P15 faule / NB5 rożne 9.5; ITA P15 faule. Ścisłe identity/manifest/market/slot/hash/clock (2h R13), proof cache i oryginalny zip zobowiązań. Odczyt nie przelicza prognoz, nie powtarza całego audytu historii R13 ani źródeł, ufa już zweryfikowanemu owner-local cache. Shared lock nonblocking; busy/retry, missing/unverified jawne. Tylko status utrwalonego rozliczenia R13 z dokładnym hashem i tożsamością, **bez nowych metryk/trafności przed review**. POL Soccer Data pilot i ENG bez akceptowanych freeze: nie wyświetlać wymyślonych wartości. Dla kategorii bez istniejącego lidera pozostaje A8/A9.
- CatBoost no-xG globalny lider opisowy T06/T16.8, a nie osobny wygrany dla każdej ligi. Czytnik wyłącznie lokalnego archiwum SQLite mode=ro&immutable=1, bez WAL, quick_check, pins oryginalnego FIT/HOLD metadata, wykluczenie FIT100/HOLDOUT50 oraz wcześniejszych capture przed odczytem payload rows; bez SELECT na settlement labels. Hash parent/child, wersje/parametry/feature/chain, host proof, deadline 90 min. Nie dotyka ENG TEST. Nie wyświetla learned Ensemble bez prospektywnego freeze. Nie oblicza nowych metryk. Brak dowodu/plik brak = bez czerwonej prognozy.
- Zero sport API/OddsPapi, workflow dispatch, nowe freeze, fitting, modyfikacja budżetu, promocja, zmiana P0/R13. Nowy opcjonalny `--read-only`, odmawia POST; stary endpoint i writer bez zmian. Zwraca opcjonalny research_leaders w authenticated local snapshot, bez dróg dostępu do surowego pliku. Dodatek nie pozwala zastąpić modelu produkcyjnego.

## Odbiór
Repo base 36c7b02a22761e235bb31bfcababb2c23b855ee6. 13 dotychczasowych testów panelu i 9 nowych testów syntetycznych PASS (22/22); node test contract PASS (czerwony wiersz, exact join, mismatch side,line,time, odrzucenie duplikatu i błędnego P, syntax); bash -n PASS. Real Cat projection: existing natural run 51227123509, artifact 17618653086, ZIP SHA f16428920fa33f4fe2ae188e848929978029ae02f944160daa2b63967e46bc01, DB SHA 7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da unchanged; 169 later host-verified rows, 9 future relative to test clock. No raw rows/labels committed. R13 synthetic protocol pin override only in tests, not in real reader; actual private phone data unavailable in this environment. Full Playwright browser test is supplied as opt-in (320/390/1280 light/dark); actual graphical run blocked by missing Chromium executable. No claim mobile visual PASS yet. T16.10 integration code complete, device acceptance and natural data visibility pending.

## Private phone installation without restarting existing loops
`scripts/kb3_t16_10_userland.sh <exact commit SHA>` fetches only pinned GitHub code files and verifies Git blob content; isolated directory KB3/code/t16-10-<sha>. Reads existing P0 config/state, optional team map, existing R13 folder. Attempts read/download latest already successful scheduled Step16 artifact (no run/dispatch); validate Cat snapshot and retain previous on error or regression. Uses new dedicated private cache KB3/private/t16-10, copies only archived DB. Separate tmux session kb3-ui-t16-10 on loopback **8768**, leaves existing 8767 and both writers running. One invocation refreshes Cat archive; rerun periodically/as needed after existing natural Step16, does not create an unattended download schedule. R13 live reader refreshes every 60s from files without running cycle. CatBoost source cannot update until archive copy refreshed. No new sport calls. Verify output T16_10_PANEL_READ_ONLY with per-source counts, then open http://127.0.0.1:8768/native.html; inspect at least one actual red candidate and original rows. If no future fixtures see Historia; never mark fake availability. Old panel remains http://127.0.0.1:8767/native.html. Stop only additional panel via tmux kill-session -t '=kb3-ui-t16-10' if desired; original processes untouched. No alteration to writer code_sha/config. T16.9 separate prospective decision, T16.4 ongoing, formal 15/29, GATE16/GATE17 pending.

## Aktualizacja odbioru — 23.12.2026
Wdrożenie na main: `c84dd653ec0d4c578b4d288c46c34b2a1cd472cc`; wszystkie 12 zaplanowanych blobów zgodne z main; w kontroli 0 runów push dla tego SHA. Właściciel zgłosił niemożność otwarcia poprzedniego linku. Podano dokładny adres do ręcznego wklejenia w Chrome na tym samym telefonie: `http://127.0.0.1:8768/native.html`. Nie otrzymano potwierdzenia wykonania instalatora, odpowiedzi HTTP ani zrzutu ekranu, więc odbiór urządzenia pozostaje **PENDING**, przyczyna nieustalona. Dotychczasowy panel `http://127.0.0.1:8767/native.html` pozostaje bez zmian.

Przypięte polecenie instalacyjne (druga sesja UserLAnd; P0/R13 działają):

```bash
(
set -euo pipefail
repo="karolbarankiewicz1984-ui/kb-score-3"
ref="c84dd653ec0d4c578b4d288c46c34b2a1cd472cc"
f=$(mktemp)
trap 'rm -f "$f"' EXIT
gh api "repos/$repo/contents/scripts/kb3_t16_10_userland.sh?ref=$ref" --jq .content | base64 -d > "$f"
test "$(git hash-object "$f")" = "ba8719428d9fecefb96dc7a47865c4ca2d0fa8b8"
bash "$f" "$ref"
)
```

W razie braku dostępu: najpierw sprawdzić wynik instalatora, istnienie sesji `tmux has-session -t '=kb3-ui-t16-10'` i odpowiedź lokalnego endpointu z wymaganym nagłówkiem X-KB3-Local; nie restartować P0/R13. Nie zaliczać odbioru bez rzeczywistej widoczności kandydatów i starych prognoz (jeśli brak przyszłych meczów, sprawdzić Historię z prawdziwymi freeze). Brak nowego wywołania sport API, nowych workflow ani zmian modeli w tym wpisie.

## Odbiór właściciela 26.12.2026 05:45 CET

**26.12.2026 05:45 CET — T16.10 owner local backend receipt PASS (nie finalny UI/PIT).** P0 uruchomiony z KB3_TEAM_MAP, wskazany panel 8767; izolowany runner `c84dd653ec0d4c578b4d288c46c34b2a1cd472cc` zwrócił `T16_10_CATBOOST_VERIFIED 169` i `T16_10_PANEL_READ_ONLY {'r13':'VERIFIED_LOCAL','catboost':'VERIFIED_LOCAL'} R13 26 CATBOOST 169`, panel 8768. Zrzut potwierdza weryfikację lokalnych rekordów na telefonie, nie nowe rozliczenia ani wizualne czerwone oznaczenia, nie ciągłość P0/R13. Cat 169 i R13 26 to rekordy prognoz, nie liczba unikatowych meczów. Nie zastępować modeli. Odbiór wizualny i formalne dowody nadal pending.
