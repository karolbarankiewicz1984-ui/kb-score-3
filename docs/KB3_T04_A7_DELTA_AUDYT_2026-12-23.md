# KB3 T04 — różnice dowodowe między A7 i późniejszymi audytami (23.12.2026)

**Stan: T04_PARTIAL_WAITING_LOCAL_A7_REPORT.** Odczyt zachowanych raportów i kodu zakończony. Nie rozpoczęto nowego eksperymentu, nie odczytano chronionego TEST, nie wykonano wywołań sportowego API, nie ponawiano żadnego workflow. P0 i R13 pozostają nietknięte. Ten dokument nie ustanawia nowych pinów modelu ani nie zmienia formalnego 15/29.

## 1. Źródła i granice dowodów

| Dowód | Co potwierdza | Czego nie potwierdza |
|---|---|---|
| [#191, 24.11](../data/audits/KB3_P2_NON_GOAL_COVERAGE_VERIFIED_2026-11-24.json), blob 3151f4092a028a65c52ec6bdbc789c49d4b1d3df, run 45417378956 | 7592 obserwacje ze znormalizowanej historycznej SQLite, 6 pól obu drużyn, żółte kartki 5805/7592 | Pierwotne okresy, 90 minut, first publication, operator |
| [#194, 27.11](../data/audits/KB3_P2_02_SOURCE_CONTRACT_AUDIT_2026-11-27.json), blob d288a7ba1dac54744aa5f67bfedc1dd997605c37 | Kontrakt, inwentarz 210 zaszyfrowanych archiwów, 1434 recheck kartek, 86 rozbieżności, brak first publication w recheckach | Nie był sam w sobie odszyfrowanym dowodem 90 minut; zgodność operatora nadal UNKNOWN |
| [#204](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/204), [rejestr operacyjny](KB3_ACTIVE_STATUS_AND_NEXT_ACTIONS_2026-11-24.md), [kod host cohort](../scripts/kb3_p2_host_cohort.py), blob 25ded4fff70289030c6b2400b869a52312a081f5 | A5/A6: 210 archiwów, 7335 wierszy w indeksie, 7329 dopuszczonych, 6 wykluczonych; cztery pola z obu stron z okresami All/FirstHalf/SecondHalf i addytywnością. Artifact host 15022277301, run 45616577224 | Nie certyfikuje definicji bukmachera, pierwotnego historycznego PIT ani pozostałych pól |
| [#205 — A7](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/205), [kod](../scripts/kb3_p2_native_retro_train.py), blob 7a770da6e2b59a767fb3e36eaf00624e66246ea4, odbiór 05.12 w rejestrze operacyjnym | 7329 = 5133 TRAIN / 1096 VALID / 1100 EVAL, 32 fity: 8 lig × corners, fouls, total_shots, ShotsOnTarget; Poisson i NB, suma home+away, parametry tylko z TRAIN, MAE i mean_count_nll. SHA256 rzeczywistego pliku A7_REPORT.json b196948ba89841802b017cb1700aadded53c63797144f242e6f9b047b115760a | To nie model rolling ani rozliczanie konkretnej linii; brak dowodu niezależnego przyszłego testu, Brier dla linii, PIT i zgodności operatora. Prywatne raporty pozostają u właściciela |
| [16.12 rolling](../data/pit_sidecar/historical_multistat/2026-12-16/run-49816880588-1-summary/ROLLING_AFTER_RECHECK.json), blob 50079bfd9df8e7118024d2a184674eda3bbdc013; [kod](../src/kb3_historical_feature_quality.py) | 9038 zindeksowanych finished, 7688 obserwacji, 1350 bez stats, 7264 żółte pary, 6841 zweryfikowanych xG, okna obu drużyn z faktycznych ostatnich N zakończonych spotkań. Core = total_shots/fouls/corners/yellow_cards | Core nie jest zestawem 4 pól A7 (SOT zamiast yellow). Brak oryginalnego czasu publikacji oraz niezależnego dowodu 90 minut dla wszystkich nowych rekordów. Z agregatów nie wynika przecięcie kohort |
| [macierz 23.12](KB3_BACKLOG_PO_AUDYCIE_REJESTROW_2026-12-23.md) i [rejestr](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md) | Historyczne zadania i stan R13/P0, ENG/POL osobne źródła, wcześniejsze walidatory i benchmarki | Nie jest nowym wynikiem treningu |

## 2. Delta liczebności (dwie migawki, nie zbiór różnic ID)

| Liga | 24.11 obserwacje | 16.12 obserwacje | Różnica liczników | 16.12 Core5/10/15 | 16.12 xG5/10/15 | A7 |
|---|---:|---:|---:|---|---|---|
| BEL | 733 | 744 | 11 | 566 / 482 / 420 | 202 / 67 / 17 | A7: 4 pola; dokładny split do odczytu |
| ESP | 1173 | 1188 | 15 | 917 / 740 / 596 | 407 / 146 / 64 | A7: 4 pola; dokładny split do odczytu |
| FRA | 951 | 962 | 11 | 690 / 557 / 457 | 211 / 56 / 13 | A7: 4 pola; dokładny split do odczytu |
| GER | 952 | 965 | 13 | 694 / 543 / 415 | 278 / 97 / 33 | A7: 4 pola; dokładny split do odczytu |
| ITA | 1111 | 1139 | 28 | 801 / 631 / 503 | 351 / 125 / 39 | A7: 4 pola; dokładny split do odczytu |
| NED | 969 | 972 | 3 | 783 / 664 / 556 | 266 / 97 / 34 | A7: 4 pola; dokładny split do odczytu |
| POL | 368 | 374 | 6 | 228 / 167 / 119 | 69 / 16 / 4 | A7: 4 pola; dokładny split do odczytu |
| TUR | 1055 | 1060 | 5 | 894 / 782 / 674 | 311 / 80 / 20 | A7: 4 pola; dokładny split do odczytu |
| UCL | 280 | 284 | 4 | 10 /  /  | 22 / 1 /  | Poza A7 |
| Razem | 7592 | 7688 | +96 | 5583 / 4566 / 3740 | 2117 / 685 / 224 | 7329 w 8 ligach, nie dodawać UCL |

W obu migawkach pola fouls/corners/total shots/SOT miały komplet par obu stron (7592 i 7688). Żółte kartki: 5805→7264 (+1459 licznikowo), niekompletne 1787→424; recheck 16.12 odzyskał 1365 żółtych w swoim zakresie, 86 konfliktów. Nie utożsamiać przyrostu liczników z dokładnym nowym zbiorem meczów albo odzyskaniem identycznych ID. Brak PIT nie znika po rechecku. NED miało 337 rechecków kartek (15 konfliktów), TUR 187 (10 konfliktów), oba zakresy bez dowodu pierwszej publikacji.

## 3. Sezony 16.12 — obserwowane stats / zindeksowane finished

| Liga | 2023/24 | 2024/25 | 2025/26 | 2026/27 (migawka) |
|---|---|---|---|---|
| BEL | 75/311 | 312/312 | 313/313 | 44/126 |
| ESP | 378/379 | 380/380 | 380/380 | 50/162 |
| FRA | 306/306 | 306/306 | 306/306 | 44/126 |
| GER | 306/306 | 305/305 | 306/306 | 48/117 |
| ITA | 335/380 | 380/380 | 380/380 | 44/150 |
| NED | 309/309 | 309/309 | 309/309 | 45/142 |
| POL | — | — | 306/306 | 68/160 |
| TUR | 379/379 | 341/341 | 306/306 | 34/135 |
| UCL | 1/125 | 101/189 | 180/189 | 2/108 |

Mianownik to **indeks raportu**, nie dowód pełnego oficjalnego terminarza ligi. NED 927/927 i TUR 1026/1026 w trzech historycznych sezonach; braki obserwacji w bieżącym sezonie wynoszą odpowiednio 97 i 101 w tej migawce. Nie stanowi to polecenia pobrania 198 meczów. Niepowiązane dane POL Soccer Data Pro (2023/24–2026/27, R11f) nie wchodzą do tego mianownika, ENG też nie. Nie sumować różnych dostawców.

## 4. Lista wyjątków i decyzja

| Obszar | Status | Konkretny brak / decyzja |
|---|---|---|
| A7 wszystkie osiem lig | VERIFIED — odbiór rejestrowy | Dokładne per-liga TRAIN/VALID/EVAL i przypięte lokalne powiązanie raportu — UNKNOWN; wąski odczyt poniżej. Nie trenować jeszcze raz. |
| NED/TUR historyczny native | VERIFIED zakres A7; VERIFIED pokrycie indeksu 3 sezonów | #129 walidator NED/BEL; #162 last5; #163 pilot NED/POL i crosswalk; #186 guard TUR zostały już zintegrowane, wg kontroli antyduplikacyjnej z rejestru. Nie powtarzać kodu ani pełnego pobierania. Potrzebne wyłącznie per-scope/season porównanie prywatnych ID z A7 i nowszym źródłem, dowód okresu dla przyrostu, dokładny rolling cohort w odpowiednich splitach bez nowego fitu. |
| ESP/GER/FRA/ITA | VERIFIED wykonane badania #233/#235/#236/#237 | Rolling count już ocenione, 8 konfiguracji R13 przypiętych w #249, 230/230 poprzedników (173 nowe, 57 reuse). Nie ponawiać benchmarków. Ongoing naturalne settlementy, nie promocja. |
| BEL | VERIFIED A7 i migawki | Luka terminarza/stats i pełne okna z raportu, nie wolno wnioskować o nowym eksperymencie tylko z pokrycia. |
| POL | VERIFIED A7 PitchAPI; osobny R11f | Historyczny R11f odebrany; POL phase A discovery/audit 23.12, prospektywny kandydat dopiero 29.01.2027, brak freeze i settlement. Nie mieszać providerów ani ponawiać phase A. |
| ENG | VERIFIED zakończony #243, NO-GO | Native 1140/1140, ale odrębny brak dowodu All i dokładnych połów w tym samym payloadzie; scope/manifest niekompletne. Chroniony ENG TEST nietknięty. Nie ponawiać benchmarku. |
| UCL | VERIFIED migawka; poza A7 | Wąskie pełne okna Core (10/0/0). Nie dopisywać fitów A7 i nie wymuszać modelu. |
| Yellow, red, xG, inne pola | BLOCKED dla wniosku A7 | A7 nie pokrywa kartek ani xG. Potrzebne odrębne kontrakty semantyki/clock, nie automatyczny rerun. |
| 90 min/native, operator, PIT | BLOCKED dla produkcyjnej promocji | Zachować dowód A6 w jego własnej kohorcie; nie rozciągać go na nowe obserwacje, operatora, historyczne pierwsze publikacje i kursy. |
| Porównanie dokładnych ID i chronologicznych splitów | UNKNOWN | Agregaty nie zastępują przecięcia zbiorów; prywatny odczyt, potem jedynie agregat wyjątków, bez raw/identyfikatorów. |

## 5. Wąski odbiór A7 u właściciela (druga sesja UserLAnd)

Poniższy skrypt nie dotyka ksiąg, klucza ani surowego cohort, nie importuje kodu modelu. Odczytuje konfigurację wyłącznie w celu odnalezienia dwóch istniejących raportów; sprawdza pin pliku, powiązanie raportów, flagi, unikalność i zgodność liczników. Nie wypisuje parametrów, metryk, ścieżek, identyfikatorów, sekretów. Zakładamy istniejące ścieżki z konfiguracji P0, w razie różnicy przerwać i ustalić pochodzenie — nie generować raportu ponownie. PASS oznacza jedynie agregaty powiązane z zachowanym raportem, nie zamknięcie całego T04.

```bash
python3 - <<'PY'
import json, hashlib
from pathlib import Path

def need(ok, code):
    if not ok:
        raise SystemExit("T04_STOP_" + code)

try:
    cfg = json.loads((Path.home() / "KB3/private/A89_P0_CONFIG.json").read_bytes())
    raw = Path(cfg["a7_report"]).expanduser().read_bytes()
    c = json.loads(Path(cfg["cohort_report"]).expanduser().read_bytes())
    a = json.loads(raw)
    need(hashlib.sha256(raw).hexdigest() ==
         "b196948ba89841802b017cb1700aadded53c63797144f242e6f9b047b115760a",
         "A7_FILE_PIN_MISMATCH")
    need(a["schema"] == "kb3-p2-native-retro-fit-v1" and
         c["schema"] == "kb3-p2-host-bound-candidate-report-v1" and
         a["cohort_sha256"] == c["private_cohort_canonical_sha256"],
         "COHORT_BINDING_MISMATCH")
    need(a["source"] == "PITCHAPI_NATIVE_COUNTS" and
         a["research_only"] is True and a["retrospective_only"] is True and
         a["provider_api_calls"] == c["provider_api_calls"] == 0 and
         all(a[k] is False and c[k] is False for k in
             ("historical_pit_proven", "bookmaker_compatibility_proven",
              "settlement_eligible")) and a["roi"] is None and a["odds"] is None,
         "SCOPE_FLAGS")
    scopes = "BEL ESP FRA GER ITA NED POL TUR".split()
    fields = ("corners", "fouls", "total_shots", "ShotsOnTarget")
    parts = ("RETRO_TRAIN", "RETRO_VALIDATION", "RETRO_EVALUATION")
    expected = dict(zip(parts, (5133, 1096, 1100)))
    need(a["split_counts"] == expected and
         c["eligible_candidate_fixtures"] == 7329 and
         {k:v["fixtures"] for k,v in c["split"].items()} == expected,
         "GLOBAL_SPLIT")
    fits = {}
    for f in a["fits"]:
        key = (f["scope"], f["native_field"])
        need(key not in fits and f["side"] == "total", "DUPLICATE_OR_SIDE")
        n = (f["train_n"], *(f["metrics"][p]["n"] for p in parts[1:]))
        need(all(type(v) is int and v >= 0 for v in n), "COUNT_INVALID")
        fits[key] = n
    need(set(fits) == {(s,f) for s in scopes for f in fields}, "FIT_COVERAGE")
    rows = {}
    for s in scopes:
        n = fits[s, fields[0]]
        need(all(fits[s,f] == n for f in fields) and
             sum(n) == c["per_scope"][s], "SCOPE_COUNTS")
        rows[s] = n
    need(set(c["per_scope"]) == set(scopes) and
         tuple(sum(n[i] for n in rows.values()) for i in range(3)) ==
         (5133, 1096, 1100), "TOTAL_COUNTS")
    print("A7_COUNTS SCOPE TRAIN VALID EVAL TOTAL")
    for s,n in rows.items():
        print(s, *n, sum(n))
    print("T04_A7_AGGREGATE_READ_ONLY_PASS")
except (OSError, KeyError, TypeError, ValueError, AttributeError):
    raise SystemExit("T04_STOP_REPORT_UNAVAILABLE_OR_INVALID") from None
PY
```

Kontrola przed przekazaniem: składnia oraz trzy przypadki syntetyczne PASS (poprawne liczniki, niezgodność per_scope, niezgodność pinu); nie jest to test na rzeczywistym raporcie właściciela.

Oczekujemy ośmiu wierszy i markera T04_A7_AGGREGATE_READ_ONLY_PASS. Następnie uzgodnić konkretne sezony/ID i okresy (wyłącznie lokalnie, bez nowych zapytań i bez fitu), dopisać wyjątki i decyzję o następnym eksperymencie; T10 i T11 zależą od T04. Nie oznaczać całego T04 ukończonym bez tych dowodów. T01/T02 równolegle wyłącznie naturalny odczyt, bez ingerencji w P0/R13.
