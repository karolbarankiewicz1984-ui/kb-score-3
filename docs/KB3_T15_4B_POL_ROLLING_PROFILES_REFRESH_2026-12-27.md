# KB3 T15.4B — rozszerzone historyczne profile sędziowskie POL (read-only)

**27.12.2026 — CODE_READY / OFFLINE_TESTS_PASS / WAIT_OWNER_READ_ONLY_RUN.** Właściciel zlecił aktualizację profili na historii trzech sezonów bez nowych zapytań API. To badanie wykonalności i delta T15.4, nie trening ani certyfikacja. Faktyczna baza pozostaje na telefonie; nie przypisujemy wyniku przed odbiorem.

## Dane wejściowe przyjęte z audytu T15.3L

| Sezon | Fixtures | Native referee ID | Distinct referee | Exact referee–fouls | Exact referee–yellow | Exact referee–red |
|---|---:|---:|---:|---:|---:|---:|
|2023/24|306|304|19|0|302|304|
|2024/25|306|306|26|2|301|306|
|2025/26|306|305|23|225|302|305|
|TOTAL|918|915|29|227|905|915|

917 zaakceptowanych stats; 0 konfliktów ID i błędów zegara stats. Liczby sędziów z co najmniej 10 parami dla fouls/yellow/red: 13/19/20. Nie imputować brakujących statystyk lub trzech brakujących ID. T15.3L exact plan SHA256 `118d998cba806318b5cd913c545b360e740af902aecb9b5cb6358281f664896a`, 296 attempts, 12 probes/batches, 284 accepted details/native ID; H/J/L cumulative 318. Brak autoryzacji lub wykonania provider HTTP w T15.4B.

## Protokół

- Jedna transakcja SQLite mode=ro/query_only, zachowanie markerów, receipty, immutable anchors, source/stats pins, exact reviewed history (8 wykluczeń), ostatni historyczny receipt L i inventory L, bez odpytywania limitu. Brak świeżej quota nie blokuje odczytu.
- Odtworzenie w pamięci starej wersji: zdejmujemy wyłącznie 607 ID i ich detail clocks z F(+304), H(+19) i L(+284), z seasons 2024/25 i 2023/24. Brak zmian statystyk, etykiet czy meczów docelowych. Odtworzenie 308 ID sprzed backfill, wymagane pokrycie obu dawnych SHA T15.4: EVENT_PROXY `ca29e4050f1949654046a08456ff313c3cea2c153bd5cfb904d1fa0900957ddd`; OBSERVED_HISTORY `675b811a67cd01cb859dad0b66b8669f0032639209235153b51f2f7b1b3303ca`. Każdy backfill musi mieć jawny clock zapisu po ostatnim historycznym cutoffie.
- Niezmieniony builder T15.4: 918 history fixtures, 306 targets POL sezon 2025/26; DEV 184, VALID_DIAGNOSTIC 61, RESERVE_DIAGNOSTIC 61; cutoff kickoff−90 min, maturity kickoff+180 min, shrinkage K=10, okna 5/10. Te same targety, target ID/order/cutoff/split, ligowy prior, liczebność etykiet 225/303/306. Nie zmieniamy ani nie dopasowujemy parametrów.
- EVENT_PROXY: retrospektywna dostępność według czasu zdarzenia; niepotwierdzona przedmeczowa obsada targetów. Porównanie old/new w każdej kategorii i każdym splocie; liczebności N>=2/5/10/20 oraz joint z rzeczywistymi etykietami. N20 tylko diagnostyczne (bez zmiany feature schema).
- OBSERVED_HISTORY: rzeczywisty moment pozyskania danych; wymóg identyczności starej i nowej macierzy. Zero backdating. Weryfikacja niemalejącej support i niezmienionego profilu przy identycznej support. Brak certyfikacji prematch assignment. 
- Oczekujemy nowych SHA256 profili oraz target identity/label SHA256, zestawienia delta i statusu `T15_4B_STATUS READ_ONLY_PROFILE_REFRESH_COMPLETE` od właściciela. Bez tego nie ma COMPLETE.
- T15.5/T15.6 zamrożone, wcześniejszy NO-GO niezmieniony. Po rzeczywistym raporcie osobno prerejestrować benchmark żółtych kartek; czerwone odrębnie. Brak nowego niezależnego holdoutu; T15.7 forward i T15.8 real freeze pozostają bez zmian.

## Audyt przygotowania

