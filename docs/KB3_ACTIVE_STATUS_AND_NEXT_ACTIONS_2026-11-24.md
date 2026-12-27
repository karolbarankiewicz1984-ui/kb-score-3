# KB Score 3.0 — aktywny rejestr działań i zabezpieczenie przed duplikatami

**Aktualizacja decyzji właściciela 23.12.2026:** [Step17/T06: 7 zamiast 8 niezależnych tygodni ISO](KB3_T06_STEP17_SEVEN_WEEK_POLICY_2026-12-23.md). Minimum 100 wspólnych meczów, realne parowane CI95, zgodność prognoz/freeze, Gate16 i pełny benchmark pięciu silników oraz zakaz automatycznej promocji pozostają. Historyczne wpisy 8 tygodni dokumentują dawną politykę; nie stosować ich jako aktualnej instrukcji. Odrębne protokoły R13 i rynków count pozostają bez zmian.

## 27.12.2026 — T15.7B odebrany, kolejka badawcza

[Roadmap rozwoju sędziów i kolejne działania](KB3_T15_REFEREE_ROADMAP_AND_NEXT_ACTIONS_2026-12-27.md) oraz [główny rejestr rozbudowy](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md) aktualne po ustaleniach z właścicielem. T15.7B owner read-only PASS 94/94 (10:59 CET), 0 rzeczywistych obsad/calls/freeze, korekta test-only domykania połączeń lokalnie PASS (nie nowy odczyt telefonu). T15.7C/D czeka na okna prospektywne styczeń i odrębne zgody; nie uruchamiać teraz. Rekomendowany niezależny etap T15.3E tylko read-only delty starszej historii POL dla kartek, jeszcze nie rozpoczęty. Pozostałe tory: T16.9 decision/eligibility, T17 read-only evidence kursowe, istniejący monitoring T16.4 TRAIN80. T16.10 backend verified na urządzeniu 26.12, UI/ciągłość nadal do odbioru. P0/R13/Step17/M0/Watchdog bez restartu, pobrania ani zmian; najnowszy rzeczywisty stan operacyjny nie jest weryfikowany w tym dokumentacyjnym wpisie. Formalne bramki i championowie bez zmian. Nie dodano żadnej automatyzacji ani zgody API.

## 20.12.2026 — aktualna kolejka rozbudowy i odbiór R13

