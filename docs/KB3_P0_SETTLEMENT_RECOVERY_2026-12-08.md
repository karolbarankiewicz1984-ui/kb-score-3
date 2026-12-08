# KB Score 3.0 · odzysk rozliczeń A8/A9

## Ustalenia z 8 grudnia 2026

- Na Androidzie 7 grudnia o 22:42 CET właściciel potwierdził 252 zamrożenia, 28 rozliczeń, 224 oczekujące rynki i zero lokalnych wywołań PitchAPI. Ostatni COMPLETE był o 22:18 CET. Poprzedni potwierdzony stan to 220/4/216 z 6 grudnia. Są to wiersze rynków. Aktualny prywatny ledger i dane dwóch zgłoszonych meczów wymagają odczytu na telefonie. [Wpis właściciela](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/6ae6943b18c1323e815f2822cfcfde6c66248535)
- Ostatni odczytany rzeczywisty Step17 rozpoczął się 7 grudnia o 20:08 UTC, mimo zaplanowanej 06:41 UTC. Wykonał 31 logicznych wywołań, wybrał siedem par do badania xG i zweryfikował sześć nowych obserwacji xG. Oba joby przeszły. Artifact 16098969960 jest dostępny, host 20:08:35 UTC, SHA-256 `2aa6e30423ba2dabc1fe97ef77d968bec38ea6617c1a3a9c56fa7ba41046044b`. Nie było jeszcze receipt z 8 grudnia w chwili odczytu. Opóźnienie wcześniejszego źródła i ograniczony wybór wyjaśniają, dlaczego świeży cykl lokalny może nie znać wyników. [Run 47907769029](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/47907769029) · [Receipt](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/3c404139c8a0c396ee1f15b7f641b1b1d045841b)
- Step17 pobierał co najwyżej jedną parę strzały/statystyki na ligę, wybierając poprzedników nadchodzących drużyn na potrzeby xG. A8/A9 korzysta z dokładnej tożsamości zamrożonego meczu oraz poświadczonych statystyk. Dodatkowo brak dowolnego z czterech pól blokował wszystkie rynki z danej obserwacji. Teraz każdy rynek wymaga własnych zweryfikowanych danych All i obu połów. Strzały i strzały celne są sprawdzane wzajemnie, gdy oba są dostępne, a sprzeczności są odrzucane.
- #207 dostarczył istniejący cykl, #209 i #210 przenośną weryfikację A7 i zamrożeń. Ten PR kontynuuje dokładny panel z #208. Watchdog #211 i retry #212 pozostają w oddzielnych draftach. #211 przeszedł CI w trybie offline i wykrywa brak źródła bez wywołań dostawcy. #212 obsługuje przejściowe 404 metadanych w ścieżkach Step16 i V3. W A8/A9 odpytywanie workflow zatwierdzeń ponawia odczyt przejściowego 404 metadanych w istniejącym ograniczonym oknie i może odebrać już uruchomiony workflow po restarcie. Uchwycony osobno startup_failure 47900488708 nie ma ustalonej przyczyny. [#208](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/208) · [#211](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/211) · [#212](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/212)

## Budżet źródła i opcjonalne pierwszeństwo

Step17 zachowuje 33 jako twardą górną granicę. Katalog i sezony zużywają do 17 połączeń, następnie pierwszeństwo mają zweryfikowane zakończone mecze z kolejki, a pozostałe wywołania obsługują dotychczasowe badanie xG. Statystyki tego samego meczu można wykorzystać także w badaniu xG bez drugiego pobrania. SDK PitchAPI 0.1.6 domyślnie może wykonać do dwóch dodatkowych prób na wywołanie metody. Step17 wyłącza retry SDK, przerywa pobieranie po 429 i zapisuje próbę w szyfrowanym archiwum. Lokalne ponowienia oceny poświadczonego archiwum mają backoff 2, 4, 8, 16 i do 24 godzin. Nowy artifact kwalifikuje się do natychmiastowej oceny. Po pobraniu z kolejki ponowna kwalifikacja meczu następuje po 30, 48, maksymalnie 72 godzinach albo po wskazanym przez PitchAPI dłuższym Retry-After.

GitHub potwierdza inne aktywne zaplanowane workflow z dostępem do PitchAPI, w tym Step16 osiem lig, M0 postmatch, V3 Native, V3R, Step14 C, three-league daily, UCL i historyczny backfill. Wspólny limit planu, wszystkie procesy poza repozytorium i rzeczywista liczba żądań po retry SDK nie są widoczne w receipts. Limit 33 jest limitem jednego Step17, nie saldem konta. Wobec braku wiarygodnego salda opcja P0 w Step17 wymaga jawnego przydziału w zmiennej repozytorium `KB3_STEP17_SETTLEMENT_CALL_BUDGET` (17–33, obejmuje cały przebieg) i sekretu Actions `KB3_STEP17_SETTLEMENT_BATCH`. Przydział 17 może zużyć się w całości na katalog i terminarze. Ustaw przydział dopiero po uzgodnieniu limitu aktualnego planu z pozostałymi aktywnymi procesami. Żadna część wdrożenia poniżej nie potrzebuje płatnego API.

Przy włączaniu transportu przekaż wyłącznie minimalne tożsamości meczów jako sekret Actions. Każda partia działa w naturalnym uruchomieniu Step17 przez jedną datę UTC. Step17 ponownie sprawdza ligę, ID, drużyny, kickoff i status. W publicznym receipt pojawiają się tylko agregaty. Proces zachowuje istniejące szyfrowanie oryginalnych odpowiedzi dla właściciela. Wykonaj polecenie z UserLAnd dopiero po ustawieniu zweryfikowanego przydziału i wdrożeniu workflow z PR na main:

```bash
set -o pipefail
"$KB3_PY" -m scripts.kb3_p2_native_owner_cycle --config "$KB3_CONFIG" \
  --export-step17 "$(date -u -d tomorrow +%F)" \
  | gh secret set KB3_STEP17_SETTLEMENT_BATCH --repo karolbarankiewicz1984-ui/kb-score-3
```

Mechanizm nie ponawia płatnych runów przy push ani przez rerun Actions. Watchdog #211 można odebrać osobno po scaleniu. Opóźniony lub nieudany schedule oznacza oczekiwanie na kolejny potwierdzony cykl i odnowienie partii, jeżeli jest nadal potrzebna.

## Aktualizacja Androida w istniejącym UserLAnd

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