- 259/259 testów syntetycznych i regresyjnych offline (58.606 s), 13 nowych testów T15.4B również w odtworzonym 39-file runner layout (2.673 s); bash syntax OK.
- 39/39 pinów SHA GitHub zweryfikowanych z dokładnymi commitami; runner blob również sprawdzony.
- Zmiany wyłącznie research/tests/docs, commit [skip ci]. Zero zapytań Soccer Data Pro, prywatnych zapisów, nowych trenowań, zmian produkcyjnych i PIT certification. Testy nie zastępują odczytu faktycznych danych właściciela.

## Komenda UserLAnd

```bash
(
  set -euo pipefail
  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=8b1bd020b991d15d95e87816ce6ee23cc7c8f534
  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT
  f="$d/run_t15_4b_pol_rolling_profiles_refresh.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_4b_pol_rolling_profiles_refresh.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"
  test "$(git hash-object "$f")" = \
    "d6e7cd55666771b0fca66be8e9ae08602232fff8"
  bash "$f" "$ref"
)
```

GitHub pobiera wyłącznie przypięty kod i testy, nie dane meczowe. Nie wykonuje się starego executora L. W przypadku STOP przesłać dokładny komunikat; nie usuwać markerów ani nie zmieniać guardów.

## Odbiór rzeczywistego odczytu właściciela — 27.12.2026 23:26 CET

**COMPLETE / OWNER_READ_ONLY_RUN_PASS** na podstawie przesłanego zrzutu UserLAnd, nie odczytu prywatnej bazy z sesji asystenta. 13/13 tests OK (41.007 s); `T15_4B_STATUS READ_ONLY_PROFILE_REFRESH_COMPLETE`. T15.3L complete/inventory verified, 607 backfill IDs, 918 history fixtures, 306 targets, 184/61/61, same 90/180/K10/5/10, both original SHA verified True, priors and targets unchanged True, observed history unchanged True. Zero prematch assignment certified; retrospective assignment both modes True. No provider calls/no private writes/no training/no PIT certification True.

### EVENT_PROXY, total (joint z etykietą)

| Field | Label | Old zero | New zero | Old J2/J5/J10/J20 | New J2/J5/J10/J20 |
|---|---:|---:|---:|---|---|
| fouls |225|87|79|183/127/53/0|184/128/54/0|
| yellow_cards |303|23|3|260/200/125/12|296/288/280/276|
| red_cards |306|22|3|263/203/126/12|299/292/283/279|

J oznacza liczebność targetów z etykietą i historycznym wsparciem co najmniej N, nie liczebność sędziów. Zero odnosi się do wszystkich 306 targetów. Yellow J20 = 276/303 (91.1%), red J20 =279/306 (91.2%); old/new yellow J10 +155, red J10 +157, fouls J10 +1. Profile fouls nie rozwiązują niedoboru historycznych stats w starszych sezonach.

Yellow joint N2/5/10/20 po refresh: DEV 178/173/167/163, VALID_DIAGNOSTIC 59/59/57/57, RESERVE_DIAGNOSTIC 59/56/56/56. OBSERVED_HISTORY: wszystkie targety zero history support w obu wersjach; brak przedmeczowej certyfikowanej obsady. Nie wolno traktować pokrycia EVENT_PROXY jako potwierdzonego PIT ani dowodu poprawy prognozy.

### SHA256 z terminala właściciela

- EVENT_PROXY: `10d9675a477345f3441191c786b64a84e3e4ddf5689196c94c73cd43efa8a7b8`
- OBSERVED_HISTORY: `675b811a67cd01cb859dad0b66b8669f0032639209235153b51f2f7b1b3303ca` (identyczna z T15.4)
- TARGET_IDENTITY: `ded7e3f297d012f57b1496293e4c29abea272fc95d89edd258fe058f0d0506b2`
- TARGET_LABEL: `f72d8480fa74deb4a13892484b78cdf43c5c048636c3f2b1da57845fe9450c36`

### Decyzja i rekomendacja

T15.4B zamknięty w zakresie read-only profile refresh, bez treningu i bez zmian produkcyjnych. T15.5/T15.6 zamrożone, wcześniejszy NO-GO fouls pozostaje; T15.7/8 bez zmian. Proponowany kolejny osobny krok T15.5B (robocza nazwa, warunek braku kolizji z rejestrem): prerejestracja i offline benchmark yellow cards, fixed target/splits/profile/label hashes, matched paired baseline vs referee, fit tylko na DEV z cutoff/maturity, VALID/RESERVE diagnostyczne (bez niezależnego holdoutu), Brier/LogLoss oraz NLL/MAE, żadnej optymalizacji progów na VALID/RESERVE. Dopiero po zgodzie na benchmark i odbiorze protokołu, bez nowych provider HTTP. RED oddzielnie (rzadkie zdarzenia), nie automatyczna promocja ani zmiana modeli. Dalsza walidacja prospektywna konieczna.