Właściciel wymaga sekwencyjnego wykonania etapów i wpisu po każdym odbiorze, także przy BLOCKED/NO-GO. [W aktualnym rejestrze rozbudowy](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md#aktualny-plan-dalszych-prac--20122026-europewarsaw) dopisano 18 kroków z kryteriami PASS, stanem prac i standardem wpisów (commit [39b3ad0](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/39b3ad07c2bcfcb007b47d0e6de82e584f8aaefe)). To nie zastępuje planu 29 kroków.

R13 #249 (badawczy, oddzielny od produkcji): screen 12:01 CET — 26 wierszy rynku/12 spotkań faktycznie zamrożonych; screen 12:30 CET — 26/26 zweryfikowanych, wszystkie NOT_MATURE, brak dojrzałych braków, 0 nowych rozliczeń, `R13_CYCLE_READY`, 15 zachowanych archiwów. Pierwszy cykl PASS, rzeczywiste dojrzałe rozliczenie i działanie pętli godzinowej jeszcze niepotwierdzone. Następny krok 01: sprawdzić naturalny cykl, świeżość Step17, pierwszy dojrzały wynik i bezpieczne ponowienie; osobno odbiór otwartych kwestii R00 bez powtarzania migracji/backupów. Następny niezależny etap badawczy ENG (dowód okresu, nie ponawiać 1140/1140 historycznych odczytów i zakończonego #243). Żadnej zmiany produkcyjnego writera, TOP, modeli, harmonogramów, budżetów, chronionego ENG TEST ani GATE. Sam wpis nie uruchamia workflow ani GET.

## 16.12.2026 — rejestr rozbudowy modeli, TOP i źródeł danych

Utworzono [osobny rejestr rozbudowy KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md): stan danych, proponowane eksperymenty, dziennik decyzji, porównanie płatnych API i kryteria odbioru. Najpierw wykorzystać dotychczasowe dane i dokończyć odbiór rozliczeń; rozważyć pilotaż Soccer Data Pro dla braków historycznych (zwłaszcza Ekstraklasa), sędziów i absencji oraz PitchAPI Data wyłącznie w razie potrzeby eksportu hurtowego. Prawdziwe kursy Superbet/STS wymagają osobnego potwierdzenia pokrycia przez dostawcę. Bez zakupu, zmiany kluczy, budżetów, kodu, TEST, GATE ani writera Android. Nowe modele i TOP najpierw eksperymentalnie; przed pracą sprawdzać rejestry pod kątem duplikatów.

## 16.12.2026 — P1 Step14 C, obsługa powtórnego zapisu (PR #227)

[Run 49843673791](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49843673791) 16.12 17:16 CET zakończył się APPEND_ONLY_DATE_ALREADY_CAPTURED. Main już zawierał poprawny receipt z 16.12 01:28:30.758139 UTC (230 przyszłych pozycji), dlatego ponowny GET był zbędny. [#227](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/227), merge `a9eefd6bb3235d96ec57e835f9e507be284485af`: preflight sprawdza checksum, źródło/schemat, dobę UTC i kompletność target-free, zachowuje oryginalne bajty, przy poprawnym rekordzie zero HTTP; nieprawidłowy rekord nadal hard fail. Konflikt w store_once nadal chroniony. Push/PR tylko testy, naturalny harmonogram/manual na main bez zmiany crona; uprawnienia write tylko dla live job. 7/7 testów lokalnych + test na rzeczywistym receipt bez HTTP; [CI PR 49868992946](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49868992946) SUCCESS, live skipped. Odbiór naturalnego cyklu nadal otwarty. Bez zmiany modeli, TEST, GATE14/16/17, kluczy, budżetów i writera Android.

**M0:** powiadomienia z 15.12 i 16.12 o GH001 (100.36 / 103.10 MB) poprzedzały aktywację prywatnego magazynu z 16.12 08:08 CET. Manifest nadal zweryfikowany; nie powtarzać seed/aktywacji. [Run 49700411076](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49700411076) zachował nieprzeterminowany zaszyfrowany artifact 16954477803 (wygaśnięcie 15.01.2027 02:19:44 UTC); konieczna kontrola przyrostów 16.12 i ewentualne uzgodnienie bez ponownego płatnego capture, nie zakładać że odzysk z 15.12 obejmuje również ten run. Pierwszy naturalny zapis/odczyt po migracji nadal do odbioru.

## 16.12.2026 — odbiór częściowy panelu Android 09:59 CET

Zrzut właściciela: widok 31 meczów/124 zapisów rynku, karty mobilne A8/A9, polska nazwa ligi, Poisson/Neg. bin., progi, prawdopodobieństwa i zegar freeze działają. Nadal widoczne natywne ID drużyn zamiast nazw. Nie uznawać pełnego odbioru panelu. Istniejący generator scripts/kb3_owner_native_team_map.py odczytuje zweryfikowany lokalny cache i klucz właściciela bez nowych zapytań API; należy zmierzyć pokrycie nazw i przeładować wyłącznie sesję kb3-ui-p0 z --teams, zachowując pozostałe argumenty. Nie restartować kb3-p0, nie zmieniać ledgera ani nie powtarzać aktualizacji #226. Jeżeli źródło nie zawiera nazw, nie zgadywać i pozostawić brak jawny.

## 16.12.2026 — pierwszy COMPLETE po #226, zachowanie danych PASS

Zrzut właściciela 09:55 CET: HEAD 61b6cb5024ba2101491c1097aa83635359a1d10e, kb3-p0 od 08:44 CET, kb3-ui-p0 nadal od 11.12. Ostatni COMPLETE 07:44:18 UTC, heartbeat active/IDLE 08:55:10 UTC, synchronization_error=null, archive_only=false. 636 frozen / 364 settled / 272 pending, w tym 144 bez statystyk, 4 bez potwierdzenia zakończenia, 124 przyszłe; >72h 52 rynki/13 meczów. Oba inventory SHA identyczne z poprzednim zweryfikowanym handoff (freeze 5331164285d79d19d7715e4a0ebc0cb1ca8eba74d61c350374b1ef876d3fd70a; settlement f2bdadc6d399933d705554d372e2908c3c0e7ae100640e9e56ddfba630de9a1e). Odbiór zachowania historii PASS. Source artifact 16956615877. Step17 publication enabled=true, published_for_current_utc_day=true, last_published_day=2026-12-16, last_published_at_utc=null: zgodność doby starego znacznika, nie dowód nowego uploadu po #226 ani odbioru naturalnego runu. Nie wymuszać ponownej publikacji przez usuwanie znacznika; zweryfikować następny naturalny cykl i metadane. Continuity since=2026-12-16T07:44:18.518932Z, complete_cycles=1, observed_seconds=0, INSUFFICIENT_OBSERVATION. Od ostatniego COMPLETE do heartbeat ok. 71 min czasu ściennego, przyczyna odstępu nieustalona; kolejna diagnostyka wymagana. 48h najwcześniej 18.12 08:44 CET pod warunkiem rzeczywistych 172800 s i braku resetu. Panel nadal stara sesja; odbiór nazw i odświeżenia osobno, bez restartu writera. Nie powtarzać aktualizacji, backupu ani aktywacji magazynu. GATE16/GATE17 PENDING.

## 16.12.2026 — backup i aktualizacja Android A8/A9, odbiór startu

Zrzut właściciela z 08:55 CET potwierdza KB3_BACKUP_OK i KB3_UPDATE_OK. Zweryfikowany eksport handoff: 636 frozen / 364 settled / 272 pending, freeze_inventory_sha256 5331164285d79d19d7715e4a0ebc0cb1ca8eba74d61c350374b1ef876d3fd70a, settlement_inventory_sha256 f2bdadc6d399933d705554d372e2908c3c0e7ae100640e9e56ddfba630de9a1e, handoff_sha256 f46534954214fd48959cd2ca0a28d6d6244d366731ca5a26970a8349319ed51c. Source artifact 16956615877, source_host_utc 16.12 02:36:25 UTC. Kopia konfiguracji i stan pozostały lokalnie; nie ujawniano danych prywatnych. Checkout zmieniono z #216 na przetestowane [#226 / 61b6cb5](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/61b6cb5024ba2101491c1097aa83635359a1d10e), start istniejącego writera potwierdzony przez tmux (kb3-p0 python). Ostrzeżenie detached HEAD nie przerwało operacji. **Nie powtarzać backupu ani aktualizacji.** Wymagany kolejny --diagnose: COMPLETE po aktualizacji, brak błędów, porównanie liczników i hashy z backupem, bieżąca doba publikacji Step17 i continuity.since. Jeśli liczniki wzrosły, porównanie wcześniejszych wierszy z handoff, a nie samo porównanie hashy. Panel mógł zachować wcześniejszy proces tmux, zatem odbiór odświeżonej wersji i nazw drużyn pozostaje osobno; przed ewentualnym restartem panelu zachować istniejące argumenty. Test 48h dopiero po nowym COMPLETE i potwierdzonym początku ciągłości. Pierwszy naturalny Step17 oraz cykl M0 z prywatnego magazynu nadal do odbioru. Bez zmian modeli, kluczy, limitów lub harmonogramów. GATE16/GATE17 PENDING.

## 16.12.2026 — odbiór aktywacji M0 na Androidzie i stan przed aktualizacją A8/A9

**M0 PRIVATE STORAGE ACTIVATED — odbiór właściciela i niezależny odczyt main PASS.** Zrzut z 08:08 CET potwierdza RECONCILE_PASS, SEED_READBACK_PASS, 450 cech / 172 prognozy / 169 rozliczeń / 3 oczekujące, ustawienie istniejącego sekretu i zmiennej autoryzacji oraz wznowienie czterech wcześniej aktywnych workflow. Końcowy komunikat KB3_M0_PRIVATE_STORAGE_ACTIVATED. [Commit 03a93a4](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/03a93a42048e8fbc644d30c1c36d1892d67d0199) o 07:07:54 UTC i [manifest](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/main/data/forward_m0/kb3_forward_m0.manifest.json) odczytano niezależnie; schema kb3-private-sqlite-v1, SHA256 odtworzonej bazy bd5b5e3df93d854fabfeec4f82fbdb7c11850af47e636d9e0c391dfab03afbe7. Nie powtarzać odzysku, seed ani aktywacji. Pierwszy naturalny zapis/odczyt Actions po przełączeniu pozostaje do odbioru; nie uruchamiać dodatkowego płatnego cyklu. Bez zmian kluczy, modeli i budżetów.

**A8/A9 — ostatni dowód właściciela 05:55 CET.** Rewizja a1835fa09332e32ced17ff9e41c21c16a1425bfa (#216), obie sesje tmux, worker active/IDLE, ostatni COMPLETE 04:33:39 UTC, synchronization_error=null, archive_only=false. Source artifact 16956615877 (16.12 02:36:25 UTC). 636 frozen / 364 settled / 272 pending, w tym 144 FINISHED_STATS_UNAVAILABLE, 4 FINISH_NOT_CONFIRMED, 124 FUTURE_FIXTURE. Zaległości >24h 144 rynki/36 meczów, >48h 132/33, >72h 52/13. Względem odczytu 15.12: +88 freeze, +28 settlement, +60 pending; nie jest to dowód zachowania każdego wiersza. Ciągłość 6 pełnych cykli, 18048 sekund, INSUFFICIENT_OBSERVATION. Nie przypisywać tych przyrostów niewdrożonemu #226.

**Następny krok:** wyłącznie Android. Najpierw aktualna diagnostyka i znacznik publikacji kolejki bez danych prywatnych. Po potwierdzeniu IDLE i zatrzymaniu jedynego writera wykonać istniejący eksport handoff z weryfikacją integralności i SHA oraz prywatną kopię JSON. Następnie kontrolowana aktualizacja do przetestowanego merge [#226](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/61b6cb5024ba2101491c1097aa83635359a1d10e), którego post-merge CI Step17 49723349487, P2 49723349500 i magazyn 49723349457 są SUCCESS. Zachować stan i A7, użyć istniejącej procedury startowej, sprawdzić publikację bieżącej doby i panel. Po udanym pełnym cyklu rozpocząć nowe okno 48 h. Nie przełączać hosta na Windows ani VPS. GATE16/GATE17 nadal PENDING; 15/29 formalnie.

## 16.12.2026 UTC — Step17 na granicy doby i odbiór aktywacji SQLite

**Wykonane i zweryfikowane.** Sprawdzono scalone PR #208–225 oraz aktualny `main` `3bcf4212d20e184784e44dd013dac9a9212c9e86`. W sprawie kolejki obowiązują mechanizmy z #213, #214, #216, #218, #220 i #222. Dla bazy potwierdzono #219 `8f30b41a0219073ba3ce94083da6bcdd7e114ac9`, #222 `d97dd9cc2d8c3b47de74be1892e4bcc8ab9f6542` i #225 `a638acb3b1801c96410dd9ba93696c3a575cd1af`.

- **Step17.** Run `49702889092`, attempt 1, GitHub utworzył i uruchomił 16.12 o 02:35:43 UTC. Job live zaczął się 02:36:03 UTC, rezerwacja `kb3-step17-attempt-2026-12-16` wskazuje `63a8af2f8ece2a714ad3ea4852845ad9b0c2c3c7`, obserwacja ma czas 02:36:23.653109 UTC. Sekret był obecny, priorytet włączony, budżet 33. Raport ma 31/33 wywołań, 197 zweryfikowanych meczów xG, +7 obserwacji, 8/8 lig i `UTC_DAY_MISMATCH`, requested=0, attempted=0. SHA-256 receipt `c6d0285a9adfe3ad806592c62823070c4c2c82d4f222f728ca4bed571c1c83b1`. [Log live](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49702889092/job/153104425541) · [Receipt](../data/pit_sidecar/step17_native_xg_eight/2026-12-16/XG_READINESS_RECEIPT.json)
- **Przyczyna bezpośrednia.** Do Step17 trafił sekret z polem `day` różnym od 16.12 UTC. Rezerwacja i odczyt odbyły się tej samej doby. Wcześniejsze runy były tworzone o różnych porach UTC, m.in. 13.12 o 22:09:58, 15.12 o 02:33:41 i 16.12 o 02:35:43. Porównanie z deklaracją crona 06:41 UTC nie wskazuje czasu emisji konkretnego planowanego zdarzenia. GitHub zamraża sekret repo przy kolejkowaniu runu. Późniejszy upload kolejki obsłuży następny run. [Semantyka sekretów GitHub](https://docs.github.com/en/actions/reference/security/secrets#when-github-actions-reads-secrets)
- **Watchdog.** O 03:42:07 UTC potwierdził obecność źródła i artefaktu 16956615877. `SOURCE_AVAILABLE`, 31 wywołań capture, `dispatch_performed=false`, 0 wywołań dostawcy z watchdog. Wykrywa dostępność źródła, więc obecność receipt z pustą kolejką nie powoduje ponowienia. [Run 49712131451](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49712131451)
- **Wymagane dalsze dane.** Log i receipt nie ujawniają dnia sekretu ani powodu, dla którego aktualna partia nie była w GitHub przed 02:35:43 UTC. Odczyt metadanych sekretu z integracji zwrócił 403. Ostatni dostępny dowód z telefonu jest z 15.12, przed incydentem. Potrzeba znacznika lokalnej publikacji i ewentualnego logu telefonu z okna wokół północy do chwili kolejkowania, aby odróżnić zawieszenie, zatrzymanie, błąd `gh`, przesunięcie zegara i ręczną publikację. Dzisiejszy `updated_at` pozwala ocenić ostatnią zmianę. Przy późniejszej aktualizacji nie dowodzi stanu w chwili incydentu.

**Kod zweryfikowany offline, wymaga wdrożenia na telefonie.** Commit `0ea369c710409908ae920d8d653844448a7ea2ba` rozdziela godzinny cykl i publikację w istniejącej pętli z heartbeat co 15 s. Gdy pracujący UserLAnd przekroczy północ, aktualna kolejka powstaje z ostatniego zweryfikowanego COMPLETE, z przeliczeniem kwalifikacji na aktualny czas. Raport musi mieć mniej niż 3 h, źródło mniej niż 36 h. Po błędzie `gh` ponowienie najwcześniej po minucie, ponownie z kontrolą świeżości. Po restarcie publikację poprzedza normalny pełny cykl. Potwierdzony znacznik zawiera dobę, hash i lokalny UTC zakończenia zapisu. Deduplikacja porównuje dobę i SHA partii. Cofnięcie zegara poza dobę ostatniego znacznika wstrzymuje publikację. Step17 zachował ścisłe dopasowanie doby. Odrzuca też brak czasu zweryfikowanego źródła, wiek źródła co najmniej 36 h, źródło starsze od ostatniej obserwacji i datę źródła z przyszłości. Ręczny eksport jest ograniczony do bieżącej doby UTC. Rezerwacja, budżet 33, triggery rozliczeń i harmonogramy GitHub oraz pełnego cyklu zachowano. Jeżeli telefon śpi w chwili kolejkowania lub upload kończy się po kolejkowaniu, nie ma gwarancji odczytu aktualnej partii w tym runie.

**Testy.** 408 testów offline PASS w 32,218 s. Testy symulują przejście UTC przy aktywnym heartbeat, timeout i ponowienie, restart z istniejącym znacznikiem, opóźniony Step17 oraz przedawniony raport po pauzie nawet przy powolnym zegarze monotonicznym. Sprawdzono ścieżkę z potwierdzoną tożsamością meczu, odrzucanie starej lub nieudokumentowanej partii i rezerwację przed pierwszym zapytaniem po północy. GATE16 i GATE17 pozostają PENDING. Nie uruchomiono przechwytywania PitchAPI ani odzysku ZIP. W czterech lokalnych próbach z atrapami Git, gh i Pythona sprawdzono prawidłowe wznowienie workflow, błąd wznowienia, niepewny wynik push i istniejący wskaźnik ukryty przez sparse checkout. Każda próba sprawdziła kod wyjścia i warunki komunikatu sukcesu.

[PR #226](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/226) · pierwsza seria CI PASS dla [Step17](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49723034666), [P2](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49723034646), [QA na istniejących danych](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49723034632) i [magazynu](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49723034620). Zadanie Step17 live pominięte.

### UserLAnd — odczyt bez sekretów

Uruchom w istniejącej instalacji. Wklej wynik, jeśli ustalamy przyczynę historyczną lub odbieramy wdrożenie. Czas modyfikacji pliku jest przybliżonym lokalnym śladem dla starszych wersji.

```bash
(
  set -e
  unset GH_TOKEN GITHUB_TOKEN
  cd "$HOME/KB3/code/settlement-p0"
  date -u '+%Y-%m-%dT%H:%M:%SZ'
  git rev-parse HEAD
  "$HOME/KB3/venv/bin/python" - "$HOME/KB3/native-cycle" <<'PY'
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

state = Path(sys.argv[1])
for name, fields in {
    "step17-queue-published.json": ("day", "published_at_utc"),
    "worker/heartbeat.json": ("phase", "as_of"),
    "last-attempt.json": ("status", "as_of"),
}.items():
    path = state / name
    if path.is_file():
        value = json.loads(path.read_bytes())
        updated = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        print(name, json.dumps({**{k: value.get(k) for k in fields}, "file_mtime_utc": updated}))
    else:
        print(name, "MISSING")
PY
  gh api repos/karolbarankiewicz1984-ui/kb-score-3/actions/secrets/KB3_STEP17_SETTLEMENT_BATCH --jq .updated_at
)
```

### UserLAnd — aktualizacja jedynego writera A8/A9

Po scaleniu i zielonym CI. Poczekaj na IDLE i zatrzymaj poprzedni proces `Ctrl+C` w sesji `kb3-p0`. Poniższy blok wymaga zamkniętej sesji. Odświeża istniejący checkout kodu, odkłada prywatną kopię JSON i przypina nowy SHA. W razie zatrzymania na kontroli konfiguracji nie uruchamiaj drugiej instancji. Po wznowieniu sprawdź znacznik publikacji powyższym blokiem i następny naturalny receipt.

```bash
(
  set -euo pipefail
  umask 077
  cd "$HOME/KB3/code/settlement-p0"
  ! tmux has-session -t '=kb3-p0' 2>/dev/null || { echo 'Zatrzymaj poprzednią sesję kb3-p0 przed zmianą kodu.' >&2; exit 1; }
  [[ -z $(git status --porcelain --untracked-files=no) ]]
  kb3_old=$(git rev-parse HEAD)
  kb3_config="$HOME/KB3/private/A89_P0_CONFIG.json"
  kb3_py="$HOME/KB3/venv/bin/python"
  git fetch --filter=blob:none origin main
  kb3_new=$(git rev-parse FETCH_HEAD)
  git merge-base --is-ancestor 0ea369c710409908ae920d8d653844448a7ea2ba "$kb3_new"
  "$kb3_py" - "$kb3_config" "$kb3_old" <<'PY'
import json
from pathlib import Path
import sys
path, old = Path(sys.argv[1]), sys.argv[2]
value = json.loads(path.read_bytes())
if value.get("code_sha") != old:
    raise SystemExit("Kod i konfiguracja wskazują różne rewizje")
if not (value.get("step17_publish_with_gh") is True or value.get("step17_secret_token_file")):
    raise SystemExit("Publikacja Step17 jest wyłączona w konfiguracji właściciela")
PY
  git switch --detach "$kb3_new"
  "$kb3_py" - "$kb3_config" "$kb3_new" <<'PY'
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

path, revision = Path(sys.argv[1]), sys.argv[2]
raw = path.read_bytes()
value = json.loads(raw)
backup = path.with_name(path.name + ".before-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
with backup.open("xb") as stream:
    stream.write(raw)
value["code_sha"] = revision
with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
    json.dump(value, stream, indent=2)
    stream.write("\n")
os.replace(stream.name, path)
PY
  bash scripts/kb3_userland.sh
)
```

### UserLAnd — aktywacja prywatnego magazynu M0 po kontroli

**Wymaga działania właściciela.** Na sprawdzonym main wskaźnik jest nieobecny. SHA bazy `8f28216dcba43b05118f57a9cf354e38f7a689527786eb8e56886b3fb817a3d9`. Integralność i FK OK, 447 cech, 169 prognoz zgodnych z dowodami, 169 rozliczeń. Źródło i delta z 8aeb00f8 sprawdzone ponownie. Repo prywatne pozostaje niedostępne dla integracji. Poprzedni backup/odzysk weryfikowano według wpisu właściciela. Gotowy seed uzgadnia wyłącznie do **450/172/169/3** po kontroli pinów plików istniejących na telefonie. Realną autoryzację, weryfikację obu obrazów i odczyt bloków wykona telefon. Wynik emitowany jest po potwierdzeniu wskaźnika i wznowieniu workflow. Skrypt zatrzyma się również, jeśli wskaźnik jest już w drzewie Git mimo sparse checkout. Do aktywacji używa lokalnej sesji `gh` i osobnego ograniczonego tokenu wpisanego w ukrytym polu. Nie pobiera ZIP i nie powtarza odzysku. A8/A9 korzysta z osobnej bazy i pozostaje na Androidzie.

```bash
(
  set -euo pipefail
  umask 077
  read -erp 'Katalog wcześniejszego odzysku zawierający capture.zip i original/: ' kb3_recovery
  kb3_recovery=$(cd "$kb3_recovery" && pwd -P)
  [[ -f "$kb3_recovery/capture.zip" && -f "$kb3_recovery/original/kb3_forward_m0.sqlite" ]]
  kb3_work=$(mktemp -d "$HOME/KB3/private/m0-activate.XXXXXXXX")
  git clone --depth 1 --filter=blob:none --sparse --branch main \
    https://github.com/karolbarankiewicz1984-ui/kb-score-3.git "$kb3_work/code"
  cd "$kb3_work/code"
  git sparse-checkout set scripts src config migrations data/forward_m0 \
    data/forecasts/m0_shadow_1x2 data/pit_sidecar/m0_postmatch \
    data/pit_sidecar/pitchapi_three_league_daily
  KB3_ACTIVATE_PYTHON="$HOME/KB3/venv/bin/python" bash scripts/kb3_activate_m0_store.sh \
    "$kb3_recovery/original/kb3_forward_m0.sqlite" "$kb3_recovery/capture.zip"
)
```

Jeśli lokalne nazwy plików się różnią, użyj bloku #225 poniżej, który pozwala podać obie ścieżki. Po błędzie push sprawdź, czy wskaźnik dotarł. Gdy wskaźnik jest na main, potwierdź odczyt, sekret i zmienną przed wznowieniem wypisanych workflow. Gdy go brak, przywróć wcześniej aktywne workflow z listy. Ewentualny rollback po uruchomieniu wymaga zachowania i odczytu bieżącego wskaźnika i pełnego porównania nowszych wierszy. Pliki źródłowe i poprzednie bloki pozostają dostępne. Końcowy komunikat sukcesu i liczniki ustalają moment przełączenia. Pierwszy naturalny run jest odrębnym odbiorem.

## 15.12.2026 — uzgodnienie odzyskanej SQLite i aktywacja z UserLAnd

Odzysk na telefonie jest już zaliczony. Potwierdzono `main` `abf0fcd1be13259dd4c053f9799eca41a5ba4437`. Plik SQLite jest identyczny z obrazem dopisanym przez `8aeb00f8`, SHA-256 `8f28216dcba43b05118f57a9cf354e38f7a689527786eb8e56886b3fb817a3d9`. Kontrola forecast JSON na main zwróciła 169 zgodnych SHA. Sprawdzono dokładnie trzy nowe wiersze z receipt postmatch, ich SHA, powiązania z prognozami, szyfrogram, manifest i łańcuch źródeł. [Commit postmatch](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/8aeb00f8efe99d10d412d255c9375ddb53beb8fc)

| Wejście lub wynik | Cechy | Prognozy | Rozliczenia | Oczekujące |
|---|---:|---:|---:|---:|
| Telefon, odzysk PASS | 450 | 172 | 166 | 6 |
| Bieżące main, zweryfikowane bezpośrednio | 447 | 169 | 169 | 0 |
| Wymagany wynik aktywacji na telefonie | 450 | 172 | 169 | 3 |

`seed --capture-zip` weryfikuje SHA odzyskanej SQLite, aktualnej bazy i lokalnego ZIP użytego wcześniej na telefonie. ZIP służy wyłącznie do odczytu oryginalnego raportu prognoz i trzech plików źródłowych. Kopia SQLite powstaje przy użyciu istniejącego mechanizmu GATE08. Trzy autentyczne rozliczenia przechodzą przez istniejący INSERT, klucze obce i triggery. Test sumy sprawdza każdą tabelę, schemat i porównuje wynik z oboma wejściami. Wskaźnik otrzymuje SHA źródeł, receipt i nowych rozliczeń. Brakujący raport forecast oraz zaszyfrowane źródło z manifestem i receipt trafiają do tego samego commitu co wskaźnik. Historyczne poświadczenie to **artefakt 16833475351 i oryginalne SHA oraz czas**, a nie czas nowego commitu. Oryginał ZIP i pliki SQLite pozostają w prywatnym katalogu. Zmiana SHA main lub konflikt zawartości zatrzymuje publikację.

Test integracyjny wykorzystał dwa autentyczne obrazy z Git sprzed i po rozliczeniu, z trzema faktycznymi wierszami z `8aeb00f8`. Po dopisaniu test uzyskał 447/169/169, z pełnym odczytem z emulowanego PrivateArchiveStore. Osobno sprawdzono odrzucenie duplikatu, niepełnej sumy i naruszonego szyfrogramu. W PR #225 pierwsza seria kontroli przeszła GATE08 oraz testy adaptera i uzgodnienia. Zadanie ponownego odzysku ZIP zostało pominięte. [GATE08](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49625074393) · [Testy magazynu](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49625074463)

Wynik 450/172/169/3 i realny odczyt prywatnego repo wymagają wykonania poniższego bloku na telefonie. Integracja Cloud nadal otrzymuje 404 dla repo prywatnego. Android ma potwierdzone uprawnienie właściciela. A8/A9 może pracować podczas aktywacji, ponieważ korzysta z osobnej bazy.

### Jedno polecenie aktywacji prywatnego magazynu w UserLAnd

Wykonaj blok z istniejącą sesją właściciela `gh`. Podaj bezwzględne ścieżki do **oryginalnej odzyskanej** SQLite z SHA `a404b59e…` i **istniejącego** ZIP. Potrzebny jest token automatyzacji ograniczony do `kb-score-3-data` z Contents read/write. Skrypt zweryfikuje magazyn i wykona próbny odczyt tym samym tokenem przed zapisaniem go do istniejącego sekretu Actions. Wklej token wyłącznie w ukryty prompt terminala.

```bash
(
  set -euo pipefail
  umask 077
  read -erp 'Bezwzględna ścieżka odzyskanej kb3_forward_m0.sqlite: ' kb3_recovered
  read -erp 'Bezwzględna ścieżka istniejącego ZIP 16833475351: ' kb3_zip
  [[ $kb3_recovered == /* && $kb3_zip == /* && -f $kb3_recovered && -f $kb3_zip ]]
  kb3_work=$(mktemp -d "$HOME/KB3/private/m0-activate.XXXXXXXX")
  git clone --depth 1 --filter=blob:none --sparse --branch main \
    https://github.com/karolbarankiewicz1984-ui/kb-score-3.git "$kb3_work/code"
  cd "$kb3_work/code"
  git sparse-checkout set scripts src config migrations data/forward_m0 \
    data/forecasts/m0_shadow_1x2 data/pit_sidecar/m0_postmatch \
    data/pit_sidecar/pitchapi_three_league_daily
  KB3_ACTIVATE_PYTHON="$HOME/KB3/venv/bin/python" \
    bash scripts/kb3_activate_m0_store.sh "$kb3_recovered" "$kb3_zip"
)
```

Skrypt wykonuje kontrolę offline, seed, pełny odczyt kontrolny i próbę normalnego `prepare`. Następnie czasowo wstrzymuje workflow zapisujące tę księgę, czeka na zakończenie trwających runów i sprawdza dokładną rewizję main. Publikuje jednym zwykłym pushem cztery pliki dowodów i wskaźnik. Wznawia wcześniej aktywne workflow po potwierdzeniu wskaźnika i zmiennej. Nie uruchamia workflow przez dispatch. Zmiana magazynu jest potwierdzona dopiero po komunikacie `KB3_M0_PRIVATE_STORAGE_ACTIVATED` i przywróceniu workflow. Do rejestru wystarczy wkleić komunikat i liczniki, bez tokenu, ścieżek prywatnych i zawartości raportów.

Przy błędzie po rozpoczęciu push skrypt wypisze listę poprzednio aktywnych workflow. Sprawdź najpierw rzeczywisty main. Jeśli wskaźnik dotarł, dokończ odczyt zmiennej i sekretu przed wznowieniem. Jeśli main nie zmienił się, przywróć wcześniej aktywne workflow z listy i użyj nowego checkoutu do ponownej próby. Bloki prywatne są adresowane SHA, więc ponowienie używa identycznych bloków. W razie potrzeby powrotu po aktywacji zatrzymaj te workflow, zachowaj bieżący manifest i zweryfikuj jego pełny odczyt z prywatnego repo. Poprzedni wskaźnik można przywrócić wyłącznie po sprawdzeniu, że żaden nowszy rekord nie zostanie utracony. Powrót do zapisu dużej SQLite przez Git nadal napotyka limit 100 MiB.

## Android — odzysk M0 PASS 15.12.2026 20:08 CET; seed wymaga uzgodnienia z nowszym main

Screenshot właściciela po uzupełnieniu plików: KB3_M0_RECOVERY_OK, restore_verified=true, previous_rows_preserved=true, switched=false; 450 cech, 172 prognozy, 166 rozliczeń, day_rows=3. Oryginał 105230336 B SHA a404b59e348a613e11dacf784796232e15f4da8caa8b85aec537f627ac427a75, kompakt 105209856 B, koperta RSA/AES/gzip 4617404 B SHA 41f06d3900d422b47f83c30bbec13d5c58e1d9f288315280605eb01cf6eb1d87, rsa_private_key_stored=false, owner_private_key_decrypt_test_pending=true. Kopia lokalna w prywatnym katalogu telefonu, offsite i odszyfrowanie niepotwierdzone. Nie powtarzać pobrania ZIP ani odzysku.

**Nowy blocker przed seed:** read-only tree main wskazuje blob 2dacd3c50c6d07ef2fed20ee718c10474b33aa1e (104484864 B), inny niż baza runu e555ddcc (c36bc299975c02753b1671f4da2d4be04b7d9226). [Commit 8aeb00f8](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/8aeb00f8efe99d10d412d255c9375ddb53beb8fc) z 16:16 UTC dopisał 3 autentyczne rozliczenia do trójligowej bazy, receipt data/pit_sidecar/m0_postmatch/2026-12-15/run-161610766845/M0_POSTMATCH_AND_CALIBRATION_REVIEW.json potwierdza total_settled=169, pending=0, persistent_sqlite_after_sha256=8f28216dcba43b05118f57a9cf354e38f7a689527786eb8e56886b3fb817a3d9. Odzysk z wcześniejszego capture nie zawiera tych nowych rozliczeń. Obecny seed #219 wymaga dokładnego LEDGER_SHA odzyskanego pliku, a verify_extension(BASE, recovered) wymaga zachowania wszystkich wierszy main. Nie omijać guardów, nie podmieniać bazy, nie aktywować wskaźnika. Potrzebny kontrolowany offline reconcile dwóch autentycznych źródeł z zachowaniem wszystkich starych rekordów i dowodów, następnie seed dopuszczający wyłącznie dowiedzioną sumę bez konfliktów, test readback i rollback. Oczekiwane 172/169/3 przy braku innych zmian; zweryfikować ponownie na aktualnym main. Bez API, bez fit, bez nadpisywania danych. Użytkownik może zachować kopertę offsite niezależnie od reconciliacji. A8/A9 na Androidzie nie zmieniono.

## Android — odzysk M0, próba właściciela 15.12.2026 20:06 CET

Screenshot: fetch przypiętych rewizji d97dd9cc i e555ddcc, detached worktree w prywatnym katalogu oraz pobranie ZIP wykonane. Skrypt recover zatrzymał się na FileNotFoundError dla contracts/kb3_catboost_asof_v3.json (linia 49), przed utworzeniem katalogu original i sealed; wcześniejsza kontrola SHA ZIP i bazy przeszła (skrypt sprawdza je przed odczytem kontraktu). Zweryfikowano przez GitHub, że kontrakt i config/step11_archive_recipient_public.pem są w d97dd9cc. Najbardziej prawdopodobna przyczyna: sparse checkout nowego worktree odziedziczył zakres istniejącego checkoutu. Uzupełnić wyłącznie w odrębnym worktree przez git archive HEAD wskazanych dwóch plików i tar; zachować oryginalny ZIP, bez ponownego pobrania artefaktu lub zmian aktywnego writera. Wymaga potwierdzenia KB3_M0_RECOVERY_OK i restore_verified=true. Nie aktywowano prywatnego magazynu, nie zmieniono modeli, API ani stanu A8/A9.

## Odbiór właściciela Android 15.12.2026 20:02 CET i #224

Dowód screenshot: checkout `a1835fa09332e32ced17ff9e41c21c16a1425bfa` (#216), dwie sesje tmux kb3-p0/kb3-ui-p0, 337G wolnego. Diagnostyka: as_of 17:15:53.737563 UTC COMPLETE, heartbeat 19:01:53.957855 UTC active/IDLE, synchronization_error=null, archive_only=false. Source artifact 16836633023 z 02:34:24 UTC 15.12. A8/A9 548 frozen / 336 settled / 212 pending; netto od 11.12 +56/+216/-160. 172 FINISHED_STATS_UNAVAILABLE, 4 FINISH_NOT_CONFIRMED, 36 FUTURE_FIXTURE; >24 h 152 rynki/38 meczów, >48 h 108/27, >72 h 0/0 (w migawce). Freeze SHA 0cc90266ea5fdcc647a37ce4de2cac0ad8f565441cfc71c117e024614e668483, settlement SHA 24183253c28857fb20f38e8b7ae89c3d4e06581a8dc941ec8b6f3c44c55890dc. Przyrost netto potwierdzony, nie dowód zachowania każdego starego wiersza; wymagany zweryfikowany backup. Nie przypisywać przyrostu niewdrożonym #219–224.

Continuity complete_cycles=2, observed_seconds=3616, since=15:31:10.659896 UTC, last_complete=17:15:53.929825 UTC, INSUFFICIENT_OBSERVATION. Różnica wall-clock między ostatnim COMPLETE a heartbeat ok. 106 min, a od since do last_complete ok. 105 min przy 3616 s monotonic; możliwa pauza/uśpienie lub zegar, bez logów przyczyna nieustalona. Nie uznawać testu 48h ani regularności za zaliczone. Zachować Android jako jedyny host owner-writera.

`gh api repos/karolbarankiewicz1984-ui/kb-score-3-data` na telefonie zwróciło private=true i admin/maintain/pull/push/triage=true. Istnienie i uprawnienia właściciela potwierdzone; 404 integracji ChatGPT oznacza brak widoczności dla niej, nie brak repo. Nie potwierdzono default_branch=main, realnego seed/readback, dostępu tokenu Actions ani licencji. Najpierw zabezpieczyć ZIP 16833475351 i odzyskany oryginał poza aktywnym checkoutem; później porównać z najnowszym main (kolejne postmatch), nie nadpisywać nowszych rozliczeń. Brak aktywacji magazynu.

PR #224 CI [49601220260](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49601220260) SUCCESS, merge `2c508717ce18228b85e36842644be00499db3d11`, potwierdzone przez API. Post-merge CI i odbiór telefonu nadal otwarte. Następny krok: osobny worktree przypięty do zweryfikowanego `d97dd9cc`, odzysk M0 z ZIP i koperta #147 w prywatnym katalogu, bez ingerencji w działającego writera. Następnie osobno backup A8/A9 i kontrolowana aktualizacja telefonu, nowy pomiar ciągłości. Bez nowych zapytań API, zmian limitów, modeli, harmonogramów, prywatnego klucza lub migracji Windows.

## 15.12.2026 — rozpoczęcie wdrożenia wariantu Android po decyzji właściciela

Odczyt repozytorium i kodu z #219–222: istniejący writer aktualizuje `team_map` po COMPLETE, lecz `scripts/kb3_userland.sh` przekazywał słownik panelowi wyłącznie przez zmienną środowiskową. Przygotowano [PR #224](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/224), head `4917d78ab02715dbb09045d87466ed66a9ae9ebc`: użycie istniejącego pola config.team_map, zachowanie jawnego override KB3_TEAM_MAP i trybu bez słownika, syntetyczny test Bash z atrapami git/tmux (bez sieci). CI 49601220260: in_progress/pending. Nie powtarzać generatora słownika, UI ani silnika. Merge dopiero po PASS; brak odbioru telefonu.

Magazyn M0: artifact 16833475351 nadal nieprzeterminowany, wygaśnięcie 14.01.2027 01:40:39 UTC, digest zgodny z rejestrem. Folder Drive kopii ma shared=false, jedyne zwrócone uprawnienie owner; nie przesłano jawnego ZIP (zawiera SQLite), nie wykonano trwałego zaszyfrowanego backupu. Lista repozytoriów dostępnych integracji nadal nie zawiera kb-score-3-data; 404 nie rozstrzyga nieistnienia. Potrzebny odczyt na istniejącym koncie gh właściciela, potwierdzenie prywatności i uprawnień, następnie autoryzacja magazynu zgodna z #219. Nie aktywowano zmiennych, sekretów ani wskaźnika. Kolejny duży push pozostaje zagrożony GH001.

Następny odbiór Android: read-only --diagnose z istniejącego checkoutu, git rev-parse HEAD, stan sesji tmux, wolne miejsce i odczyt metadanych kb-score-3-data bez ujawniania tokenu. Dopiero na podstawie tych danych zaplanować zatrzymanie jedynego writera w IDLE, zweryfikowany eksport stanu i kopię konfiguracji poza repo oraz aktualizację przypiętego kodu i ponowne wznowienie. Backup M0 można wykonać osobno bez zatrzymania A8/A9, przez istniejący skrypt recover i kopertę #147. Bez migracji Windows, nowych API, zmian modeli, kluczy, limitów, harmonogramów lub danych. GATE16/GATE17 pozostają PENDING; nie rozpoczęto nowego testu 48h.

## Decyzja właściciela 15.12.2026 — Android pozostaje hostem KB3

Właściciel jednoznacznie zdecydował, że jego telefon pozostaje maszyną wykonawczą KB3. Docelowy writer A8/A9 pozostaje na Android/UserLAnd (OPPO Find X9 Pro); istniejące procesy GitHub Actions pozostają bez zmian. **Nie przeprowadzać migracji writera na Windows ani wynajmu VPS.** Przygotowane mechanizmy Windows z #220–222 zachować jako nieaktywną możliwość awaryjną, nie usuwać ani nie uruchamiać drugiego writera. Instrukcje migracji na Windows w poprzednim wpisie są nieaktualne jako plan wdrożeniowy, ale pozostają historycznym dowodem wykonania.

Nowa kolejność: (1) zabezpieczyć autentyczny ZIP 16833475351 przed wygaśnięciem 14.01.2027, niezależnie od hosta A8/A9; (2) potwierdzić dostęp i zgodę na prywatny magazyn, aktywować przygotowane rozwiązanie limitu SQLite z #219/#222 po weryfikacji, bez kolejnych zapytań PitchAPI; (3) odczytać bieżącą diagnostykę UserLAnd, zabezpieczyć stan i przygotować aktualizację istniejącego checkoutu do zweryfikowanej rewizji z #219–222, wyłącznie po bezpiecznym zatrzymaniu writera i zachowaniu jego historii; (4) podłączyć istniejący team_map i publikację kolejki, sprawdzić działanie interfejsu 0.7 oraz przyrost rozliczeń; (5) sprawdzić dostępne ustawienia Android/ColorOS i mechanizmy wznowienia istniejącej instalacji, bez gwarancji pracy po ubiciu UserLAnd; (6) rozpocząć nową obserwację 48 h dopiero od potwierdzonego COMPLETE i continuity.since. Cloudflare pozostaje opcjonalny; bez publicznego udostępniania danych lub nowego tunelu bez potwierdzenia warunków.

Nie zmieniono kodu, konfiguracji telefonu, harmonogramów, budżetów, parametrów modeli ani kluczy. GATE16/GATE17 PENDING, 15/29. Brak nowego odczytu A8/A9 i odbioru 48 h. Nie powtarzać wcześniejszych prac Codexa. Decyzja właściciela nie usuwa ryzyka przerwania działania środowiska przez Android.

## 15.12.2026 — odzyskanie SQLite, A8/A9 i panel 0.7

**Wynik częściowy.** Odzysk z oryginalnego ZIP i testy kodu zakończone. Magazyn i writer bez przełączenia. Nie potwierdzono publikacji z Windows, przyrostu A8/A9, publicznego adresu HTTPS, urządzeń ani 48 godzin. Bazą prac był `main` `1e597ea`, przetestowany kod po scaleniu ma SHA `d97dd9cc2d8c3b47de74be1892e4bcc8ab9f6542`. Poniższe wpisy z 11.12 i wcześniejsze pozostają historyczne.

| Scalone poprawki | Dowody z GitHub Actions |
|---|---|
| [#219](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/219) `8f30b41`, GATE08, odzysk i prywatny adapter | [Odtworzenie](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49541234984), [adapter](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49541235068), [capture offline](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49541235070), [postmatch offline](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49541234999) SUCCESS. Po merge 49541453614, 49541453664, 49541453632 i 49541453653 SUCCESS. |
| [#220](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/220) `a836561`, Windows, migracja, publikacja i słownik | [P2](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49541866684), [Step17](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49541866647), [QA](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49541866651) SUCCESS. Po merge 49542057932 i 49542058007 SUCCESS. |
| [#221](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/221) `a32d427`, HTTPS i odczyt raportów | [Chromium i bieżący ledger](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49542510256), [testy offline](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49542510259) SUCCESS. |
| [#222](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/222) `d97dd9c`, dowody przyrostu i odtwarzanie po zmianie main | [GATE08 i oryginalny ZIP](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49543054927/job/152537036903), [migracja i P2](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49543054857) SUCCESS. Po merge 49543246749 i 49543246785 SUCCESS. |

[PR #223](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/223) dokumentuje odbiór. Dla tej zmiany dokumentacji nie pojawiły się zadania CI. Lokalnie zweryfikowano składnię bloków Python i Bash, odnośniki do receiptów oraz git diff --check.

Lokalnie 401 testów PASS w Pythonie 3.12 w 23,152 s, w tym 131 Step16/17. Objęto GATE08, adapter, przepływ trzech lig, migrację, niezmienność, P2, Step17, watchdog, raporty i HOLDOUT. Pierwszej próbie brakowało CatBoost. Po instalacji zależności z `config/step16_ci_requirements.txt` w oddzielnym venv wczytano istniejący binarny model. Bez ponownego treningu, kalibracji na rzeczywistych danych, dodatkowego dispatch kolektorów, zakupów i zmian w data, models lub migrations. Płatne zadania live zostały pominięte w CI. Nie zmieniono harmonogramów zbierania ani limitów.

### P0 — trójligowa SQLite

[Run 49440187249, job 152187349737](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49440187249/job/152187349737) zakończył się GH001 przy push po zapisaniu artefaktu. Zawiódł zapis `data/forward_m0/kb3_forward_m0.sqlite`. To inna baza niż M0-720 ośmiu lig i prywatna A8/A9. [ZIP 16833475351](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49440187249/artifacts/16833475351) ma 13 190 854 B, SHA-256 `71c0cb1f901664b59a57fed2587a6d035e1ed5dc7857424ca382a3828e18e0d4`. **Wygasa 14.01.2027 o 01:40:39 UTC.** Nazwa sugeruje szyfrowanie, ale w środku są także jawne pliki SQLite. Nie udostępniać ani nie przenosić ZIP na publiczny hosting.

| Stan | Bajty | Cechy | Prognozy | Rozliczenia |
|---|---:|---:|---:|---:|
| Bazowy obraz z runu, SHA `04625af866bf3ec973c84c96931c0612f53c68f07f3cff4fd54af908578b1483` | 104 484 864 | 447 | 169 | 166 |
| Autentyczny obraz po freeze, SHA `a404b59e348a613e11dacf784796232e15f4da8caa8b85aec537f627ac427a75` | 105 230 336 | 450 | 172 | 166 |
| VACUUM INTO na oddzielnym pliku | 105 209 856 | 450 | 172 | 166 |

Brak miejsca do odzyskania na freelist obrazu bazowego. Kompakcja oryginału z ZIP oszczędza 20 480 B i wciąż przekracza 100 MiB o 352 256 B. Trzy wiersze z dnia runu sprawdzono istniejącym preflight. Zachowano rozróżnienie SHA capture i późniejszego obrazu po freeze. CRC ZIP, SHA źródła, wcześniejsze wiersze, schemat i triggery, porównanie prognoz z JSON, integralność, FK, odtworzenie i odrzucony UPDATE na kopii PASS. Nie podmieniono czasu ani dowodu publikacji. [Pierwszy restore](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49540767177) oraz ponowienia dały ten sam SHA. Lokalna sieć Cloud zwróciła 403 przy pobieraniu ZIP. Test odbył się na izolowanym runnerze GitHub. Automatyczna kontrola odrzuciła publikację zaszyfrowanej kopii w artefaktach publicznego repozytorium. Usunięto upload przed otwarciem PR. Nie zachowano trwałej nowej kopii z runnera.

**Decyzja o magazynie.** SQLite pozostaje księgą. Parquet jest formatem większych wyodrębnionych tabel analitycznych. Nie przenosimy do niego zamrożeń i nie usuwamy danych. Istniejący PrivateArchiveStore obsługuje bloki SQLite po 8 MiB z gzip, adresem SHA, deduplikacją, odczytem i pełnym sprawdzeniem odtworzenia. Test na rzeczywistym pliku z emulacją prywatnego repo dał 13 bloków, łącznie 4 619 432 B. To nie jest pomiar usługi. Oba cykliczne workflow mają wspólną grupę zapisu i obsługują wskaźnik `data/forward_m0/kb3_forward_m0.manifest.json`. Przy aktywnym wskaźniku nie publikują jawnego obrazu SQLite. Bez wskaźnika i autoryzacji działa dotychczasowy zapis, więc **kolejny większy push nadal może zakończyć się GH001**. Nie ponawiać pobrania źródła z 15.12.

Repo kodu jest publiczne. Prywatne `kb-score-3-data` zwróciło 404 dla tej integracji. Nie ustalono, czy brakuje dostępu czy repo. Folder Drive „Kopie zapasowe” ma 20 obiektów. Odczyt metadanych nieudostępnionego ZIP z 04.11 potwierdził 108 776 B i SHA `4cc321e7302faaf690967ec35a536e9aeebcbe0f037da24acc5ec76e7ccb81f5` z #147. Dotyczy ośmiu lig, bez potwierdzonego odszyfrowania offsite. Aneks ADR z 29.10 ogranicza nowe szyfrowanie. Decyzja z 04.11 i późniejsze [ustalenia po upublicznieniu repo](KB3_OPERATIONS_RECOVERY_2026-11-15.md) wykluczają publikowanie jawnej bazy i materiałów licencyjnych. Zachowano istniejącą kopertę #147 i klucz publiczny. Brak nowego zarządzania kluczami. Strona warunków PitchAPI była niedostępna przez proxy (403), brak potwierdzenia aktualnej retencji i redystrybucji w dostępnych źródłach. Pro Legacy i zgoda na badania nie potwierdzają zgody na dystrybucję. Osobno pozostaje wcześniejsze ryzyko jawnego artefaktu V3. Nie zmieniono eksperymentu.

**Najpilniejszy krok właściciela przed wygaśnięciem ZIP.** W pełnym klonie na zaufanym hoście z działającym gh i Pythonem z cryptography wykonać poniższy blok. Pobrać jedynie oryginalny ZIP. Wyjściowy katalog pozostawić poza synchronizowanym repo. Do istniejącego prywatnego folderu kopii Drive przenieść po sprawdzeniu uprawnień wyłącznie zawartość `sealed` i porównać obie sumy po ponownym odczycie. RSA prywatny pozostaje u właściciela.

```python
# Uruchom w katalogu repo jako lokalny skrypt Pythona poza repo.
from pathlib import Path
import subprocess, sys
out = Path.home() / "KB3-private" / "recovery-16833475351"
out.mkdir(mode=0o700, parents=True, exist_ok=False)
archive = out / "capture.zip"
with archive.open("xb") as stream:
    subprocess.run(["gh", "api", "repos/karolbarankiewicz1984-ui/kb-score-3/actions/artifacts/16833475351/zip"], stdout=stream, check=True)
subprocess.run([sys.executable, "-m", "scripts.kb3_recover_m0_capture", str(archive),
                "--keep-private", str(out / "original"), "--sealed", str(out / "sealed")], check=True)
```

Przed aktywacją potwierdzić licencję, prywatność docelowego repo, uprawnienie do zapisu i realny odczyt. W osobnym checkout porównać z najnowszym main. Dołączyć brakujące oryginalne zamrożenia JSON oraz receipt, manifest i szyfrogram z katalogu dnia. Bez nadpisywania nowszych danych, bez jawnych SQLite. Po odrębnej autoryzacji magazynu `KB3_M0_PRIVATE_STORAGE_AUTHORIZED=true` i ograniczonym dostępie `KB3_M0_PRIVATE_TOKEN` wywołać `python -m scripts.kb3_m0_storage seed --recovered <original/kb3_forward_m0.sqlite>`. Przy rozbieżności starszych wierszy zatrzymać migrację. W drugim checkout sprawdzić `prepare`, pełne SHA, porównanie z wcześniejszym stanem i powrót do poprzedniego wskaźnika. Dopiero po odbiorze wspólny commit wskaźnika i dowodów, z wstrzymanym równoległym zapisem. Nie uruchamiać jednorazowych inicjalizatorów. Samo ustawienie zmiennej bez wskaźnika blokuje pobieranie. Przy rollbacku wstrzymać zapis, zachować wszystkie nowe bloki i porównać późniejsze dopisania przed wznowieniem.

### P0 — Step17 i prywatny writer

[Naturalny run 49447761296](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49447761296/job/152213387781) utworzony 15.12 o 02:33:41 UTC. W logu włączona kolejka, przekazana zamaskowana wartość sekretu i budżet 33. [Receipt](../data/pit_sidecar/step17_native_xg_eight/2026-12-15/XG_READINESS_RECEIPT.json) potwierdza 29 wywołań, requested=0 i attempted=0. Żadna tożsamość nie przeszła do selektora przed wykorzystaniem budżetu. Poprzedni naturalny run był 13.12 o 22:09:58 UTC, 30 zgłoszeń i 16 pobrań, 33 wywołania. Brak dziennego receipt 14.12. Step17 15.12 nie dowodzi braku zaległych rynków.

**Granica diagnozy.** Stary kod zwracał tę samą pustą listę przy innej dobie UTC, źródle starszym od ostatniego receipt albo braku kwalifikujących się meczów. Nie ma możliwości wskazania jednej z tych trzech przyczyn na podstawie zachowanego agregatu. Odczyt metadanych sekretu i zmiennej z Cloud zwrócił 403. Potrzebny lokalny znacznik publikacji lub log writera sprzed runu. Nie pokazywać zawartości sekretu. #220 rozróżnia przyczyny w `settlement_priority.batch_status` kolejnych receiptów. #222 udostępnia datę znacznika w `--diagnose`. Limit 33, rezerwacja UTC, retry, watchdog i wymaganie budżetu całego konta bez zmian. Nie odblokowano dodatkowych pobrań.

Sprawdzono SHA szyfrogramów względem receiptów dla wszystkich 12 dostępnych grudniowych dób do 15.12. Najnowszy sprawdzony artifact Step17 16836633023 ma SHA-256 `4765b3787c9dbc3665b1ef679e303a520492077231c8af8fbc66f5897ce1331e`. Brak prywatnej SQLite A8/A9, lokalnych poświadczeń i klucza na tym hoście. Ostatnie udokumentowane 492/120/372 z telefonu nie jest odczytem na 15.12. **Przyrost A8/A9 niezmierzony.** Liczba pobranych statystyk nie jest liczbą nowych rozliczeń.

Windows już wcześniej uruchamiał ten sam cykl. Stary instalator wywoływał tryb jednorazowy bez publikacji kolejki i pomiaru ciągłości. Teraz zadanie uruchamia istniejący `--follow` w sesji właściciela, ponawia start po logowaniu i co godzinę, ignoruje drugi start i nie zabija pętli po 30 minutach. Błąd publikacji i przerwa zegarowa ponad 75 minut resetują pomiar. Nie wymaga wynajmu serwera. Podczas uśpienia lub wylogowania cykle i dostęp przez tunel nie są gwarantowane. Po wznowieniu można rozliczyć istniejące archiwa, ale nie odtwarzać wstecz prognoz. Blokada plikowa działa na jednym hoście, więc przed migracją wyłączyć autostart starej instancji. Nie przenosić PEM, loginu gh ani tokenów do Actions, Cloud lub pakietu.

### Jedno polecenie eksportu i weryfikacji na telefonie

Wykonać dopiero po zatrzymaniu starego writera w IDLE i potwierdzeniu, że nie ma drugiego aktywnego zadania. Blok nie zatrzymuje procesu i przy zajętej blokadzie odmówi eksportu. Nie zmienia checkoutu telefonu. Sprawdzono import modułu z przypiętego podzbioru plików. Fizyczny eksport pozostaje u właściciela.

```bash
(
  set -euo pipefail
  umask 077
  root="$HOME/KB3"
  code="$root/code/settlement-p0"
  sha=d97dd9cc2d8c3b47de74be1892e4bcc8ab9f6542
  tmp=$(mktemp -d "$root/private/transfer-code.XXXXXXXX")
  dest="$root/private/handoff-$(date -u +%Y%m%dT%H%M%SZ)"
  git -C "$code" fetch --filter=blob:none --depth=1 origin "$sha"
  git -C "$code" archive "$sha" scripts src config migrations | tar -xf - -C "$tmp"
  cd "$tmp"
  "$root/venv/bin/python" -m scripts.kb3_p2_native_owner_cycle --config "$root/private/A89_P0_CONFIG.json" --export-state "$dest"
  printf 'KB3_EXPORT_OK %s\n' "$dest"
)
```

Skopiować wyłącznie utworzony prywatny katalog handoff do chronionego katalogu Windows. Porównać SHA manifestu z terminalem telefonu niezależnie od kanału transferu. Na Windows zostawić nietknięty oryginał i utworzyć drugą kopię roboczą. W dotychczasowym lokalnym JSON wskazać tę drugą kopię jako `state`, te same oryginalne pliki A7, kohortę i lokalny PEM. Ustawić przypięty `code_sha` zgodny z pełnym checkoutem, `require_existing_ledger=true`, `step17_publish_with_gh=true`, bez starego niesprawnego tokenu i `team_map` jako osobny plik `team-map.json` poza katalogiem stanu i repo. Wartości logiczne muszą być wartościami JSON. Użyć istniejącego logowania gh. Nie przesyłać tych plików do czatu.

W PowerShell z katalogu przypiętego kodu, w sesji z aktywnym venv, po ustawieniu lokalnych ścieżek do konfiguracji i oryginału eksportu oraz SHA z telefonu wykonać kontrolę na kopii roboczej. `--backfill` korzysta z istniejącego mostu i archiwum Actions, bez nowych freeze i bez PitchAPI. Zachowuje kontrole oryginalnego cyklu. Drugi odczyt powinien potwierdzić brak duplikacji dla tego samego źródła.

```powershell
$python = (Get-Command python).Source
$config = Read-Host 'Ścieżka do prywatnego JSON Windows'
$baseline = Read-Host 'Katalog nietkniętego eksportu z telefonu'
$sha = Read-Host 'handoff_sha256 z terminala telefonu'
$cycle = @('-m','scripts.kb3_p2_native_owner_cycle','--config',$config)
& $python @cycle --verify-state $sha
if ($LASTEXITCODE) { throw 'Błąd importu' }
& $python @cycle --backfill
if ($LASTEXITCODE) { throw 'Błąd odbioru archiwum' }
& $python @cycle --compare-backfill $baseline $sha
if ($LASTEXITCODE) { throw 'Niezgodność zamrożeń lub rozliczeń' }
& $python @cycle --diagnose
```

Dopiero po potwierdzeniu odzyskiwalności, zachowania poprzednich wierszy i poświadczeń, poprawnego źródła i wyłączenia telefonu można zarejestrować zadanie `& .\scripts\install_kb3_native_cycle.ps1 -Python $python -Repo (Get-Location).Path -Config $config -PreviousWriterStopped`. Weryfikacja składni PowerShell w CI nie zastępuje odczytu Harmonogramu Windows. Przed pierwszym zapisem zachować wcześniejszą konfigurację zadania i stan telefonu. Przy powrocie najpierw zatrzymać zadanie Windows. Po nowych zapisach wykonać ponowny zweryfikowany transfer najnowszego stanu zamiast przywracania starszej aktywnej bazy.

### P1 — prywatny panel 0.7

Te same strony i generator. Po zmianie ID archiwum writer wywołuje `scripts/kb3_owner_native_team_map.py` dla ustawionego `team_map`. Nie zgaduje nazw. W pełnym klonie Git z historią main i gałęzi stanu przełącznik `--follow-report` wznawia istniejący generator M0 co 30 minut. `--follow-audit` odczytuje dotychczasowy audyt dla tej samej rewizji, z kontrolą SHA receipt. Wariant HTTPS odświeża raporty, blokuje zapis i wymaga podpisanego JWT Cloudflare Access dla właściwego hosta, wystawcy, aplikacji i właściciela. Odpowiedzi prywatne mają no-store. Cache przeglądarki obejmuje tylko statyczny interfejs.

Przetestowano lokalnie Chromium, 320/390/1280 px, 5 zakładek M0 i 4 A8/A9. Na rzeczywistym raporcie M0 odczytano 290 wierszy dla 58 nadchodzących spotkań. Poprawiono przepełnienie System przy 320 px. Test TLS na loopback z symulacją tunelu oraz niezależne testy podpisu, obcej tożsamości, czasu, audytorium i zakazu POST przeszły. A8/A9 w przeglądarce testowane syntetycznie. Fizyczny telefon i Windows oraz żywy tunel nieodebrane.

**Wdrożenie warunkowe.** Nie potwierdzono istniejącej domeny, konfiguracji Zero Trust ani bezkosztowej dostępności w tym koncie. Cloudflare terminuje TLS, więc użyć tylko po akceptacji tego pośrednika i warunków licencji. Nie uruchomiono tymczasowego publicznego tunelu. Przy istniejącej domenie bez dodatkowego kosztu najpierw ustawić Access na cały host, wyłącznie konto właściciela, wymuszenie HTTPS i pominięcie cache. Włączyć nazwany Tunnel do `http://127.0.0.1:8767` bez podmiany Host, z kontrolą Access na tunelu i odmową pozostałych tras. W osobnym prywatnym pliku JSON poza repo podać `host` (pełna nazwa bez schematu), `team` (prefiks cloudflareaccess.com), `audience` (AUD aplikacji) i `email` właściciela. W venv dodatkowo `PyJWT>=2.10.1,<3` z istniejącym cryptography. Bez klucza prywatnego w serwerze panelu.

```powershell
$private = Split-Path -Parent $config
$settings = Get-Content -Raw -LiteralPath $config | ConvertFrom-Json
& $python -m scripts.kb3_owner_ui_server --native-state $settings.state --port 8767 --teams $settings.team_map --report "$private\owner-report.json" --follow-report --follow-audit --cloudflare-access "$private\access.json"
```

Po stronie właściciela sprawdzić odmowę odczytu bez sesji oraz z obcego konta, aktualny czas źródeł i zgodność SHA z lokalną diagnostyką. Otworzyć Prognozy, Historię, Audyt, Kalibrację w obu częściach oraz System w M0 na telefonie i Windows. Sprawdzić nazwy i zmianę po odświeżeniu. W razie problemu wyłączyć trasę i tunel. Lokalny tryb pozostaje domyślny bez flagi Access.

### Odbiór 48 godzin i bramki

**NIE ROZPOCZĘTO nowej obserwacji.** T0 wyznaczyć z `continuity.since` po pierwszym udanym pełnym cyklu jednego zweryfikowanego writera. Zachować prywatne wyniki `& $python @cycle --diagnose` na starcie, po każdym naturalnym Step17, po 24 h i po co najmniej 48 h. Porównać ID i czas źródła z Actions, publikację w danej dobie UTC, liczbę zgłoszeń i przyczyny, budżet ≤33, kolejkę, przyrost oraz hashe. Wymagać OBSERVED_48H, minimum 172800 sekund, aktywnego heartbeat, bez restartu, błędu pełnego cyklu lub przerwy ponad 75 min. Przerwa rozpoczyna nowe okno. Sam proces działający 48 h nie dowodzi wzrostu rozliczeń. Brak wyniku ocenić osobno. Pozytywny wzrost to rzeczywiste nowe, uwierzytelnione wiersze z zachowaniem wcześniejszych zapisów.

**M0-720 ośmiu lig.** [Settle 15.12](../data/pit_sidecar/m0_720_eight/2026-12-15/settle-051022411962/RECEIPT.json) z [runu 49468604572](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/49468604572) ma 494 poświadczone, 431 rozliczonych, 63 oczekujące. +5 względem 426 z 13.12, +73 względem 358 z 09.12. W chwili receipt 58 przed 3 h, 1 bez potwierdzenia zakończenia i 4 zmienione kickoff w kwarantannie. Read-only PASS, FIT100/HOLDOUT50 bez przecieku, zamrożona T=0,7, 166 niezależnych po pierwszym review. GATE17 ma 249 wspólnych, 6 tygodni i warunkowy odbiór opisowy, bez CI95 lub wyboru zwycięzcy. GATE16 i formalny GATE17 PENDING, 15/29, brak dostępu do chronionego TEST i zmian eksperymentów. Nie sumować trzech ksiąg.

## Android — przerwanie działania UserLAnd, 11.12.2026

Właściciel zgłosił: „Android wszystko zatrzymał”. To potwierdzenie przerwania działania środowiska według właściciela, nie niezależny dowód konkretnego mechanizmu ubicia procesu (brak logcat). Poprzednie okno 48 h niezaliczone; nowe wyznaczyć wyłącznie po odczycie `continuity.since` i udanym cyklu z diagnostyki po ponownym uruchomieniu. Nie powtarzać instalacji ani rekonfiguracji bazy. Polecenie wznowienia istniejącej instalacji: `bash "$HOME/KB3/code/settlement-p0/scripts/kb3_userland.sh"`. Zalecane ograniczenie restrykcji baterii dla UserLAnd, zezwolenie na pracę w tle i autostart, blokada karty w ostatnich aplikacjach, wyłączenie oszczędzania energii podczas obserwacji. Brak gwarancji utrzymania środowiska przez Android; tmux nie chroni przed zatrzymaniem całego UserLAnd. Jeśli powtórzy się incydent, rozważyć przeniesienie istniejącego writera na stały host, bez przebudowy modelu i bez ujawniania prywatnych danych. Przypomnienie 12.12 pozostaje kontrolą pośrednią. #217 i #218 już scalone; nie mylić awarii lokalnego runtime z awarią źródła Step17.

## Kontrola 11.12.2026, 07:26 CET — nowe okno ciągłości i odbiór poprawek

Dowód właściciela: diagnostyka UserLAnd po uruchomieniu istniejącego skryptu. as_of 2026-12-11T06:11:43.095568Z, COMPLETE, worker active/IDLE o 06:16:25 UTC, synchronization_error=null, archive_only=false. Nadal źródło 16338980231 z 09.12 21:37:42 UTC. 492 frozen / 120 settled / 372 pending (96 bez statystyk, 4 bez potwierdzenia zakończenia, 272 oznaczone FUTURE_FIXTURE w starej migawce; nie oznacza aktualnych przyszłych meczów). 96 rynków/24 mecze >24 h, 92/23 >48 h i >72 h. Oba hashe inventory identyczne jak 10.12; brak dowodu nowych rozliczeń. Ciągłość complete_cycles=1, observed_seconds=0, since=2026-12-11T06:11:44.933906Z, INSUFFICIENT_OBSERVATION. Poprzednie okno 10.12 niezaliczone; dokładna przyczyna resetu nieustalona. Najwcześniejszy nowy odbiór 13.12 po 07:11:45 CET. Przypomnienie 12.12 pozostaje kontrolą pośrednią, nie odbiorem 48h. Nie restartować writera, sprawdzić ograniczenia baterii Android i utrzymanie działania UserLAnd.

PR #218: zweryfikowane CI SUCCESS [48726681777](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48726681777) i [48726681787](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48726681787), merge do main `60b57b78` (pełny SHA `60b57b78ca754706d7e874bbd09f5c0262135e2d`); wymaga odbioru kolejnego naturalnego źródła, nie ponawiać starego runu ani usuwać rezerwacji. PR #217: oba CI SUCCESS (48514191320 i 48514191099), merge do main `12030a7317b6042b5d80b529d8f313b799da40bc`. Oba PR potwierdzone przez API merge=true; post-merge CI i fizyczna instalacja UI 0.7 pozostają do odbioru. Nie aktualizować aktywnego checkoutu writera w czasie testu. Słownik nazw nadal do potwierdzenia, UI 0.7 można odebrać po teście 48h lub odrębnie bez ingerencji w kod writera. Brak ręcznego dispatch, zmian limitów, kluczy, modeli, harmonogramów i prognoz.

## P0 — awaria naturalnego Step17 i ponowny odbiór UI, 11.12.2026

Zrzut właściciela 07:12 CET: nadal widoczne 123 mecze / 492 rynki, identyfikatory drużyn, ciasne kolumny i niekolorowa trafność. UI #217 nadal open, oba dotychczasowe CI PASS, nie zainstalowano na telefonie. Nie jest to dowód zatrzymania writera: potrzebna bieżąca diagnostyka --diagnose i continuity. Nie restartować writera przed odbiorem 48h. Procedura słownika z poprzedniego wpisu pozostaje do potwierdzenia.

Nowy incydent P0: naturalny [Step17 run 48672444355](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48672444355) start 10.12 23:26:57 UTC, offline SUCCESS, job 149601937119 FAILURE. Log 23:27:39 UTC: `AttributeError: 'str' object has no attribute 'date'` w `src/kb3_step17_xg_capture.py` call() przed pierwszym wywołaniem katalogu, po rezerwacji UTC 10.12. `utc_now()` zwraca ISO string; poprzedni test rollover błędnie mockował datetime i nie testował ścieżki zgodnej daty. Upload artefaktu 16468026094 po błędzie nie potwierdza nowego źródła, persist SKIPPED. Nie usuwać rezerwacji ani nie ponawiać starego runu.

Naprawa: [PR #218](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/218), head `2c714a69838a0b95f64999ec73730f5bb04f1a2d`. Zmiana `as_utc(start).date().isoformat()` w kontroli rezerwacji, zachowane oryginalne tekstowe znaczniki receipt; test zgodnej doby i rollover z ISO string. CI i merge do potwierdzenia; następnie rzeczywisty naturalny cykl i odczyt telefonu. Bez dispatch, zmiany budżetów, kluczy, modeli, writera lub danych. #217 oddzielnie po aktualnej kontroli main; instalację UI odseparować od writera.

## Odbiór panelu Android i poprawki UI 0.7 — 10.12.2026

**Odbiór fizyczny 10:20 CET (zrzut właściciela):** działający lokalny panel 127.0.0.1:8767/native.html po aktualizacji #216; 123 mecze / 492 zapisy rynku, grupowanie, filtry daty/modelu/rozliczeń, porównanie Poisson i ujemnego dwumianowego, pełna nazwa ligi, wynik, trafność oraz zegary zamrożenia i rozliczenia widoczne. Przykład: strzały 24.5, P over 70.32% / 68.89%, rzeczywista liczba 33, oba wybory trafione. Odbiór wyświetlania A8/A9 PASS częściowy: nie zweryfikowano wszystkich interakcji, M0 ani audytu i kalibracji na fizycznym telefonie. Widoczne ID drużyn zamiast nazw, zbyt mały odstęp między Poniżej i Trafność. Nie powtarzać instalacji #216.

**Słownik nazw — DO ODBIORU:** po aktualizacji panel uruchomiono bez opcjonalnego `--teams`. Istniejący generator `scripts.kb3_owner_native_team_map` odzyskuje nazwy z uwierzytelnionych lokalnych archiwów Step17, nie odpytuje PitchAPI, nie zmienia ledgeru. Poniższe polecenie przekazano właścicielowi; brak potwierdzenia jego wykonania. Nie zgadywać nazw i nie wyświetlać klucza. Wznowienie wyłącznie panelu, bez restartu writera:

```bash
(
set -e
cd "$HOME/KB3/code/settlement-p0"
py="$HOME/KB3/venv/bin/python"
config="$HOME/KB3/private/A89_P0_CONFIG.json"
key=$("$py" -c 'import json,sys; print(json.load(open(sys.argv[1]))["owner_key"])' "$config")
"$py" -m scripts.kb3_owner_native_team_map --state "$HOME/KB3/native-cycle" --key "$key" --out "$HOME/KB3/private/team-map.json"
if tmux has-session -t '=kb3-ui-p0' 2>/dev/null; then
    tmux kill-session -t '=kb3-ui-p0'
fi
KB3_TEAM_MAP="$HOME/KB3/private/team-map.json" bash scripts/kb3_userland.sh
)
```

Przed uruchomieniem sprawdzić, czy istniejący writer `kb3-p0` nadal aktywny; jeśli nie, odnotować przerwanie ciągłości. Sprawdzić również lokalne źródła M0 (opcjonalne `KB3_M0_REPORT`, `KB3_M0_AUDIT`) przed wznowieniem panelu, aby nie utracić wcześniej skonfigurowanego widoku. Na przyszłość rozważyć trwałe podłączenie słownika w istniejącej procedurze startowej, bez nowego mechanizmu i bez zmian podczas testu writera.

**UI 0.7 — kod i CI PASS, oczekuje na merge:** [PR #217](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/217), head `1b194cc2df374fa49d7285b89384ef9f402696f9`, commit UI `6c07d56614f18bc154cd39713d70df514dec5631`. Zmodyfikowano wyłącznie `ui/owner-panel/native.html` i `tests/kb3_owner_browser_smoke.py`. Jawna geometria tabel, kompaktowe karty, rozdzielenie rynków, zielony/czerwony tekst trafności, podkreślenie większej P (nie rekomendacja), zwijane szczegóły prób rozliczenia, jasny/ciemny motyw. Rozszerzenie browser smoke o 320 px obok 390 i 1280, sprawdzanie klasy trafności, wyróżnienia P, nagłówków i przepełnienia. Zweryfikowane runy [offline 48514191320](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48514191320) i [acceptance 48514191099](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48514191099): completed SUCCESS, PR open, mergeable=true w odczycie. Nie oznaczać merge ani instalacji telefonu jako wykonanych. Nie zlecać ponownie programowania tych poprawek. Po scaleniu: wdrożyć UI osobno lub po zakończeniu obserwacji, bez checkoutu kodu pod aktywnym writerem i bez zmiany jego code_sha. Odbiór Android: nazwy drużyn, czytelność wąskich tabel, Historia, Prognozy, Audyt, Kalibracja, nawigacja M0 i A8/A9, aktualność źródeł. Nie przypisywać zmianom wyglądu poprawy jakości modelu.

**48 h — W REALIZACJI:** początek 10.12 10:16 CET, pierwsza kontrola po 12.12 10:16 CET; przypomnienie ustawione na 12.12 około 11:30 (Europe/Warsaw). Wykonać istniejące `--diagnose`, sprawdzić `OBSERVED_48H`, odstępy maks. 75 minut, status cykli, stan rozliczeń i hashe. Nie restartować writera/UserLAnd i nie ponawiać aktualizacji #216 bez przyczyny. Pozostają również odbiór następnego rzeczywistego Step17, budżet całego konta przed aktywacją automatycznego recovery i trzy kwarantanny kickoff M0. GATE16/GATE17 PENDING, formalnie 15/29. Bez nowych zapytań API, zmian modeli, budżetów, harmonogramów i danych.

## Odbiór rzeczywisty Android / UserLAnd — 10.12.2026, 10:17 CET

Dowód właściciela: zrzuty terminala przed i po aktualizacji w rozmowie projektu KB3. Checkout `a1835fa09332e32ced17ff9e41c21c16a1425bfa` (#216), `KB3_WORKER_STOPPED`, `KB3_UPDATE_OK`. Pierwsza próba zatrzymania sesji przez send-keys -t =kb3-p0 nie powiodła się (nie odnaleziono panelu); ponowienie z rzeczywistym pane_id zakończone sukcesem. Kopia konfiguracji, bez ponownej instalacji i bez zmiany kluczy lub budżetu.

Diagnostyka po wdrożeniu: as_of 09:16:20 UTC, last_attempt COMPLETE, worker active/IDLE o 09:17:21 UTC, synchronization_error=null, archive_only=false. Źródło Step17 artifact 16338980231 z 09.12 21:37:42 UTC. A8/A9: 492 frozen / 120 settled / 372 pending (96 FINISHED_STATS_UNAVAILABLE, 4 FINISH_NOT_CONFIRMED, 272 FUTURE_FIXTURE). 92 rynki z 23 meczów >24 h i >48 h, 88 z 22 meczów >72 h. W porównaniu z 08.12: +240 frozen, +92 settled, -80 braków statystyk; nie przypisywać tych przyrostów wyłącznie #216, wystąpiły przed aktualizacją. Oba hashe inventory zgodne przed/po: freeze 0496f71a7aafe8443117ada9a5426df025cab2b7859caf0364837d04220be5e4, settlement 7f386e03a0e1fbc851948bd21799475ffe5ecc85fcfd7d2d48ef7e42f233715b. Odbiór pierwszego lokalnego cyklu po aktualizacji PASS. Odbiór przeglądarkowy wspólnego panelu i automatycznego recovery Step17 nadal otwarte.

Ciągłość: complete_cycles=1, since=2026-12-10T09:16:21.817398Z, observed_seconds=0, INSUFFICIENT_OBSERVATION. Najwcześniejsza kontrola 48 h po 12.12 10:16 CET, bez restartu i z zachowaniem kryterium maks. 75 minut pomiędzy sukcesami. Nie oznaczać PASS bez diagnostyki. Pozostaje odbiór UI, kolejnego rzeczywistego źródła, dalszych rozliczeń i budżetu całego konta PitchAPI; GATE16/GATE17 bez zmian.

## Kolejka operacyjna · 10.12.2026

| Stan | Zadanie | Dowód albo następny warunek |
|---|---|---|
| WYKONANE | #215, zależność `cryptography` w obu zadaniach UI | Merge [`4f4f463`](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/4f4f46360d255d7cb6266fdf06b55c1c81db5e39), head `4b8d6a7`, [offline](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48485768185) i [acceptance](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48485768088) SUCCESS, razem trzy zadania |
| WYKONANE | Priorytet Step17 i autoryzacja kolejki na GitHub | [Naturalny Run 48411156595](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48411156595), [receipt 09.12](../data/pit_sidecar/step17_native_xg_eight/2026-12-09/XG_READINESS_RECEIPT.json): 39 zgłoszeń, 16 `FETCHED`, 33 wywołania, zgodny SHA-256 szyfrogramu |
| WYKONANE | Retry metadanych GitHub, watchdog i publikacja z sesji `gh` | [#211](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/211), [#212](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/212), [#214](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/214) i odbiór `KB3_AUTH_OK` 09.12 |
| WYKONANE | Konsolidacja UI M0 oraz A8/A9 w istniejącym #208 | Merge [`fcb0256`](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/fcb025644f9985bde75b039293faa4eac76051fd), [Chromium i autentyczny ledger](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48506147305), [regresja 3.11/3.12](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48506147232); lokalny test reportera na aktualnym main odczytał 358 rozliczeń i 79 decyzji oczekujących |
| WYKONANE | Rezerwacja doby Step17, ochrona kolejki i komenda wznowienia UserLAnd | [PR #216 i kontrole](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/216/checks), regresje blokady jednego writera, przerwanego odbioru archiwum, budżetu, zmiany daty UTC i ciągłości |
| W REALIZACJI | Obserwacja regularności GitHub Actions | Opóźnienie powstaje przed startem zadań. Dokładna przyczyna pozostaje do ustalenia na podstawie kolejnych naturalnych uruchomień |
| ZBIERA DANE | M0-720 1X2 i niezależne kohorty A8/A9 | [M0 09.12 23:29 UTC](../data/pit_sidecar/m0_720_eight/2026-12-09/settle-232933898034/RECEIPT.json): 437/358/79; GATE16 i GATE17 pozostają PENDING. Potwierdzone A8/A9 na telefonie 8.12: 252/28/224 |
| DO ODBIORU | Rozliczenia A8/A9 po ostatnim Step17, aktualizacja panelu i restart UserLAnd | Prywatna diagnostyka `--diagnose`, zgodny artefakt i kontrola hashy zamrożeń. Okno 48 h wymaga obserwacji pracującego telefonu |
| ZABLOKOWANE | Automatyczne odzyskiwanie brakującego dziennego runu | Kod wymaga jednoznacznego przydziału na dany dzień UTC i braku wcześniejszej próby. Limit Step17 to 33. Pełne współdzielone saldo PitchAPI i wszystkie procesy spoza repozytorium pozostają niepotwierdzone |
| ZABLOKOWANE | Trzy przesunięcia kickoff M0 | [M0 receipt 09.12](../data/pit_sidecar/m0_720_eight/2026-12-09/settle-232933898034/RECEIPT.json): FRA `m_1ronn6` +105 min, FRA `m_264TKg` +20 min, POL `m_4dpQ5H` +30 min, pary ID PitchAPI zgodne, `automatic_settlement_permitted=false`. Powiązanie z oficjalnymi drużynami oraz wynikiem 90 min pozostaje do poświadczenia |
| DO ZROBIENIA | Ustalenie łącznego budżetu i odbiór następnego naturalnego przebiegu | Uzgodnić wszystkie kolektory w repozytorium i poza nim, zweryfikować nowy receipt oraz licznik rozliczeń na UserLAnd. [Procedura](KB3_P0_SETTLEMENT_RECOVERY_2026-12-08.md#stabilizacja-operacyjna-10122026) |

## P0 · weryfikacja incydentów CI i kolejki Step17, 10.12.2026

- Po scaleniu #212 pełna regresja M0-720 na main zakończona SUCCESS ([48367670724](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48367670724)); dwa późniejsze cykle raportów operacyjnych SUCCESS ([48408454510](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48408454510), [48431026954](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48431026954)). Three-league capture SUCCESS ([48403346446](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48403346446)); pierwotna przyczyna startup_failure pozostaje nieustalona, nie ponawiać pobrania tylko dla starego maila.
- Naturalny Step17 z 09.12 rozpoczął się 21:37 UTC ([48411156595](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48411156595), SUCCESS). [Receipt](../data/pit_sidecar/step17_native_xg_eight/2026-12-09/XG_READINESS_RECEIPT.json): 33 wywołania, 39 żądań kolejki, 16 prób FETCHED, 0 nowych xG. Potwierdza aktywną kolejkę na hoście; nie dowodzi rozliczenia 16 meczów na Androidzie. Wymaga odczytu lokalnego --diagnose i sprawdzenia następnej naturalnej próby. Bez dodatkowego dispatch i bez zmiany limitu.
- [M0-720 settle 09.12 23:29 UTC](../data/pit_sidecar/m0_720_eight/2026-12-09/settle-232933898034/RECEIPT.json): 437 zweryfikowanych freeze, 358 settled, 79 pending, +1 settlement; osobny ledger od A8/A9; GATE16 nadal PENDING.
- UI CI 08.12: job browser 147388118085 i checks 147388118045 kończą się ModuleNotFoundError: cryptography. Na main nadal brak instalacji w obu jobach. Poprawka w tej gałęzi dodaje zakres cryptography>=42,<47 zgodny z istniejącą konfiguracją CI; bez modyfikacji silnika. Odbiór dopiero po obu nowych CI SUCCESS. Nie zastępuje otwartego #208 ani odbioru telefonu.

## P0 · autoryzacja kolejki Step17, 09.12.2026

**Rzeczywisty test UserLAnd — 09.12.2026, 18:41 CET.** Właściciel potwierdził `KB3_AUTH_OK` po utworzeniu i usunięciu tymczasowego sekretu Actions przez istniejące logowanie `gh` z uprawnieniami `repo` i `workflow`. Dodatkowy token zwracał HTTP 401 `Bad credentials`. Publikację można włączyć ustawieniem `step17_publish_with_gh: true`; nadal można podać prywatny plik ograniczonego tokenu. Właściciel ustawił `KB3_STEP17_SETTLEMENT_CALL_BUDGET=33` i potwierdził aktywny PitchAPI Pro Legacy bez widocznego limitu dziennego. Test telefonu potwierdza uprawnienia do sekretów. Odbiór kolejki produkcyjnej wymaga publikacji z istniejącego writera i naturalnego przebiegu Step17. [Polecenia aktualizacji i aktywacji](KB3_P0_SETTLEMENT_RECOVERY_2026-12-08.md#jednorazowa-aktualizacja-i-aktywacja-przez-istniej%C4%85ce-logowanie-gh)

**Watchdog Step17.** #211 został scalony po poprawce rozpoznawania uruchomień pobierających źródło. Watchdog rozpatruje `schedule` i `workflow_dispatch`, weryfikuje czas względem receipt i działa z dostępem tylko do odczytu. Odczyt GitHub o 18:52 CET zwrócił `MISSING_RUN` dla 09.12.2026 UTC i raportował 0 wywołań PitchAPI. [PR #211](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/211)

**Metadane archiwów.** #212 został scalony po ponownym CI na aktualnym `main`. Wspólny odczyt ponawia przejściowy HTTP 404 dla metadanych artefaktu. Pełny audyt wykonuje teraz także istniejące testy panelu na `127.0.0.1`; połączenia wychodzące pozostają zablokowane. Odbiór produkcyjny dotyczy następnego naturalnego cyklu źródłowego. [PR #212](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/212)

## P0 · rozliczenia A8/A9, 08.12.2026

**Rzeczywisty odbiór Android / UserLAnd — 08.12.2026, 11:50 CET.** Właściciel potwierdził wykonanie kopii zapasowej, zgodność hasha historycznych zamrożeń oraz działanie nowego silnika i interfejsu. Ostatni cykl `COMPLETE` o 11:49 CET. Stan to 252 `frozen`, 28 `settled` i 224 `pending`, w tym 176 bez statystyk końcowych, 12 bez potwierdzenia zakończenia i 36 rynków przyszłych. Zaległość powyżej 24 h obejmuje 164 rynki z 41 meczów, a powyżej 48 h 92 rynki z 23 meczów. Odbiór dotyczy lokalnej instalacji P0. Potwierdzenie nowych rozliczeń ze źródła priorytetowego i limitu konta PitchAPI pozostaje otwarte. [PR #213](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/213)

Właściciel nadał rozliczeniom najwyższy priorytet. Zidentyfikowano ograniczenie selekcji Step17 do poprzedników xG, opóźnienie rzeczywistego archiwum i zależność wyników dowolnego rynku od obecności wszystkich czterech pól. Scalony [PR #213](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/213) obejmuje trwałą kolejkę w istniejącym cyklu, kontrolowany backfill, priorytet statystyk w ramach 33 wywołań i rozbudowę panelu z #208. Odbiór rzeczywistego backfillu i obu przykładów wymaga lokalnej diagnostyki. [Ustalenia i procedura UserLAnd](KB3_P0_SETTLEMENT_RECOVERY_2026-12-08.md)

## B/C – integracja mobilna A8/A9, 06.12.2026

**Android – kolejny rzeczywisty odbiór 07.12, 22:42 CET (zrzut właściciela):** UI 0.6 na 127.0.0.1:8767/native.html odczytał lokalną migawkę; ostatni COMPLETE 07.12 22:18 CET, źródło 21:08 CET, 252 frozen / 28 settled / 224 pending, 0 wywołań PitchAPI lokalnie. Netto od 06.12 14:51: +32 frozen, +24 settled, +8 pending. Nie są to liczby unikalnych meczów; brak dowodu ciągłości procesu 48h, restartu, jakości prognoz i progu kalibracji per liga/rynek. Nie przypisywać odzyskania UI do niewdrożonej poprawki #212. **P0 #212:** oba CI 47918129099 i 47918129113 completed SUCCESS (offline jobs 146973525333 i 146973515338, real M0 job SKIPPED na PR), head 8de60e7a74e8221998caa86fd89ab42ad3e883bf. Nadal draft/niescalony, mergeable=false w najnowszym odczycie, sprawdzić różnice i aktualizację gałęzi przed merge. Odbiór rzeczywistych cykli po wdrożeniu nadal otwarty. Bez nowych zapytań API, zmian writerów czy parametrów.

**Naprawa P0 metadata 404 – PR #212:** istniejący #184 dotyczył ZIP GET (fallback gh api), obecne dwa tracebacki mają wspólny `_gh_json` z `src/kb3_step16_m0_720_calibration.py` (operational `_read_host_archive` oraz V3 GitHubArchiveStore.read). Draft #212 head `8de60e7a74e8221998caa86fd89ab42ad3e883bf`, retry wyłącznie dokładnego metadata GET repo KB3 po 404, 2/5/10/20 s, maks. 5 prób, trwały błąd fail-closed, 401/403/429/inne endpointy bez retry, istniejące ZIP fallback i kontrole hash/clock/cutoff bez zmian. Dodane 4 testy offline. CI 47918129113 / 47918129099 uruchomione. Merge dopiero po PASS; guard Step16 push=CODE_PUSH_NEVER_STARTS_PROVIDER_REQUESTS, bez ręcznego rerunu providera. 47900488708 ma conclusion=startup_failure, zero jobs; commit aca28b3 dotyczył publicznego sidecaru, nie zmiany YAML; równoległy schedule M0 47904970747 SUCCESS, nie ma dowodu wyczerpania minut ani wspólnej awarii. Oddzielny blocker, brak szczegółowej adnotacji. UserLAnd pozostaje lokalnym runtime; brak bezpośredniego dostępu, nie stwierdzono aktualnej przyczyny przerwy. Nie zmieniano telefonu, writerów, prognoz, budżetów ani harmonogramów.

**Incydenty email/GitHub 07.12, kontrola 21:55 CET:** Gmail 9 powiadomień od 05.12, 2 nowe 07.12. Operational run 47905706586 job 146929529142: artifact 16097594725 sfinalizowany 19:57:58.501 UTC, HTTP 404 w _read_host_archive/_gh_json 19:57:59.160 UTC (metadata GET). Three-league run 47668194496 job 146140923337: artifact 15995771162 finalized 15:39:20.884 UTC 06.12, HTTP 404 15:39:21.754 UTC. Oba artefakty później dostępne w metadata, oba joby miały Actions:read. Hipoteza: krótkie opóźnienie widoczności metadanych po upload; nie dowiedziono przyczyny. Nie powtarzać pobrań PitchAPI; zbadać wspólny ograniczony retry wyłącznie odczytu świeżego, właśnie opublikowanego artifactu, z prawdziwym zegarem i bez przesuwania cutoff/digest. Three-league 47900488708 startup failure 07.12: jobs=[], brak ustalonej przyczyny; oddzielna kontrola konfiguracji i billing Actions. UI starsze maile nie są aktualną awarią: 47646349974 oba jobs SUCCESS. Step17 receipt 07.12 istnieje na main, observed 20:08:33 UTC, 31 calls, commit 3c404139c8a0c396ee1f15b7f641b1b1d045841b. Nie potwierdzono aktualnego stanu telefonu. Bez zmian wykonawczych, rerunów lub odpytywania providera.

**Kontrola antyduplikacyjna przed Codex:** PR #163 istniejący watchdog M0 i #196 jego fallback już wdrożone; ponownie użyć zasad z scripts/kb3_step16_schedule_watchdog.py, scripts/step16_m0_mode_guard.py i src/kb3_step16_run_policy.py (limit prób/backoff). Nie przebudowywać M0. Step17 ma MAX_CALLS=33, dzienny guard, concurrency, istniejący ranking xG last5 w src/kb3_step17_xg_priority_research.py (shadow, nie kolejka A8). Istnieje historyczny audyt kosztów Actions 30.10 oraz audyty jednostkowych limitów; nie potwierdzono wspólnego atomowego budżetu całego konta PitchAPI w odczytanych materiałach, ustalić brakujący zakres przed implementacją. #207 rozliczanie A8/A9 i reuse archiwów działa, 4 rzeczywiste settled, poprawiać pokrycie źródła, nie silnik. #201 generator owner_report z --follow 30min już istnieje, #208 serwer/UI i historia M0 gotowe częściowo; tylko integracja Android live i wspólny panel, nie nowy generator. #211 CI 47661380230 SUCCESS (offline job 146119454705, check-source SKIPPED na PR); nadal draft, bez aktywacji. Zawęzić zadanie Codexa do weryfikacji braków, A8 pending queue, reuse istniejących guardów, ewentualnego wspólnego budżetu i odbioru M0 Android w istniejącym PR. Żadnego nowego dispatch/płatnych zapytań lub zmiany modelu. Nie powtarzać dotychczasowych audytów w całości bez potrzeby.

**Step17 watchdog – rozpoczęta realizacja:** osobny draft PR #211, head `2e6a135ef0e174c40f526af36134e608a4da78de`. Dodano `scripts/kb3_step17_watchdog.py`, 7 testów syntetycznych oraz workflow `kb3-step17-watchdog.yml` (08:15 UTC, 09:15 CET zimą, 10:15 CEST latem). Odczyt stanu workflow, dziennych uruchomień main, dziennego receipt i hash szyfrogramu w checkout oraz metadanych aktualnego nieprzeterminowanego artifactu; rozróżnia brak runu, run w toku, brak sukcesu, brak/niezgodność receipt, brak świeżego artifactu. Nie pobiera ZIP, nie dowodzi jego zawartości; 0 provider calls, tylko permissions contents/actions read, bez dispatch. Nie scalono ani nie aktywowano harmonogramu. Do odbioru CI, ręczny read-only check na main, następny zaplanowany cykl. Automatyczny recovery zarezerwowany do osobnego PR po potwierdzeniu współdzielonego budżetu i idempotencji. Codex: audyt łącznego budżetu oraz priorytetowego pokrycia A8 w ramach istniejącego limitu, osobno dokończenie istniejącego PR #208 M0/UI 0.7 bez tworzenia duplikatów. Nie powtarzać A7, migracji, dispatch 06.12 ani odbioru 0.6; ostatnie potwierdzone 220 frozen / 4 settled / 216 pending. Bez zmian działającego writer/parametrów/M0/TEST.

**Android – pierwsze rzeczywiste rozliczenia po odzyskaniu Step17, 06.12, 14:58 CET (dowód właściciela):** latest-report status COMPLETE, as_of 2026-12-06T13:51:38.345135Z, source_artifact_id=15987479007, source_host_utc=2026-12-06T12:34:51Z, source_result_observations=48, frozen=220, settled=4, pending=216, counters={}. Względem poprzedniego potwierdzonego snapshotu 216/0/216: netto +4 zamrożenia i +4 rozliczenia; nie przypisywać tych przyrostów do ostatniego pojedynczego cyklu (puste counters), nie utożsamiać 48 obserwacji z 48 unikalnymi meczami ani 4 rozliczonych rynków z 4 meczami. Pierwsze owner-evidence pełnego obiegu po aktualizacji źródła: GitHub Step17 -> Android A8/A9 -> rozliczone rynki. Nie oznacza walidacji skuteczności lub gotowości kalibracji. Następne: ponowny lokalny team-map/coverage na nowym cache, potwierdzenie renderowania rozliczeń w UI 0.6, odrębne zadania: watchdog Step17 (bez ślepego retry i bez przekraczania limitu), priorytet danych A8 w ramach budżetu, M0 live reader. Nie powtarzać migracji/A7/dispatch Step17 06.12. Bez zmian silnika, parametrów i harmonogramów.

**Step17 odzyskanie źródła 06.12 – potwierdzone GitHub:** właściciel uruchomił workflow_dispatch main, run 47650006113. Jobs 146083639800 i 146083714980 completed SUCCESS, w tym zapis main i upload. Artifact 15987479007, host 2026-12-06T12:34:51Z, digest sha256:07e0cff3b6b27c28a965bfd3d50dbc1c6dbfc7f9716dceaa87f5d8515d368005. Receipt 06.12 w main potwierdza 31/33 zapytań w tym workflow (nie łączny budżet konta), 8 lig, 7 wybranych meczów, 6 zweryfikowanych nowych xG, 170 cumulative, provider errors {}, jedna rozbieżność NATIVE_SHOT_VS_FULL_MATCH_XG_DISAGREE odrzucona, 18 przyszłych celów / 0 pełnych par last5, GATE17 PENDING. Nie uruchamiać ponownie Step17 tego dnia. Android ma odebrać nowy artifact w istniejącym cyklu kb3; sprawdzić last-attempt/latest-report (source_artifact_id=15987479007, source_host_utc, source_result_observations, frozen/settled/pending/counters), po potwierdzeniu nowego źródła powtórzyć lokalny team-map/coverage. Brak dowodu faktycznego rozliczenia A8 na nowym źródle. Przyczyna pominięcia cron nieustalona; watchdog i pokrycie rozliczeń oraz M0 nadal otwarte. Nie zmieniono kodu silnika, limitów ani harmonogramów.

**Step17 – potwierdzenie braku uruchomienia 06.12, 13:20 CET (dowód właściciela):** dwukrotne `gh run list --workflow kb3-step17-native-xg-eight-daily.yml --created 2026-12-06 --limit 20` zwróciło `no runs found`. Aktualny YAML main zawiera cron `41 6 * * *` (07:41 CET), workflow_dispatch, grupę concurrency cancel-in-progress=false; skrypt ma dzienny guard na istniejący XG_READINESS_RECEIPT. Nie ma dowodu awarii konkretnego joba; nie ustalono powodu braku triggera. Status workflow i dostępny łączny budżet PitchAPI wymagają sprawdzenia. Konektor nie udostępnia dispatch nowego runu. Zalecenie: pojedynczy dispatch main po potwierdzeniu aktywności, braku dzisiejszego runu i wolnych maks. 33 zapytań w budżecie; następnie zweryfikować nowy artifact i automatyczny cykl Android, pokrycie rozliczeń. Długofalowo niezależna kontrola brakującego dziennego receipt, nie ślepe retry po błędzie; nie dodawać płatnych wywołań bez kontroli łącznego budżetu. Nie zmieniono workflow ani nie uruchomiono API. UI 0.6 pozostaje działający.

**UI 0.6 – odbiór fizyczny Android 06.12, 13:09 CET (zrzuty właściciela):** port 8767 działa, odczyt lokalnej migawki, historia 54 mecze / 216 rynków, jawne nazwy drużyn (Cracovia – Widzew Łódź), grupowanie i kolumny obu modeli widoczne, ekrany audytu i kalibracji wyświetlają brak próby (0 settled), filtry widoczne. Odbiór wyświetlania PASS, nie pełny test wszystkich interakcji. Ostatni COMPLETE 12:25 CET, źródło 05.12 16:54 CET, 216 pending, 0 settled; brak nowych dowodów Step17. Drobne poprawki UI: ucięte etykiety select na wąskim ekranie, nazwy lig w audycie/kalibracji nadal skrócone, kompaktowy układ kalibracji. Priorytet źródło i rozliczenia, następnie M0; nie powtarzać odbioru nazw ani migracji. Użytkownik nie przesłał jeszcze wyniku gh run list z filtrem daty 06.12. Nie uruchomiono dodatkowych zapytań API ani nie zmieniono writerów.

**UI 0.6 – właściciel, Android 06.12, 13:07 CET:** PANEL_V06_READY; lokalny generator team-map zakończony: 169 nazw, 0 konfliktów, 108/108 drużyn ledgeru rozpoznanych, mature_pending_matches=25, finished_in_cache=0, with_stats_receipt=0, provider_api_calls=0. Źródło 05.12 15:54:31 UTC, artifact 15940945267. Start tmux kb3-ui06 z portem 8767 wydany bez widocznego błędu; odbiór przeglądarkowy 0.6 jeszcze brak. Właściciel pokazał gh run list Step17, najnowszy sukces 47538831418 (zweryfikowano przez GitHub: oba jobs SUCCESS, artifact 15940945267 utworzony 05.12 15:54:31 UTC, zgodny z telefonem). Kolejny planowany cron 06.12 06:41 UTC (07:41 CET) nie ma widocznego uruchomienia w dostarczonym wykazie; nie ustalono powodu, nie mylić z awarią telefonu. Diagnoza: telefon czyta najnowszy potwierdzony udany artifact, brak 25 zakończonych tożsamości w badanym cache i brak stats receipt. Potrzeba najpierw świeżego źródła, następnie niezależnej kontroli pokrycia statystyk A8. Nie uruchomiono dodatkowych pobrań PitchAPI ani nie zmieniono budżetów/harmonogramów. Następne: potwierdzić ekran 0.6 z nazwami, sprawdzić pełną listę dzisiejszych uruchomień i status workflow; ewentualny pojedynczy dispatch tylko w ramach dostępnego budżetu; po nowym COMPLETE powtórzyć diagnostykę pokrycia. Zachować istniejące A7, ledger i writer.

**UI 0.6 – odbiór CI:** przypięty head `42c3fca98d854a1ce1b4b858bd7cd00fb5492a5a`, wszystkie trzy runy 47646349972 (offline), 47646349974 (acceptance), 47646349984 (one-pass) zakończone SUCCESS. Log job 146072080151 potwierdza BROWSER_SMOKE_PASS i NATIVE_BROWSER_SMOKE_PASS; job 146072079955 rzeczywisty przypięty ledger M0 293 settled. Testy mobilne są syntetyczne, nie odbiorem Android 0.6. PR #208 nadal draft/niescalony, mergeable=false w najnowszym odczycie; nie wykonywać merge bez weryfikacji. Przygotowany podgląd obok 0.5: osobny katalog panel-v06, tmux kb3-ui06 i port 8767, istniejący writer i port 8765 bez zmian. Lokalny generator nazw/diagnostyki korzysta z istniejącego modułu restore z przypiętego silnika 81c37587; tylko agregaty do odbioru. Ostatni dostępny wpis Step17 w wyszukiwaniu commitów: 05.12 15:54:31 UTC `dab46efef2a28bc73c8e7b80715b19dacbb5ce30`; receipt 06.12 nadal 404. Historia uruchomień całego workflow niedostępna przez użyte akcje konektora, odczyt przez gh run list na telefonie; bez dispatch/retry i bez nowych płatnych zapytań. Następny warunek: właściciel uruchamia podgląd 0.6 i podaje agregaty pokrycia oraz status Step17. Nie powtarzać CI tej rewizji bez zmian.

**UI 0.6 – rozpoczęte poprawki (06.12):** na istniejącym PR #208, head `42c3fca98d854a1ce1b4b858bd7cd00fb5492a5a`, zgrupowano rynki według pełnej tożsamości meczu, kompaktowe kolumny O/U obu modeli, filtr modelu i minimum P jednej strony (bez uśredniania), polskie nazwy lig, ostrzeżenie o źródle starszym niż 24h, wyraźny charakter ligowy A8. Lokalny słownik team-map z manualnym importem/--teams; nowy `scripts/kb3_owner_native_team_map.py` odzyskuje wyłącznie jawne pola name z istniejących zaszyfrowanych fixture receipts, sprawdza cache i autentyczność restore, odrzuca konflikty, nie zgaduje nazw, wypisuje tylko agregaty pokrycia dojrzałych pending/finished/stats. Brak rzeczywistego odbioru nazw i pokrycia; bez nowych provider calls. Step17 05.12: 31/33 calls, 7 wybranych meczów (6 zweryfikowanych xG), 41 przyszłych celów, 0 pełnych par last5; brak receipt 06.12 w main w momencie odczytu. Selektor Step17 jest przeznaczony do xG, maks. 8 wcześniejszych meczów, nie do pełnego rozliczenia A8. Przyczyna dzisiejszego braku archiwum wymaga historii Actions; brak stats receipt nie jest tym samym co brak wyniku bramkowego. CI offline 47646254761 SUCCESS; browser run 47646249521 FAIL z powodu dwóch dopasowań selektora tekstu kalibracji, poprawiono w 42c3fca9; finalne CI 47646349972/47646349974/47646349984 uruchomione, wynik do potwierdzenia. PR draft, mergeable=true w odczycie, bez wdrożenia. Dokumentacja docs/KB3_OWNER_UI_V6_ANDROID_2026-12-06.md na branch. Następne: potwierdzić CI i nazwy na rzeczywistym cache, sprawdzić Step17 i pokrycie rozliczeń, przygotować osobną instalację 0.6, M0 dalej otwarty. Silnik 81c37587, baza, harmonogramy i chroniony TEST bez zmian.

**Odbiór fizyczny Android 06.12, 12:45 CET — dowód właściciela:** panel 0.5 na 127.0.0.1:8765/native.html wyświetlił rzeczywistą lokalną migawkę, 216 frozen, 0 settled, 216 pending, ostatni cykl COMPLETE 12:25 CET, source host 05.12 16:54 CET, 0 provider calls; ekran prognoz 12 zapisów rynku, oba modele i daty zamrożeń. Serwer kb3-ui i writer kb3 uruchomione osobno. Odbiór częściowy ekranu prognoz PASS, bez potwierdzenia pozostałych zakładek. Do poprawy: uprawniony słownik drużyn (bez zgadywania), grupowanie rynków w jedną kartę meczu i kompaktowy układ, M0 live reader, rozróżnienie świeżości źródła i cyklu, wyjaśnienie ligowego charakteru A8. Sprawdzić dostępność nowych archiwów Step17 i brak rozliczeń; nie utożsamiać COMPLETE z nowymi danymi. Nie zmieniano silnika ani harmonogramu; PR #208 nadal do odbioru/scalenia.

**Odbiór częściowy 06.12, 12:34 CET (dowód właściciela):** tmux kb3 aktywny; dwa automatyczne cykle COMPLETE 11:23:38 i 12:25:13 CET, EXIT_CODE=0, provider_api_calls=0 w obu. Pierwszy odstęp około 61,5 min; potwierdzenie działania w obserwowanym okresie, nie 48h i nie restart. UI head `67a708f4cd91ab83b1838ab53f899d6e9781d6e2`: offline 47640423139 SUCCESS, acceptance 47640423078 SUCCESS (job 146053304115: BROWSER_SMOKE_PASS i NATIVE_BROWSER_SMOKE_PASS; job 146053303866: rzeczywisty przypięty M0 ledger 293 rozliczenia), one-pass 47640423051 SUCCESS. PR #208 nadal draft/niescalony, ostatnie mergeable=false wymaga ponownego sprawdzenia przed scaleniem. Następny: lokalny podgląd A8/A9 w odrębnym katalogu i tmux kb3-ui, bez zmiany przypiętego silnika 81c37587, bez ponownego uruchamiania A8/A9, bez odczytu PEM. Odbiór fizyczny telefonu i integracja M0 nadal otwarte. Nie powtarzać dotychczasowych testów bez nowych zmian.

Kontynuacja istniejącego draft PR #208, nie nowy silnik. Wersja panelu 0.5: osobny lokalny ekran A8/A9, odczyt raportu latest-report i przypiętego native.sqlite w mode=ro/query_only, sprawdzenie hashów, liczników i czasu, oddzielna ostatnia próba i ostatni COMPLETE. Prognozy/historia, trafność, Brier/log loss i postęp kalibracji per liga/rynek, brak fikcyjnych danych i brak kursów. Nie otwiera PEM ani kohorty; nie uruchamia A8/A9, nie zmienia modelu, harmonogramów, chronionego TEST ani API. Loopback-only, osobny endpoint bez cache. Nazwy drużyn nadal wymagają uprawnionego słownika. Dokumentacja na branch ui/kb3-owner-panel-v1: docs/KB3_OWNER_UI_V5_ANDROID_2026-12-06.md. Offline CI wcześniejszej rewizji 1c06657056d58c1edfcf759a5dca88848c618784 run 47640358907 SUCCESS; dodany test Chromium native na rewizji 67a708f4cd91ab83b1838ab53f899d6e9781d6e2, komplet CI tej rewizji jeszcze niepotwierdzony. Porównanie gałęzi: brak nakładających się plików z main w sprawdzonym zakresie, PR mergeable=true; nadal draft i niescalony. Następne: potwierdzić CI, lokalny odbiór Android z prawdziwym stanem, dopiero potem scalenie/wdrożenie. M0 live reader wymaga pełnego klonu i zależności, brak jego odbioru na Android. Automatyzacja i 48h nadal do potwierdzenia; nie powtarzać A7, migracji ani testów już zaliczonych bez przyczyny.

## Migracja A8/A9 na Android / UserLAnd — 06.12.2026 (dowód właściciela)

**Android pierwszy rzeczywisty cykl COMPLETE — 06.12.2026 10:20:37.898394 UTC (dowód właściciela, screenshot last-attempt i latest-report):** kod `81c37587ea886cfadd6cfd81ef551e74948e36b9`, frozen=216, settled=0, pending=216, counters={}, provider_api_calls=0. Zachowana liczebność ledgeru; wcześniejszy read-only test 216/216 hash i zgodność numeryczna. PR #210 push CI 47637057620 SUCCESS. Status migracji: ANDROID_FIRST_CYCLE_COMPLETE_OWNER_EVIDENCE, nie oznacza nowych zamrożeń/rozliczeń ani niezależnego audytu wszystkich host receipts. Następne: godzinowy scheduler w UserLAnd, logi, kontrola stanu po wygaszeniu ekranu i utracie sieci, 48h odbiór; brak gwarancji startu po restarcie/ubiciu aplikacji. Windows wyłączony jako writer, zachować kopię awaryjną i nie uruchamiać obu równolegle. Nie powtarzać A7 ani transferu. Nie zmieniano harmonogramów GitHub ani M0/TEST/API.

**PR #210 MERGED** `81c37587ea886cfadd6cfd81ef551e74948e36b9`, PR CI 47636988640, job 146042363253: 38+37=75 PASS, w tym test zgodności prawdopodobieństw i odrzucenia fałszywego hash/host. PR #209 push CI 47636624720 SUCCESS. Do pobrania kompletna przypięta rewizja #210 na telefon, zmienić wyłącznie code_sha w lokalnej konfiguracji, pozostawić A7 i native-cycle. Odbiór rzeczywisty Android nadal PENDING, bez automatyzacji. Nie powtarzać diagnostyki 216/216 bez przyczyny. CI push #210 do potwierdzenia.

**Diagnostyka zamrożeń (Android, 06.12):** TOTAL=216, HASH_OK=216, EXACT=153, NUMERIC_CLOSE=216 (rel/abs 1e-12); pozostałe 63 różnią się wyłącznie w granicach tolerancji. Poprawka izolowana do NativeLedger: zgodność numeryczna 1e-12, ścisły schemat i wartości skończone [0,1], suma 1, push=0 dla linii połówkowych. Bazowy CountLedger pozostaje ścisły. Hash zamrożenia, hash hosta, parametry, definicje, czasy i oryginalne prawdopodobieństwa niezmienione. Test syntetyczny odtwarza drift oraz odrzuca modyfikację z przeliczonym hashem bez oryginalnego poświadczenia. Nie zmieniano danych prywatnych. Przed aktywacją: CI i nowa przypięta rewizja, potem rzeczywisty cykl telefonu i porównanie historii. Brak rozliczeń 0/216 w kopii — obserwować dostępność wyników, nie domniemywać skuteczności. Windows pozostaje jedynym awaryjnym wariantem; nie uruchamiać obu writerów jednocześnie.

**Aktualizacja 06.12:** właściciel pokazał SQLite integrity_check=ok, 216 zapisanych zamrożeń, 0 rozliczeń na przeniesionej bazie; to nie 216 odrębnych meczów. PR #209 MERGED `4b1ec506d5ae5bc500b27c24d96783576794042a`; CI PR run 47636448873, job 146040629244, 38+36=74 testy PASS, w tym test tolerancji metryk. Android nadal bez COMPLETE. Następny krok: read-only porównanie prawdopodobieństw 216 zamrożeń i hashy, przed ponownym cyklem. Nie nadpisywać bazy, model pin ani raportu A7. CI main i faktyczne działanie wymagają weryfikacji.

- Windows: właściciel potwierdził pierwszy cykl COMPLETE i pokazał zadanie KB3-Native-A8-A9 w stanie Ready przed migracją. Nie ma jeszcze niezależnego odbioru liczników live.
- Debian ARM64: instalacja Python/cryptography/gh, logowanie i import modułu --help PASS; kopia A7 i native-cycle wypakowana, bez publikacji danych. Pierwsza próba FAILED A7_REPORT_RECOMPUTE_DRIFT, provider_api_calls=0.
- Diagnostyka właściciela: COHORT_HASH_OK=True, SPLIT_OK=True, 32/32 fits, PARAMETERS_EXACT=True, FITS_EXACT=False, FITS_NUMERIC_CLOSE=True (rel/abs 1e-12). Nie nadpisywać A7_REPORT: hash raportu jest pinem istniejącego ledgeru.
- Poprawka: tolerancja rel/abs 1e-12 wyłącznie dla skończonych float metryk MAE/NLL walidacji/oceny. Parametry, struktura, liczebności, hash danych, dowody hosta i historyczne zamrożenia nadal ścisłe. Testy regresji syntetyczne. Stan: PR/CI do odbioru, bez aktywacji na telefonie. Dalsza kontrola: istniejący ledger może wymagać odrębnej diagnostyki odtwarzania prawdopodobieństw; nie osłabiać bez dowodu.
- Następne: potwierdzić CI i aktualną rewizję kodu przed ponownym cyklem na telefonie, zachować pierwotny raport i ledger, sprawdzić świeży last-attempt i liczniki. Jeden aktywny writer, Windows wyłączony na czas próby; automatyzacja Android dopiero po COMPLETE i weryfikacji historii. Bez zmian M0, TEST, API i harmonogramów GitHub. Nie wysyłać klucza ani danych prywatnych.

## Bieżące zadania właściciela — aktualizacja 04.12.2026 (A–D)

**Decyzja właściciela 03.12:** trening i ocena na statystykach PitchAPI mogą być prowadzone bez odpowiedzi dostawcy i bez kursów. Nie oznacza to potwierdzenia zgodności z Superbet. Zakup API z kursami Superbet pozostaje do późniejszej decyzji właściciela; bez dodatkowych zakupów i zapytań. Ta decyzja zastępuje wcześniejszy wymóg odpowiedzi PitchAPI jako warunku rozpoczęcia A7.

**Decyzja właściciela 02.12:** wyłącznie Superbet jako operator w A6–A9 i D; STS pominięty, nie blokuje odbioru. PitchAPI pozostaje źródłem statystyk. Wcześniejsze wzmianki o STS są historyczne.

| Zadanie | Stan / następny krok |
| --- | --- |
| A — źródła pozabramkowe (#190) | A5 VALUE_CHECK_DONE; A6 PERIOD_LABELS_AND_ADDITIVITY_VERIFIED 7329/7335; ARCHIVE_HOST_BYTES_VERIFIED_ALL_210; PR #204 MERGED_AND_VERIFIED. Decyzja 03.12: rezygnacja z obowiązkowego potwierdzenia definicji przez PitchAPI przed A7. Zezwolenie na lokalny trening badawczy własnych wartości PitchAPI po eksporcie #204, osobne metryki RETRO (bez historycznego PIT). Superbet: zgodność wyników i reguł pozostaje niepotwierdzona; kontrola empiryczna równolegle, bez automatycznego zatwierdzania i bez pinów operacyjnych. A7: [PR #205](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/205) MERGED_AND_VERIFIED (60 testów PR PASS, main push PASS); OWNER_RETRO_FIT_REPORT_ACCEPTED — 05.12.2026 właściciel odzyskał PEM/index i dostarczył A7_REPORT.json. Kontrola raportu PASS: schema kb3-p2-native-retro-fit-v1, 7329 = 5133 TRAIN + 1096 VALIDATION + 1100 EVALUATION, komplet 32 fitów (8 lig × 4 pola: corners/fouls/total_shots/ShotsOnTarget), poprawne parametry i liczebności, 0 nowych wywołań provider API. SHA256 pliku b196948ba89841802b017cb1700aadded53c63797144f242e6f9b047b115760a. Raport zgodny strukturalnie; niezależne przeliczenie z prywatnego cohort/receipt nastąpi lokalnie przy A8/A9. RETRO, bez dowodu historycznego PIT, zgodności Superbet, rozliczeń operacyjnych, kursów/ROI ani promocji. Nie publikowano prywatnego raportu ani danych; A8/A9: #206 foundation oraz [PR #207](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/207) CODE_INTEGRATED_AND_TESTED / OWNER_ACTIVATION_REQUIRED, 73/73 PR i main PASS. Adapter istniejącego Step17 encrypted source (33-call cap, ograniczone pokrycie), lokalny runner/ledger/retry, hash-only workflow host, kalibracja 100/50, refit candidate 30/50, instalator godz. Windows. Brak rzeczywistego host dispatch, local scheduler registration, live forecast/settle/calibration/refit. Po A7: aktualizacja lokalnych skryptów, gh login, pierwszy realny cykl, rejestracja zadania. Nie wysyłać prywatnych danych do publicznego repo. **Blokada A7 WAITING_FOR_OWNER_KEY z 04.12 zamknięta 05.12 na podstawie odzyskania PEM/index i dostarczonego raportu. A7 OWNER_RETRO_FIT_REPORT_ACCEPTED; nie powtarzać A5/A6/A7 bez nowej przyczyny. A8/A9 nadal OWNER_ACTIVATION_REQUIRED: aktualizacja lokalnego kodu do merge #207, gh auth, config z istniejącymi lokalnymi plikami, pierwszy realny cykl i dopiero po sukcesie zadanie godzinowe.** Nie zmieniać M0 ani TEST. Nie ponawiać kontaktu z PitchAPI, audytów, ZIP, staging, CI #204. |
| B — interfejs użytkownika | **W TRAKCIE — panel 0.4 w [draft PR #208](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/208).** Kod v0.3: oba CI SUCCESS (47314000063, 47313999991). V0.4: lokalny serwer read-only 127.0.0.1, jeden przycisk aktualizacji, opcjonalny start istniejącego generatora #201 --follow co 30 min, prywatny pakiet bez cache, kontrola Host/Origin i ścieżek. CI testów HTTP PASS (47315417442). Rzeczywisty odczyt zweryfikowanego ledgeru M0: 293 rozliczenia, przypięty main 1e23c43b, job 144980864324 PASS; bez publikacji wierszy. Browser CI 47315355287 FAIL przed testem (Playwright 1.51 nie obsługuje Ubuntu 26.04); naprawa acb93f51 pin Ubuntu 24.04, kolejny [run 47315545866](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/47315545866) SUCCESS — rzeczywisty Chromium desktop/mobile viewport (syntetyczne dane), odświeżanie, zachowanie danych po błędzie, statyczny cache offline; rzeczywisty ledger ponownie 293 PASS. UI offline 47315545828 SUCCESS. Nie oznacza odbioru na urządzeniach właściciela. [Instrukcja 0.4](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/ui/kb3-owner-panel-v1/docs/KB3_OWNER_UI_V4_2026-12-04.md). Brak rzeczywistego importu prywatnego raportu na urządzeniach, słownika, automatycznej synchronizacji Android, hostingu i merge. Następne: lokalny odbiór Windows, uprawniony słownik i prywatny transport/HTTPS Android; nie powtarzać zaliczonego testu Chromium bez zmiany kodu. Nie publikować danych. |
| C — graficzny audyt i kalibracja | **W TRAKCIE — C1/C2 kod częściowo gotowy w draft PR #208 v0.2.** Import istniejącego kb3-readonly-holdout-weekly-research-v1; trafność/Brier/log loss/ECE, per liga i tydzień, dokładnie parowane 3 modele, osobne FIT100/HOLDOUT50/strict post-review, raw/calibrated, reliability SVG i n, GATE16. Audyt ma odrębną migawkę; nie sumować kohort, nie utożsamiać ECE5 z ECE10, nie promować modeli. Brak rzeczywistego odbioru, pełnych danych wszystkich rynków, A7/A8/A9 i automatycznego transportu. Nie powtarzać silnika audytu. |
| D — rzeczywiste kursy | ODŁOŻONE — decyzja o API z kursami należy do właściciela. Po odrębnej zgodzie podłączyć zatwierdzone pakiety wyłącznie Superbet przez istniejący adapter #201, dokładna tożsamość rynku/okresu/strony/linii i dowód czasu. Minimum 1.20 włącznie wyłącznie dla rzeczywistych cen, brak ceny i ROI = null; bez dodatkowych płatnych zapytań lub zakupów. |

B oraz C1/C2 częściowo zaimplementowane w draft PR #208 v0.4, odczyt rzeczywistego ledgeru PASS, Chromium smoke PASS, bez odbioru prywatnego raportu na urządzeniach; D odłożone. Oddzielna weryfikacja naturalnych cykli samouczenia i HOLDOUT pozostaje zadaniem odbiorczym; nie tworzyć ponownie treningu. Formalny GATE17 pozostaje niezależny od warunkowego odbioru 167/3. Nie zmieniano harmonogramów, modeli, chronionego TEST ani zatwierdzeń.

## Bieżąca kolejka operacyjna · 30.11.2026 20:02 UTC

| Obszar | Ostatni pomiar | Następny dowód |
| --- | --- | --- |
| M0 + badawczy kalibrator | 359 M0 / 346 host proofs / 285 settle. Rzeczywisty fit osobnej wersji na 47 parach, 13 zamrożeń shadow. | Osobny host proof i naturalne wyniki dla tej wersji, parowane metryki i przedziały. Wskaźnik raportu pozostaje na M0. |
| P2 / P3 | Pięć niezależnych rynków ma nieodebrane reguły. xG 137 zweryfikowanych obserwacji, ostatnio +5, 0/7 pełnych par last5. | Przyjęte definicje operatora i dostawcy, źródłowe pakiety, dojrzałe wyniki P2. Dla P3 komplet konkretnych last5, piny TRAIN i niezależne publikacje. |
| Publikacja | Weryfikacja na realnej migawce, pierwszy prywatny raport 66 spotkań / 330 wierszy. | Prywatny czytnik odświeża dostępne przyszłe spotkania na podstawie bieżącego main i gałęzi stanu. |
| GATE14/16/17 i HOLDOUT | Formalne bramki otwarte, GATE17 opisowo 167/3. | Odnotować kolejny rzeczywisty naturalny run po #200. |

[Odbiór i polecenia](KB3_OPERATIONAL_ACCEPTANCE_2026-11-30.md) · [Rejestr zmian](ZMIANY.md)

## Decyzja właściciela — GATE17 warunkowy odbiór, 30.11.2026

Ta decyzja ma pierwszeństwo przed wcześniejszym wymogiem oczekiwania na 5 dalszych tygodni jako warunkiem kontynuacji projektu. **Odbiór opisowy warunkowy:** minimum 150 identycznych, rozliczonych i poświadczonych forward meczów trzech silników z minimum 3 ISO-tygodni. Ostatni niezależny audyt [P0–P4](KB3_ONE_PASS_ACCEPTANCE_REPORT_2026-11-30.md) potwierdził 167/3; kryterium opisowe spełnione. Nie wybierać Championa: CatBoost ma najwyższą trafność (58,68%), Elo-only najniższe Brier i log loss (0,56458/0,95249). Osiem tygodni pozostaje wyłącznie warunkiem wiarygodniejszej inferencji tygodniowej, a nie blokadą eksploatacji istniejących prognoz. CI95 do tego czasu pozostaje null; formalny GATE17 nadal PENDING, bez fałszywego PASS. Nie zmieniać historii ani 15/29.

Istniejące harmonogramy GitHub Actions zbierają dane, zamrażają prognozy, rozliczają i oceniają jakość w tle. Dopuszczone są wersjonowane eksperymenty i trening kandydatów na kwalifikujących się danych TRAIN, z niezależnym późniejszym audytem. Nie refitować na FIT/HOLDOUT jako niezależnym teście ani nie zmieniać automatycznie aktywnego modelu; brakujące dane P2/xG pozostają blokadą ich aktywacji, a nie działania M0. Nie uruchamiać dodatkowych płatnych zapytań i nie przywracać automatyzacji godzinowej ChatGPT. Zmiana raportowania statusu opisowego nie jest implementacją automatycznego retreningu.

## Kolejka po jednorazowym odbiorze P0–P4 · 30.11.2026

Obowiązująca kolejka wynika z [raportu odbioru](KB3_ONE_PASS_ACCEPTANCE_REPORT_2026-11-30.md) i ostatniego rzeczywistego settle ośmiu lig. Poniżej pozostaje historia wcześniejszych checkpointów. [ZMIANY.md](ZMIANY.md)

| Obszar | Stan po odbiorze | Następny wymagany dowód |
| --- | --- | --- |
| P0 HOLDOUT50 | Naprawa spójnego odczytu z rewizji settle. Odtworzono oba błędy wejściowe i przeprowadzono audyt read-only. | Pierwszy kolejny naturalny cykl istniejącego harmonogramu `NIEPOTWIERDZONY` do chwili pojawienia się jego logów. |
| P1 M0 / GATE16 | 285 rozliczonych i 346 poświadczeń. FIT 100, HOLDOUT 50, post-fit 138, strict post-review 20. `GATE16=PENDING`. | Większa niezależna kohorta zamrożona po 23.11 02:47:33 UTC, z dowodem przed cutoff i rozliczeniem po maturity. |
| P1 GATE17 | 167 identycznych meczów, 3/8 tygodni. `CI95=null`, `GATE17=PENDING`. | Pięć kolejnych niezależnych tygodni i rzeczywisty bootstrap tygodniowy na dokładnie wspólnych meczach. |
| P2 #190 | Kod Poisson/ujemny dwumianowy i append-only ledger w `main` przez #194. Osiem `UNKNOWN`. | Zatwierdzona semantyka 90 min oraz definicja operatora per rynek i rewizja, potem oryginalny dowód zamrożenia i wyniku. |
| P3 xG / ensemble | Prototyp badawczy. Ostatni pomiar źródeł 0/17 pełnych par last5, V3-R 0 nowych prognoz. | Uprawnione źródła as-of z obiema piątkami, przypięty TRAIN oraz poświadczone oryginalne zamrożenia bazowe i wcześniejsze wagi ensemble. |
| Trzy shifted / GATE14 strict / prywatny magazyn | Tożsamości natywne zachowane w kwarantannie. Brak dowodu pierwszej publikacji. Dostęp do magazynu `NIEPOTWIERDZONY`. | Lokalna weryfikacja obu stron i oficjalnego wyniku 90 min. Osobno potwierdzenie praw dostawcy i konfiguracji magazynu. |
| P4 automatyzacja | Podsumowanie jednorazowego odbioru. Harmonogramy natywne bez zmian, godzinowa automatyzacja ChatGPT pozostaje wyłączona. | Stan kolejnego audytu ustala rzeczywisty receipt i log istniejącego cyklu. |

Formalnie 15/29 według dotychczasowego rejestru. W najnowszym forecast jest 356 zamrożeń. Liczba dowodów hosta z ostatniego settle wynosi 346. Ledger legacy ma osobną populację. [Receipt settle](../data/pit_sidecar/m0_720_eight/2026-11-30/settle-032905190112/RECEIPT.json) · [Receipt forecast](../data/pit_sidecar/m0_720_eight/2026-11-30/forecast-034245232104/RECEIPT.json)

---

## Aktualizacja obowiązującej kolejki — 30.11.2026

Poniższa aktualizacja zastępuje nieaktualne statusy i liczniki historycznej migawki 24.11, która pozostaje niżej jako dokument dowodowy. Zawsze sprawdzać późniejsze wpisy [ZMIANY.md](ZMIANY.md) i rzeczywiste receipts. Nie ponawiać zadań zakończonych.

| Obszar | Stan 30.11 | Następna akcja |
| --- | --- | --- |
| ESP host proofs / TUR 9 / PR193/196/197 | ZAKOŃCZONE | Nie powtarzać napraw. Naturalny cykl 30.11: 346 poświadczonych, 285 rozliczonych; kolejny forecast +10 = 356 zamrożonych, nowych proofs nie zakładać. |
| P0 HOLDOUT50 | OTWARTE | Naprawić drift bazy względem settle receipt bez osłabiania guardów; rzeczywiste CI i niezależny review. |
| P1 audyt i GATE16 | CZĘŚCIOWO WYKONANE | Audyt 285 i per liga/bin zweryfikowany; 138 post-fit nie oznacza strict post-review, T=.7 nie zmieniać. |
| P1 GATE17 | ZBIERA DANE | 167 wspólnych, 3/8 tygodni; 5 dalszych bloków, CI95, pełne porównanie challengerów. |
| P2 issue #190 / PR194 | DRAFT, NOWE REGRESJE | Kod i 3 nowe testy w head 1cc14dc6f216f012af8d6074a55bd46052657cb2, CI niepotwierdzone. Osiem UNKNOWN; nie zatwierdzać bez dowodów. Następnie syntetyczny prototyp pozabramkowy i osobny ledger po odbiorze targetu. |
| P3 xG5/V3-R | AUDYT WYKONANY, BADANIA OTWARTE | Nie duplikować ablacji 1457/625. Przygotować niezależny forward challenger xG/ensemble na poświadczonych danych, bez auto-promocji. |
| 3 shifted / GATE14 strict / private store | ZABLOKOWANE DOWODEM | Lokalny dowód źródeł i zgodności; nie żądać sekretów, nie publikować plaintext, nie blokować innych prac. |
| P4 automatyzacja | GODZINOWA WYŁĄCZONA | Jednorazowy kompleksowy cykl Codex według [specyfikacji i kryteriów odbioru](KB3_CODEX_ONE_PASS_ACCEPTANCE_2026-11-30.md); istniejące harmonogramy GitHub Actions bez zmian. |

Formalnie 15/29. Bez dodatkowych płatnych zapytań, refitu, promocji i naruszania TEST. Szczegóły metryk i dowodów w wpisie KB3-P1-P4-AUDIT-AND-ACTIVE-QUEUE w ZMIANY.md.

---

**Checkpoint:** 24.11.2026, Europe/Warsaw. **Jedyny punkt odniesienia dla bieżących rekomendacji:** poniższa tabela *razem z najnowszym realnym M0 receipt*. Ten dokument jest migawką i **nie aktualizuje się automatycznie**. Przy następnych odpowiedziach najpierw odczytać najnowszy receipt i tę tabelę. Starsze liczby w issue #188 (60, 49 i 8) są wyłącznie historyczne.

**Zasada oznaczeń:** `WYKONANE` = działający kod/odbiór potwierdzony; `DZIAŁA — ZBIERA DANE` = mechanizm funkcjonuje, ale formalna jakość/nowa kohorta wciąż otwarte; `ZABLOKOWANE` = wymaga konkretnego dowodu lub rzeczywistego wyniku, nie powtarzać implementacji; `DO ZROBIENIA` = konkretna nowa praca, której dotąd nie zakończono. Statusy **nie** zastępują formalnych GATE.

## Najnowsza potwierdzona migawka M0, bez łączenia z innymi bazami

Źródło: [prawdziwy M0 720 eight-league settle RECEIPT z 24.11 godz. 06:05:29 UTC](../data/pit_sidecar/m0_720_eight/2026-11-24/settle-060525722082/RECEIPT.json), commit [182a5909](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/182a590980f644ca680d4532386b81efcd3833c4).

- **286** rzeczywiście zamrożonych/host-verified forward M0, **211** rozliczonych, **75** pending; `286 = 211 + 75` (PASS spójności tego reportu), w tym **+3 nowe rozliczenia**: POL `m_1P2k40`, ITA `m_08lkfg`, ESP `m_3jVoFq`.
- Dokładne uzasadnienie **75 pending w tej migawce**: **63** `RESULT_MATURITY_3H_NOT_REACHED` (czasowo niedojrzałe **w chwili tamtego runu**, nie wolno ekstrapolować na bieżącą godzinę); **9** `PROVIDER_RESULT_MISSING`, wyłącznie TUR: `m_0DtFS8`, `m_2Nqkzr`, `m_1J9qAA`, `m_4Nltap`, `m_42ahTy`, `m_0d0c1o`, `m_1lrxfA`, `m_053xJU`, `m_3tsGl4`; **3** `KICKOFF_CHANGED_REVIEW_REQUIRED`: FRA `m_1ronn6`, FRA `m_264TKg`, POL `m_4dpQ5H`. `63+9+3=75`.
- `post_fit_newly_created_settled_verified=64` w nowym raporcie M0 — to **nie** jest liczba zupełnie nowych prognoz po pierwszym przeglądzie HOLDOUT50. Pierwszy osobny [read-only HOLDOUT audyt GitHub Actions](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/45325304267) potwierdził FIT100+HOLDOUT50, ale wtedy `strictly_new_after_review_n=0`. Po +3 rozliczeniach potrzebny nowy taki sam audyt, zanim podamy liczbę kwalifikującą.
- Trzy porównywane silniki M0/Elo-only/CatBoost no-xG: **138 identycznych rozliczonych spotkań** w **trzech** ISO-tygodniach `2026-W45, W47, W48`, w tym tylko **3/8** wymaganych bloków; brak **5** niezależnych tygodni i rzeczywistych 95% CI. `GATE17=PENDING`.
- Odseparowany ledger `data/forward_m0/kb3_forward_m0.sqlite` z trzema ligami ma osobny prawdziwy [run 24.11 o 06:27 UTC](../data/pit_sidecar/m0_postmatch/2026-11-24/run-062753990778/M0_POSTMATCH_AND_CALIBRATION_REVIEW.json): 2 nowe rozliczenia i 79 łącznie. **Nie dodawać tego 79/2 do 211 M0 ośmioligowego**, bo zbiory i kryteria są odrębne. Dane `data/test_markets` również są odrębnym ledgerem.

## Rejestr bez ponawiania gotowych prac

| Priorytet | Obszar | Stan | Już zrobione — dowód | **Jedyna rzeczywista następna akcja** |
| --- | --- | --- | --- | --- |
| P0 | M0 forward freeze i settlement 8 lig | **DZIAŁA — ZBIERA DANE** | [run 24.11 +3](../data/pit_sidecar/m0_720_eight/2026-11-24/settle-060525722082/RECEIPT.json); [workflow](../.github/workflows/kb3-step16-m0-720-eight-forward.yml); [poprawki PR #189](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/189) MERGED | Czekać na następny **autentyczny** settle/receipt; nie przerabiać generatora ani ponownie zakładać automatyzacji |
| P0 | Wyniki TUR | **ZABLOKOWANE** w tych 9 meczach (inne ligi działają) | `9 PROVIDER_RESULT_MISSING` z 24.11; guard braku TUR w provider catalogue już naprawiony w [PR #186](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/186) | Gdy rzeczywisty provider ponownie poda poprawny final result, sprawdzić dokładny ID/teams/kickoff; nie wprowadzać fikcyjnych wyników i nie powtarzać naprawy katalogu |
| P0 | 3 zmienione kickoff | **ZABLOKOWANE** na końcowym manual review | [oficjalne terminy jako kandydaci](../data/audits/KB3_SHIFTED_KICKOFF_EXTERNAL_CROSSCHECK_2026-11-24.json); [czytnik źródeł w PR #189](../scripts/kb3_review_shifted_kickoff_source.py) | Bezpiecznie i **lokalnie** użyć istniejącego klucza **prywatnego właściciela** do odczytu oryginalnych nazw drużyn; porównać obie strony, final 90 min; dopiero wtedy osobna, audytowalna decyzja. Nie uploadować klucza ani nie rozliczać automatycznie |
| P0 | CI i kod po Codex | **WYKONANE** dla PR; osobny push CI wymaga identyfikatora | [5/5 realnych PR CI PASS](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/189); [merge 582a16fe](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/582a16fef755ea3e8414867d44f83fcff298b0c7); 24.11 live M0 settle po merge potwierdza działanie procesu | Ustalić identyfikator nowego *push* GitHub Actions i jego rezultat; nie przedstawiać PR PASS jako osobnego push PASS |
| P1 | GATE15: 1X2, double chance, O/U goli, BTTS, gole drużyn | **WYKONANE** w zakresie matematyki i rejestru rynkowego | [formalny GATE15 PASS](STEP_15_FINAL_ACCEPTANCE_2026-10-29.md), [ledger 28 wyborów/fixture](../src/kb3_test_market_ledger_v1.py), [21.11 audyt](../data/audits/KB3_FORWARD_MARKET_AND_V3R_AUDIT_2026-11-21.json) | **Nie tworzyć ponownie O/U i BTTS**. Oddzielnie doskonalić jakość i dostęp do rzeczywistych kursów, nie domniemywać ROI |
| P1 | GATE16 / kalibracja M0 | **DZIAŁA — ZBIERA DANE** | [100 FIT + 50 HOLDOUT, T=0.7, CI PASS](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/45325304267), [read-only review](../scripts/kb3_review_postfit_readonly.py) | Nowe rozliczone forecasty **zamrożone po pierwszym review HOLDOUT50**; Brier/logloss/ECE w kolejnych niezależnych próbach. Nie refitować T na HOLDOUT; `GATE16=PENDING` |
| P1 | GATE17 / benchmark trzech silników | **DZIAŁA — ZBIERA DANE** | [138 same-fixture / 3 ISO weeks](../data/pit_sidecar/m0_720_eight/2026-11-24/settle-060525722082/RECEIPT.json), [paired scorer](../src/kb3_step17_engine_comparison.py) | Zbierać następne **5 niezależnych ISO-tygodni** i rzeczywiste `cluster bootstrap ci95`; później badawczo przygotować zamrożone modele xG/ensemble — nie wystawiać zwycięzcy, `GATE17=PENDING` |
| P1 | Statystyki last5 (core5/xG i V3-R) | **DZIAŁA — ZBIERA DANE**, nie pełne modele rynkowe | [Issue #181](https://github.com/karolbarankiewicz1984-ui/kb-score-3/issues/181), historyczne source snapshots, opcjonalne `NaN+reason` | Poszerzać tylko prawdziwe braki źródeł i mapowania; nie zastępować nieznanych wartości 0, nie mylić retrospektywnego core5 z formalnym PIT |
| P2 | Faule/kartki/rożne/strzały jako **nowe rynki** | **P2-01 WYKONANE (read-only coverage); P2-02 ZABLOKOWANE definicjami; P2-03/04 DO ZROBIENIA** | [Prawdziwy audyt 7592 rekordów z 9 rozgrywek](../data/audits/KB3_P2_NON_GOAL_COVERAGE_VERIFIED_2026-11-24.json), [PR #191 MERGED](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/191), [GitHub CI SUCCESS #45417378956](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/45417378956), 9/9 testów; 5805/7592 pełnych par żółtych kartek. To źródłowe nazwy statystyk, nie dowód 90min ani pregame PIT | [Issue #190](https://github.com/karolbarankiewicz1984-ui/kb-score-3/issues/190): potwierdzić autentyczne period/events i definicje bukmacherskie; następnie oddzielne, forward-only model → freeze → settlement → kalibracja. Nie powtarzać GATE15 ani nie uznawać historycznych danych za gotowe typy |
| P2 | Historyczna pierwsza publikacja PitchAPI 2023–2025 | **ZABLOKOWANE dowodowo**; nie blokuje P0/P1 | [FORWARD FIRST 23.11](KB3_FORWARD_FIRST_HISTORY_PIT_POLICY_2026-11-23.md), `GATE14-B=PASS`, ściśle oryginalne `GATE14_STRICT=PENDING` | Ograniczony badawczy backfill raz/tydzień; jeśli provider nie ma dokumentu first publication, nie fałszować dat ani nie zatrzymywać forward M0 |

## Twarde kolejki i warunki zamknięcia

1. **Rozliczenia**: kontrola kolejnego prawdziwego M0 receipt i nowszych rzeczywistych wyników dla 63 czasowo niedojrzałych *w tamtym raporcie*, bez ręcznego nadpisania istniejących prediction/settlement. Dwa zbiory M0 nie są sumowane.
2. **TUR 9**: prawdziwy nowy wynik native provider + identyfikator i zgodność stron + status finished + 3h maturity; bez tego `PROVIDER_RESULT_MISSING` pozostaje.
3. **KICKOFF 3**: odszyfrowane lokalnie nazwy i natywne team-ID z immutable source oraz niezależny oficjalny wynik po 90min. Publiczne dokładne godziny i hipotetyczne nazwy **nie** są wystarczającym dowodem mapowania; `KICKOFF_CHANGED_REVIEW_REQUIRED` nadal trwa.
4. **GATE16**: wyłącznie obserwacje zamrożone po pierwszym `reviewed_at_utc` 23.11 02:47:33 UTC, odpowiednie nowe settlement i ocena per liga/tydzień; nie przeliczać FIT/HOLDOUT jako nowych testów jakości.
5. **GATE17**: 8+ niezależnych tygodni i autentyczne paired cluster-bootstrap CI95 na identycznych meczach, dla wymaganych trzech par i metryk; model z xG i ensemble dopiero na własnych prawdziwie zamrożonych wejściach, nie retro-pożyczone pary.
6. **Rynki pozabramkowe**: wydzielony #190, nie duplikować gotowego kroku 15 ani pomijać event/score/period definicji. Obecność statystyk last5 to etap danych, nie status `MARKET_PASS`.

## Granice zmian tej operacji

Ten nowy rejestr działań **nie modyfikuje** kodu prognoz, modeli, SQLite, starych prognoz, parametrów, GATE14/15/16/17, produkcji, Championa, chronionego ENG TEST i API keys; nie wywołuje PitchAPI. **Formalne kroki pozostają 15/29**. Nie traktować samego uporządkowania dokumentacji i issues jako certyfikacji ani nowych rozliczeń.

Utrzymanie: aktualizować powyższe liczby tylko po nowym rzeczywistym `RECEIPT`, wszystkie zmiany dokumentować append-only w [`ZMIANY.md`](ZMIANY.md), zadania w [#188](https://github.com/karolbarankiewicz1984-ui/kb-score-3/issues/188) i [#190](https://github.com/karolbarankiewicz1984-ui/kb-score-3/issues/190). Nie otwierać nowych issues dla już istniejących kroków bez weryfikacji statusu.
