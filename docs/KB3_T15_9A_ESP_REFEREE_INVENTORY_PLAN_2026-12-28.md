# T15.9A — La Liga: audyt natywnej historii sędziów i plan etapowy (28.12.2026)

**Stan:** CODE_READY / OFFLINE_TESTS_PASS / WAIT_OWNER_READ_ONLY_RUN. Żądanie właściciela: rozpocząć audyt i plan z dotychczasowych danych, bez nowych zapytań API dostawcy i zmian produkcyjnych. Nie jest to zezwolenie na pobieranie. T15.9A nie jest jeszcze zakończony: prywatny cache pozostaje na telefonie, a wyniku rzeczywistego odczytu jeszcze nie ma.

## Dowody znane przed audytem
- T15.2B1: natywna deklaracja coverage Soccer Data Pro dla ESP, po 380 finished i 380 team_stats w 2023/24, 2024/25, 2025/26 (1140 meczów). To deklaracja dostępności, nie lokalna kompletność.
- T15.2B2: po jednym natywnym meczu na sezon (`per_page=1`); T15.2B3a: trzy zaakceptowane natywne statystyki ESP, z czego dokładne sumy All=H1+H2 dla fauli 1, żółtych 3, czerwonych 3; T15.2B3b: 3 list/detail zgodne identyfikatory sędziów. Nie zakłada się żadnych dodatkowych zapisów bez odczytu.
- T15.2B4: 3 kandydatów ESP do powiązania między źródłami na podstawie nazw/czasu; brak zweryfikowanego crosswalk. Istniejące audyty PitchAPI ESP (1139/1140 indeksu, 1138 statystyk) nie są natywnym źródłem i nie są łączone. Brak PIT i certyfikowanej obsady przedmeczowej.
- T15.6/6B/6C POL: trzy zamrożone wyniki NO-GO, nie przenosi się parametrów, modeli ani historycznej skuteczności do La Liga. T15.7/8 POL pozostają oddzielne; T16/R13/P0 nietknięte.

## Wykonywany audyt
Jeden spójny snapshot SQLite `mode=ro` + query_only, bez klucza API, zapisu prywatnej bazy, pobierania lub treningu. Weryfikacja zamrożonego B3b (w tym łańcucha B1/B2/B3a i wcześniej zaakceptowanych prób) i natywnego katalogu; identyfikatory sezonów i meczów tylko z potwierdzonych danych. Inwentaryzacja już pobranych stron ESP ze scope metadata, kontroli raw/normalized/request/receipt/checkpoint, unikalności, czasu, finished, zgodności faz i identyfikatora sędziego. Oddzielnie: lokalne listy, statystyki i detale, dojrzałość 180 min, konflikty i faktyczne dokładne pary na każde pole. Wszelkie brakujące/mniej wiarygodne wartości nie są zastępowane zerami, nazwami ani danymi innego dostawcy. Nie publikuje prywatnych identyfikatorów i surowych danych. Raportuje rozkład sędziów z >=2/5/10/20 par na pole dla sezonów i całości.

## Plan wykonywany wyłącznie warunkowo — obecnie 0 autoryzowanych prób HTTP
1. Najpierw pełny natywny indeks 2025/26 (380 unikalnych finished). Jeżeli brak kompletu, wyliczenie wyłącznie niezapytanych stron limit=100 (4 strony, maksymalnie 4 GET + 1 świeża kontrola limitu = 5 prób, tylko jeśli brak wcześniejszych stron). Wcześniejszy pilot per_page=1 jest wykorzystywany, a nakładające się wiersze uzgadniane, nie traktowane jako nowy mecz. Niejednoznaczna historia list albo wcześniejsza nieudana strona blokuje plan, nie jest automatycznie ponawiana.
2. Dopiero po potwierdzonym komplecie indeksu: z góry ustalony najstarszy chronologiczny blok 27 meczów 2025/26, z istniejącymi danymi w pierwszej kolejności. Zaproponować tylko wcześniej niezapytane brakujące /stats; maksymalnie 27 GET + 1 kontrola limitu. Brak rozszerzania bloku w celu zastąpienia wykluczonych prób.
3. Po akceptacji statystyk w tym samym bloku, jeśli trzeba: tylko brakujące wcześniej niezapytane /detail, gdy istnieje co najmniej jedno dokładne dojrzałe pole i brak wiarygodnego ID sędziego. Oddzielne plan/review/approval, taki sam maksymalny limit. Jeżeli etap nie wymaga nowych zapytań, plan oddaje wynik do przeglądu.
4. Po pilocie ocenić realne pokrycie każdego pola i wielkość dodatkowej próby; nie zakładać, że wszystkie faule są dostępne, ani nie pobierać trzech sezonów dla samej kompletności. Dopiero po uzasadnieniu z danych rozważyć 2024/25, 2023/24, profile rolling ze shrinkage i odrębne benchmarki parowane; rzeczywiste timestampy obsady i forward freeze pozostają konieczne do oceny produkcyjnej.

Audyt liczy wspólne nierozwiązane próby/probes, zwykły guard historii i numeryczne headroom dla lokalnych 800 UTC/day i 30 rolling/min. Wcześniejsze zgody POL nie obowiązują dla ESP. Zabezpieczenia bez zmian. SHA256 planu wiąże historyczne kotwice, zakres, listy, wyniki audytu, budżet, blok i nierozwiązane wpisy. Aktualny limit dostawcy nieznany bez świeżej autoryzowanej kontroli. Każdy etap z HTTP wymaga odrębnego dokładnego przeglądu historii, bound executora i zgody właściciela po rzeczywistym raporcie T15.9A. Brak autoryzacji T15.9B w tym dokumencie.

## Odtwarzalność
19/19 nowych testów syntetycznych zaliczonych (7.426 s); weryfikacja read-only i braku sieci, deduplikacja, sprzeczności, brak powtórzeń, zależność etapów, mały blok, brak obcych danych. 21 historycznych plików z wcześniejszego runnera + 2 nowe pliki przypięte do blobów; bash -n OK. Runner commit `ff7311147fa63516f62758270918f94d27f84b1b`, blob `d1feaefc6b9c9bcc19a2a657a8f9af81431c38fa`. Nie twierdzimy, że testy lub rzeczywisty audyt zostały uruchomione na telefonie.

```bash
(
  set -euo pipefail
  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=ff7311147fa63516f62758270918f94d27f84b1b
  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT
  f="$d/run_t15_9a_esp_referee_inventory_plan.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_9a_esp_referee_inventory_plan.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"
  test "$(git hash-object "$f")" = "d1feaefc6b9c9bcc19a2a657a8f9af81431c38fa"
  bash "$f" "$ref"
)
```

Zapytania `gh api` pobierają pliki kodu z GitHub, nie są zapytaniami Soccer Data Pro. Oczekiwany raport `T15_9A_*` od tabeli sezonów przez support po proposed cap, plan SHA i status. `T15_9A_AUTHORIZED_HTTP 0` i `T15_9A_READ_ONLY_PASS ...`. W przypadku STOP nie przechodzić do wykonania ani nie rozluźniać guardów.
