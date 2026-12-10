# KB Score 3.0 · odzysk rozliczeń A8/A9

## Stabilizacja operacyjna 10.12.2026

GitHub zaplanował Step17 na 06:41 UTC. Uruchomienia z 7, 8 i 9 grudnia utworzono odpowiednio o 20:08, 18:58 i 21:37 UTC, a trwały około 41 sekund. Opóźnienie powstało przed wykonaniem zadań. GitHub dokumentuje możliwość opóźniania i pomijania zdarzeń planowanych pod obciążeniem. Dostępne metadane tych runów nie potwierdzają konkretnej przyczyny. [Run 09.12](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/48411156595) · [Zdarzenia GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

Ten sam watchdog raportuje oczekiwanie przed porą startu, brak runu, run w toku, brak sukcesu, brak świeżego archiwum lub potwierdzone zakończenie, w tym zakończenie bez nowych xG i pobrań priorytetowych. Pole `delayed` wskazuje start od 08:15 UTC. Rezerwacja przez atomowy Git ref `kb3-step17-attempt-YYYY-MM-DD` następuje w istniejącym workflow przed wywołaniem dostawcy. Rezerwacja pozostaje po awarii, ponieważ dostawca mógł już naliczyć wywołania. Obecna grupa współbieżności pozostaje wspólna dla harmonogramu i dispatch. Capture zamyka się przy zmianie doby UTC albo utracie możliwości rezerwacji.

Odzyskiwanie wykorzystuje istniejący watchdog i oryginalny kolektor. Wymaga braku dzisiejszego runu, receipt i rezerwacji, aktualnego przydziału 33 oraz jawnego potwierdzenia budżetu całego konta dla daty UTC w `KB3_STEP17_RECOVERY_APPROVAL_UTC`. Potwierdzenie można zapisać dopiero po uzgodnieniu innych źródeł wykorzystania konta. W repozytorium są także harmonogramy Step14 C, three-league, M0 postmatch, M0 osiem lig, V3, V3R, UCL i historyczny backfill. Indywidualne receipts i Pro Legacy bez pokazanego limitu dziennego nie dają łącznego rozliczenia tych procesów. Odzyskiwanie pozostaje bez aktywacji produkcyjnej do czasu potwierdzenia budżetu.

Kolejka A8/A9 najpierw sprawdza istniejące uwierzytelnione archiwa. Czas ostatniego pobrania jest zachowywany również przy przebudowie kolejki po restarcie i dotyczy także statystyk pobranych przez zwykły selektor xG. Nowe partie podają czas źródła, żeby Step17 pominął partię starszą od ostatniej obserwacji źródłowej. Starsze klienty nadal mogą publikować dotychczasowy format. Rozliczenie używa danych i decyzji oddzielnie dla każdego rynku.

Po zaktualizowaniu checkoutu i jego `code_sha` procedurą poniżej, jedno polecenie wznawia wystąpienie writera i panel. Obie nazwy sesji są stałe, a blokady w Pythonie zabezpieczają wspólny stan.

```bash
bash "$HOME/KB3/code/settlement-p0/scripts/kb3_userland.sh"
```

Jedno polecenie diagnostyczne odczytuje stan, aktualny artefakt, hashe zbiorów i postęp ciągłości. Status `OBSERVED_48H` wymaga 48 h rzeczywistej obserwacji tego samego writera, bez błędnego pełnego cyklu ani odstępu ponad 75 minut między sukcesami. Restart zaczyna nowe okno. Dowód działania telefonu to osobny odbiór.

```bash
cd "$HOME/KB3/code/settlement-p0" && "$HOME/KB3/venv/bin/python" -m scripts.kb3_p2_native_owner_cycle --config "$HOME/KB3/private/A89_P0_CONFIG.json" --diagnose
```

Wspólny panel na porcie 8767 czyta opcjonalny lokalny raport M0, audyt i poświadczony słownik, jeśli przy pierwszym uruchomieniu panelu wskazano je w `KB3_M0_REPORT`, `KB3_M0_AUDIT` i `KB3_TEAM_MAP`. W trybie plikowym można wczytać istniejący prywatny pakiet M0. Identyfikatory bez poświadczonej nazwy są widoczne jako identyfikatory.

## Ustalenia z 8 grudnia 2026

- Na Androidzie 7 grudnia o 22:42 CET właściciel potwierdził 252 zamrożenia, 28 rozliczeń, 224 oczekujące rynki i zero lokalnych wywołań PitchAPI. Ostatni COMPLETE był o 22:18 CET. Poprzedni potwierdzony stan to 220/4/216 z 6 grudnia. Są to wiersze rynków. Aktualny prywatny ledger i dane dwóch zgłoszonych meczów wymagają odczytu na telefonie. [Wpis właściciela](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/6ae6943b18c1323e815f2822cfcfde6c66248535)
- Ostatni odczytany rzeczywisty Step17 rozpoczął się 7 grudnia o 20:08 UTC, mimo zaplanowanej 06:41 UTC. Wykonał 31 logicznych wywołań, wybrał siedem par do badania xG i zweryfikował sześć nowych obserwacji xG. Oba joby przeszły. Artifact 16098969960 jest dostępny, host 20:08:35 UTC, SHA-256 `2aa6e30423ba2dabc1fe97ef77d968bec38ea6617c1a3a9c56fa7ba41046044b`. Nie było jeszcze receipt z 8 grudnia w chwili odczytu. Opóźnienie wcześniejszego źródła i ograniczony wybór wyjaśniają, dlaczego świeży cykl lokalny może nie znać wyników. [Run 47907769029](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/47907769029) · [Receipt](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/3c404139c8a0c396ee1f15b7f641b1b1d045841b)
- Step17 pobierał co najwyżej jedną parę strzały/statystyki na ligę, wybierając poprzedników nadchodzących drużyn na potrzeby xG. A8/A9 korzysta z dokładnej tożsamości zamrożonego meczu oraz poświadczonych statystyk. Dodatkowo brak dowolnego z czterech pól blokował wszystkie rynki z danej obserwacji. Teraz każdy rynek wymaga własnych zweryfikowanych danych All i obu połów. Strzały i strzały celne są sprawdzane wzajemnie, gdy oba są dostępne, a sprzeczności są odrzucane.
- #207 dostarczył istniejący cykl, #209 i #210 przenośną weryfikację A7 i zamrożeń. Ten PR kontynuuje dokładny panel z #208. Watchdog #211 i retry #212 pozostają w oddzielnych draftach. #211 przeszedł CI w trybie offline i wykrywa brak źródła bez wywołań dostawcy. #212 obsługuje przejściowe 404 metadanych w ścieżkach Step16 i V3. W A8/A9 odpytywanie workflow zatwierdzeń ponawia odczyt przejściowego 404 metadanych w istniejącym ograniczonym oknie i może odebrać już uruchomiony workflow po restarcie. Uchwycony osobno startup_failure 47900488708 nie ma ustalonej przyczyny. [#208](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/208) · [#211](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/211) · [#212](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/212)
- Odbiór właściciela z 8 grudnia o 11:50 CET jest zapisany w aktywnym rejestrze. W #211 filtr klasyfikacji nadal dopuszcza `push`. Po wprowadzeniu offline-only dla `push` taki przebieg nie jest próbą pobrania źródła, więc filtr wymaga korekty w #211 przed odbiorem watchdog. W #212 oba zadania offline przeszły, a walidacja produkcyjna wymaga naturalnego cyklu po osobnym wdrożeniu. [Rejestr KB3](KB3_ACTIVE_STATUS_AND_NEXT_ACTIONS_2026-11-24.md)

## Budżet źródła i opcjonalne pierwszeństwo

Step17 zachowuje 33 jako twardą górną granicę. Katalog i sezony zużywają do 17 połączeń, następnie pierwszeństwo mają zweryfikowane zakończone mecze z kolejki, a pozostałe wywołania obsługują dotychczasowe badanie xG. Statystyki tego samego meczu można wykorzystać także w badaniu xG bez drugiego pobrania. SDK PitchAPI 0.1.6 domyślnie może wykonać do dwóch dodatkowych prób na wywołanie metody. Step17 wyłącza retry SDK, przerywa pobieranie po 429 i zapisuje próbę w szyfrowanym archiwum. Lokalne ponowienia oceny poświadczonego archiwum mają backoff 2, 4, 8, 16 i do 24 godzin. Nowy artifact kwalifikuje się do natychmiastowej oceny. Po pobraniu z kolejki ponowna kwalifikacja meczu następuje po 30, 48, maksymalnie 72 godzinach albo po wskazanym przez PitchAPI dłuższym Retry-After.

GitHub potwierdza inne zaplanowane workflow z dostępem do PitchAPI, w tym Step16 osiem lig, M0 postmatch, V3 Native, V3R, Step14 C, three-league daily, UCL i historyczny backfill. Odczyt receipt z 7 grudnia daje 31 użytych wywołań Step17 z technicznego pułapu 33. Do ustalenia dostępnego budżetu potrzebny jest odczyt limitu lub zasad fair use, zużycia i okresu odnowienia dla używanego konta oraz uwzględnienie pozostałych procesów, także spoza repozytorium. Receipt opisuje jeden cykl i nie pokazuje tego salda.

## Jednorazowa aktualizacja i aktywacja przez istniejące logowanie gh

9 grudnia 2026 o 18:41 CET właściciel potwierdził na UserLAnd utworzenie i usunięcie sekretu testowego Actions przez swoją sesję `gh` (wynik `KB3_AUTH_OK`). Dodatkowy token zwracał HTTP 401. Właściciel ustawił `KB3_STEP17_SETTLEMENT_CALL_BUDGET=33` i potwierdził, że aktywny PitchAPI Pro Legacy nie wykazuje dziennego limitu. Przydział Step17 nadal obejmuje cały przebieg, także przy pustej kolejce.

Ustawienie `step17_publish_with_gh: true` w lokalnej konfiguracji włącza publikację przez zapisane logowanie `gh`. Dotychczasowy `step17_secret_token_file` pozostaje opcjonalny i ma pierwszeństwo, jeśli podano jego ścieżkę. Następujący blok używa istniejącego kodu, interpretera, pliku konfiguracji i stanu. Po sprawdzeniu budżetu zatrzymuje dotychczasowy writer w fazie `IDLE` i uruchamia jeden writer z kodem scalonym do `main`.

```bash
(
  set -euo pipefail
  unset GH_TOKEN GITHUB_TOKEN
  repo=karolbarankiewicz1984-ui/kb-score-3
  py="$HOME/KB3/venv/bin/python"
  code="$HOME/KB3/code/settlement-p0"
  config="$HOME/KB3/private/A89_P0_CONFIG.json"
  state="$HOME/KB3/native-cycle"
  sha=$(gh pr list --repo "$repo" --base main --state merged \
    --head fix/kb3-operational-stability-20261210 --limit 1 --json mergeCommit \
    --jq '.[0].mergeCommit.oid // empty')
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]]
  test -x "$py" && test -f "$config" && test -d "$state" || exit 1
  [[ "$(gh api "repos/$repo/actions/variables/KB3_STEP17_SETTLEMENT_CALL_BUDGET" --jq .value)" == 33 ]]
  test -z "$(git -C "$code" status --porcelain --untracked-files=no)"
  git -C "$code" fetch --filter=blob:none --depth=1 origin "$sha"

  "$py" - "$config" "$state" <<'PYTHON'
import json
import subprocess
import sys
import time
from pathlib import Path

state = Path(sys.argv[2]).resolve()
config = json.loads(Path(sys.argv[1]).read_text())
if Path(config["state"]).resolve() != state:
    raise SystemExit("Config wskazuje inny katalog stanu.")

def writer_running():
    return subprocess.run(["tmux", "has-session", "-t", "=kb3-p0"],
                          capture_output=True).returncode == 0

heartbeat = state / "worker" / "heartbeat.json"
deadline = time.monotonic() + 300
while writer_running():
    if heartbeat.is_file() and json.loads(heartbeat.read_text()).get("phase") == "IDLE":
        panes = subprocess.check_output(["tmux", "list-panes", "-s", "-t", "=kb3-p0",
                                         "-F", "#{pane_id}"], text=True).splitlines()
        if len(panes) != 1:
            raise SystemExit("Oczekiwano jednego panelu writera w sesji kb3-p0.")
        subprocess.run(["tmux", "send-keys", "-t", panes[0], "C-c"], check=True)
        for _ in range(30):
            if not writer_running():
                break
            time.sleep(1)
        if writer_running():
            raise SystemExit("Sesja kb3-p0 nadal działa.")
        break
    if time.monotonic() >= deadline:
        raise SystemExit("Writer kb3-p0 nie przeszedł do IDLE w ciągu 5 minut.")
    time.sleep(2)
PYTHON

  git -C "$code" checkout --detach "$sha"
  "$py" - "$config" "$sha" <<'PYTHON'
import json
import os
import sys
import tempfile
from pathlib import Path

path = Path(sys.argv[1])
config = json.loads(path.read_text())
config.pop("step17_secret_token_file", None)
config.update(code_sha=sys.argv[2], step17_publish_with_gh=True)
with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
    temporary = Path(stream.name)
    json.dump(config, stream, indent=2)
    stream.write("\n")
os.replace(temporary, path)
PYTHON

  tmux new-session -d -s kb3-p0 -c "$code" env -u GH_TOKEN -u GITHUB_TOKEN \
    "$py" -m scripts.kb3_p2_native_owner_cycle --config "$config" --follow
  if ! tmux has-session -t '=kb3-ui-p0' 2>/dev/null; then
    tmux new-session -d -s kb3-ui-p0 -c "$code" \
      "$py" -m scripts.kb3_owner_ui_server --native-state "$state" --port 8767
  fi

  marker="$state/step17-queue-published.json"
  for ((attempt=0; attempt<60; attempt++)); do
    if "$py" -c 'import json,sys; from pathlib import Path; p=Path(sys.argv[1]); sys.exit(not (p.is_file() and json.loads(p.read_text()).get("day") == sys.argv[2]))' \
        "$marker" "$(date -u +%F)" &&
        gh api "repos/$repo/actions/secrets/KB3_STEP17_SETTLEMENT_BATCH" --jq .name >/dev/null; then
      gh variable set KB3_STEP17_SETTLEMENT_ENABLED --body true --repo "$repo"
      tmux capture-pane -pt kb3-p0
      gh run list --repo "$repo" --workflow kb3-step17-native-xg-eight-daily.yml \
        --branch main --event schedule --limit 3
      printf '%s\n' 'Panel: http://127.0.0.1:8767/native.html'
      exit 0
    fi
    sleep 5
  done
  tmux capture-pane -pt kb3-p0
  printf '%s\n' 'Brak potwierdzenia publikacji kolejki w bieżącym dniu UTC.' >&2
  exit 1
)
```

Writer publikuje odświeżoną partię po udanym pełnym cyklu, zwykle raz na godzinę. Powtórzenie tej samej partii pomija zapis, a następny pełny cykl ponawia nieudaną publikację. Partia zaszyfrowana przez `gh` zawiera minimalne tożsamości potwierdzonych, dojrzałych meczów i wygasa z końcem dnia UTC. GitHub odczytuje sekret przy kolejkowaniu naturalnego uruchomienia. Działający UserLAnd musi opublikować partię przed zaplanowanym runem około 06:41 UTC (07:41 CET zimą, 08:41 CEST latem). Po naturalnym cyklu sprawdź agregaty `settlement_priority` w receipt Step17 oraz `settlement_backlog` w lokalnym `--diagnose` po odebraniu archiwum.

Wyłączenie priorytetu w Actions umożliwia ustawienie `KB3_STEP17_SETTLEMENT_ENABLED=false`. Aby zatrzymać także transmisję z telefonu, ustaw `step17_publish_with_gh` na `false`, usuń ewentualny wpis `step17_secret_token_file` z konfiguracji i wznów istniejący writer.

## Procedura pierwotnej aktualizacji P0 na Androidzie

Właściciel zakończył tę procedurę 8 grudnia. Do włączenia kolejki w działającym UserLAnd służy powyższa procedura jednorazowa.

Pracuj w istniejącej instancji Debian. Użyj tego samego interpretera i pliku `--config`, z którymi działa sesja `kb3`. Ścieżki lokalne zależą od instalacji. Polecenia poniżej tworzą odrębny katalog kodu i kopię konfiguracji wskazującą na ten sam stan. Stary kod, konfiguracja i A7 pozostają dostępne do powrotu.

```bash
tmux display-message -p -t kb3 '#{pane_start_command}'
read -r -p 'Ścieżka do używanego Pythona: ' KB3_PY
read -r -p 'Ścieżka do używanego config JSON: ' KB3_OLD_CONFIG
read -r -p 'Sprawdzony pełny SHA kodu P0 z PR albo merge: ' KB3_SHA
KB3_CODE="$HOME/kb3-settlement-${KB3_SHA:0:12}"
KB3_CONFIG="$HOME/kb3-settlement-${KB3_SHA:0:12}.json"
test -x "$KB3_PY" && test -f "$KB3_OLD_CONFIG" &&
  [[ "$KB3_SHA" =~ ^[0-9a-f]{40}$ ]] &&
  git init "$KB3_CODE" &&
  git -C "$KB3_CODE" remote add origin https://github.com/karolbarankiewicz1984-ui/kb-score-3.git &&
  git -C "$KB3_CODE" sparse-checkout set config scripts src ui &&
  git -C "$KB3_CODE" fetch --filter=blob:none --depth=1 origin "$KB3_SHA" &&
  git -C "$KB3_CODE" checkout --detach "$KB3_SHA" &&
  "$KB3_PY" - "$KB3_OLD_CONFIG" "$KB3_CONFIG" "$KB3_SHA" <<'PYTHON'
import json
import os
import sys
from pathlib import Path

old, new, sha = sys.argv[1:]
config = json.loads(Path(old).read_text())
assert all(Path(config[k]).is_absolute() for k in (
    "state", "owner_key", "private_cohort", "cohort_report", "a7_report"
)), "Existing config must use absolute paths"
config["code_sha"] = sha
os.umask(0o077)
with Path(new).open("x") as stream:
    json.dump(config, stream)
PYTHON
```

Po zakończeniu bieżącego cyklu zatrzymaj poprzednią pętlę w jej sesji `tmux attach -t kb3` klawiszami Ctrl+C. Upewnij się, że jej proces Python zakończył pracę. Nie uruchamiaj wcześniej kolejnego writera. Zapisz diagnostykę przed i po kontrolowanym przebiegu wyłącznie na lokalnie zweryfikowanym cache:

```bash
cd "$KB3_CODE"
umask 077
"$KB3_PY" -m scripts.kb3_p2_native_owner_cycle --config "$KB3_CONFIG" --diagnose \
  | tee "$HOME/kb3-settlement-before.json"
"$KB3_PY" -m scripts.kb3_p2_native_owner_cycle --config "$KB3_CONFIG" --archive-only
"$KB3_PY" -m scripts.kb3_p2_native_owner_cycle --config "$KB3_CONFIG" --diagnose \
  | tee "$HOME/kb3-settlement-after.json"
```

Porównaj `freeze_inventory_sha256` przed i po. Musi być identyczny. `settled` może wzrosnąć wyłącznie dla dostępnych zweryfikowanych danych. Jeśli cache jest niedostępny, użyj `--backfill` w tym samym poleceniu, aby pobrać istniejące archiwum Actions. Ten tryb również wykonuje zero zapytań PitchAPI i nie tworzy prognoz. `settlement_backlog` pokazuje osobno przyszłe mecze, brak potwierdzenia zakończenia, brak statystyk, błędy tożsamości i źródła. `synchronization_error` i `last_attempt` opisują awarie synchronizacji całej migawki. Wiersze przypisane do nieaktualnej migawki zachowują poprzednią diagnozę.

Uruchom nową wersję w zaktualizowanej istniejącej instalacji. Po zatrzymaniu starego panelu `kb3-ui06` w jego sesji (Ctrl+C), użyj tego samego portu. Lokalny `team-map.json` można przekazać przez opcjonalne `--teams /pełna/ścieżka/team-map.json` albo wczytać w przeglądarce.

```bash
KB3_STATE=$("$KB3_PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["state"])' "$KB3_CONFIG")
tmux new-session -d -s kb3-p0 -c "$KB3_CODE" \
  "$KB3_PY" -m scripts.kb3_p2_native_owner_cycle --config "$KB3_CONFIG" --follow
tmux new-session -d -s kb3-ui-p0 -c "$KB3_CODE" \
  "$KB3_PY" -m scripts.kb3_owner_ui_server --native-state "$KB3_STATE" --port 8767
tmux capture-pane -p -t kb3-p0
```

Otwórz `http://127.0.0.1:8767/native.html`. W Historii ustaw datę 5 grudnia i Strzały 24,5 dla Cracovii – Widzewa Łódź, następnie Faule 24,5 dla Bayeru Leverkusen – Borussii Mönchengladbach. Panel pokazuje wartość i trafność obu modeli albo ostatnią dostępną przyczynę braku rozliczenia. Liczniki 24, 48 i 72 h liczą zaległość od kickoff + 3 h dla meczów z wiarygodnie potwierdzonym zakończeniem. Przycisk zapisuje jedno lokalne żądanie, które istniejący writer odbiera przy najbliższym odczycie, z odstępem co najmniej 60 s między startami. Wymaga działającego UserLAnd. Po zatrzymaniu całej sesji aplikacji uruchom ponownie te same polecenia tmux. Stan i oczekujące rozliczenia są odtwarzane z istniejącego ledgeru i ostatniego raportu.

Rozliczenia dopisują dowody do istniejącego audytu i przeglądu kalibracji. Progi pozostają 100 FIT / 50 niezależnych późniejszych rynków w grupie porównawczej oraz 30/50 dla kandydata refit. Brak danych pozostaje stanem oczekującym. Dane służą ocenie według definicji PitchAPI. Zatwierdzenie zgodności z Superbet i aktywacja parametrów wymagają odrębnego dowodu.
