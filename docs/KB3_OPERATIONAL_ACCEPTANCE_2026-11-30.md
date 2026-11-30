# Odbiór eksploatacyjny KB3 · 30 listopada 2026

| Obszar | Stan odbioru | Dowód i granica |
| --- | --- | --- |
| 1. TRAIN i shadow | RUN_VERIFIED | Rzeczywisty fit badawczy temperatury 1X2 na 47 rozliczonych parach. Ponowny przebieg zwrócił NO_NEW_DATA. W pierwszej migawce powstało 13 zamrożeń nowej wersji. Liczbę dowodów hosta i rozliczeń podaje osobno bieżący registry. |
| 2. Kontrola wersji | DONE_CODE / RUN_VERIFIED w izolacji | Dokładnie parowane rozliczenia, rekomendacja, osobny wskaźnik wyboru w raporcie i audit trail. Test syntetyczny przechodzi przez ELIGIBLE, approve i rollback. Aktywny w raporcie jest ośmioligowy M0-720. Starszy trzy-ligowy M0 V0.1 ma osobny proces. |
| 3. P2 / P3 | DONE_CODE / DATA_BLOCKED dla rzeczywistych typów | Istniejące kontrakty źródeł, modele, ledgery i funkcje attest/settle podłączono do prywatnej kolejki przyjętych pakietów. Pięć rynków ma nieodebrane reguły. Osiem targetów audytu źródłowego ma UNKNOWN. xG ma 137 zweryfikowanych obserwacji, przyrost 5, komplet obu last5 w 0 z 7 celów. |
| 4. Publikacja | RUN_VERIFIED lokalnie | Pierwszy datowany raport prywatny o 19:54 UTC obejmował 66 przyszłych spotkań i 330 wierszy. Po kickoff o 20:00 UTC pozostało 65 spotkań i 325 wierszy. Repozytorium kodu jest publiczne. Prywatną kopię właściciela odświeża czytnik poniżej. |

## Dane i warunek wyboru

Wejściowy main to `4b6ca2b686cfb116528963de6c447ff261cf7653`. Rewizja settle `49877ed28e91dc085edc95ee6b1e058c31e4fb9c` zawiera 285 rozliczeń i 346 poświadczeń M0. Dwa późniejsze dopisania 10 i 3 dają 359 zamrożeń. Read-only HOLDOUT potwierdził FIT100/HOLDOUT50, 20 strict post-review, benchmark 167 wspólnych meczów w 3 tygodniach oraz CONDITIONAL_ACCEPTANCE. Ostatni dostępny naturalny HOLDOUT w chwili preflight to run 46353857406 sprzed naprawy. Oba push CI po #200 zakończyły się sukcesem, runy 46497635878 i 46497636075. Sprawdzono otwarte drafty #175, #167, #144, #126 i issue #190. Źródła i wcześniejsze wyniki pozostają w ich odrębnych kohortach. [Odbiór P0–P4](KB3_ONE_PASS_ACCEPTANCE_REPORT_2026-11-30.md)

Trening pobiera wyłącznie zatwierdzone przez istniejący kontrakt kalibracji prawdopodobieństwa M0 i etykiety po dojrzałym wyniku. Nie używa surowych predyktorów z flagą training_allowed=false. Z 285 par wyłączono 150 identyfikatorów FIT/HOLDOUT. Spośród 135 pozostałych 47 miało również dojrzałe rozliczenie i skontrolowany host proof do 23.11 00:00 UTC. Siedem dni embargo dzieli cutoff i najwcześniejszą generację źródłowego M0 dla późniejszej oceny. Kandydat otrzymuje własny czas fitu, czas prognozy i odrębny dowód przed kickoff minus 90 minut. Osobne rozliczenie wskazuje dokładny hash wyniku oraz obie prognozy.

Domyślnie wymaganych jest 30 nowych meczów na jeden dopasowywany parametr. Jest to próg eksperymentu ograniczający częstotliwość refitu. Wersja `5679952ddf2233ed0e6522e2d49967a68da85693abb8a7f4df3060bf3eea5ec1` ma T=0,7, TRAIN log loss 0,969271 przed dopasowaniem i 0,940605 po nim. Ocenę generalizacji otwierają późniejsze poświadczone pary. Hash kohorty to `a2dd78ab9dab53eb0314e39acf5a4041e09b40387da13d573845f229228e800e`. [Niezmienny manifest z pinami danych i SHA kodu](../models/research/operational_seed/5679952ddf2233ed0e6522e2d49967a68da85693abb8a7f4df3060bf3eea5ec1.json)

Ocena wymaga domyślnie 100 wspólnych rozliczeń i pokrycia co najmniej 90% kwalifikowanych, rozliczonych prognoz bazowych. Chroni to przed rekomendacją na małym lub wyselekcjonowanym podzbiorze. Obie górne granice 95% CI tygodniowego bootstrapu dla różnic strat muszą być poniżej −0,001, przy braku pogorszenia ECE i accuracy. Porównanie korzysta z istniejącego estymatora wymagającego 8 bloków dla przedziału. Trening i prognozy działają przed uzyskaniem tego przedziału. Progi min-new, min-pairs, min-coverage i loss-margin są parametrami CLI zapisywanymi w manifeście. Niejednoznaczność utrzymuje dotychczasowy wybór. Formalne GATE14/16/17 pozostają otwarte.

## Eksploatacja i uprawnienia

Workflow offline reaguje na zakończenia istniejącego procesu M0 na main. Osobno we wtorek o 05:15 UTC i na ręczne żądanie wykonuje fit. Dane wejściowe pochodzą z Git. W gałęzi `kb3-operational-state` zapisuje atomowo historię wersji, referencje SHA oraz dowody. Artefakt `KB3_OPERATIONAL_SHADOW_COMMITMENTS` zawiera wyłącznie hashe. Weryfikator porównuje dokładne bajty, SHA archiwum i czas serwera. Artefakt `KB3_OPERATIONAL_RECEIPT` zawiera liczniki. Uprawnienia repozytorium publicznego wykluczają wysyłkę do niego raportu użytkowego. [Workflow](../.github/workflows/kb3-operational-offline.yml)

W pełnym klonie kodu z Pythonem 3.12 i zależnościami z config/step16_ci_requirements.txt poniższe polecenie pobiera dwa aktualne refy z GitHub i atomowo zapisuje prywatny raport. Opcja `--follow` odświeża ten sam plik na komputerze właściciela co 30 minut. Po błędzie pozostawia datę i treść ostatniego udanego wydania. Jednorazowy odczyt pomija `--follow`. Raport używa identyfikatorów drużyn ze źródła, strefy Europe/Warsaw, rzeczywistych prawdopodobieństw, informacji o host proof i wieku prognozy. Podaje trafność per rynek, linia i model. Bez zatwierdzonego cennika odds i ROI są null.

```bash
python -m scripts.kb3_owner_report --out "$HOME/kb3-private/owner-report.json" --follow
```

Ręczna zmiana wskaźnika dotyczy wyboru 1X2 w raporcie. Dla meczów bez odrębnej poświadczonej prognozy zatwierdzonej wersji raport identyfikuje użyty M0. W czystym klonie po pobraniu obu gałęzi właściciel tworzy osobny worktree stanu, podstawia oczekiwaną aktywną wersję i pełny hash celu. Git push bez force zapewnia kontrolę kolizji z innym piszącym. Rollback wymaga ostatniego poprzednika, aktualnej aktywnej wersji, autora i powodu. Historia zmian jest w registry.json i w Git. Testy wykonują oba polecenia rejestru wyłącznie na danych izolowanych.

```bash
git fetch origin main kb3-operational-state
git worktree add --detach ../kb3-state origin/kb3-operational-state
python -m scripts.kb3_operational_cycle approve --registry ../kb3-state/ledger \
  --expected-active "$CURRENT" --target "$CANDIDATE" --actor "$OWNER_ID" --reason "$REASON"
git -C ../kb3-state add ledger/registry.json
git -C ../kb3-state commit -m 'Owner approved evaluated report model'
git -C ../kb3-state push origin HEAD:refs/heads/kb3-operational-state
```

Dla cofnięcia używa się `rollback` z `--expected-active "$CANDIDATE" --target "$CURRENT"`, a następnie utrwala nowy wpis tak samo. Przy konflikcie należy pobrać świeży stan i powtórzyć walidację.

## Rynki i dalsze dowody

Zatwierdzenia pochodzą z przeglądanej konfiguracji `config/kb3_operational_market_pins.json`. Każdy prywatny dokument ma nazwę odpowiadającą SHA-256 kanonicznego JSON i sufiks .json. Źródła przechowuje właściciel na uprawnionym hoście. Argumenty `--market-inbox` i `--market-state` wskazują prywatny katalog wejść i trwały katalog ledgerów. Kolejka obsługuje rynki niezależnie w kolejności kartki, rożne, faule, strzały, strzały celne. Brak lub błąd jednego zaakceptowanego pakietu kwarantannuje jego wynik. [Adapter](../scripts/kb3_operational_markets.py)

- Dla P2 wpis zawiera engine, job_pin, definitions_pin oraz verified_hosts_pin. Przyjęty indeks hostów wiąże niezależnie potwierdzony czas i dokładne bajty ze źródłem. Zadanie określa market, fixture i history oraz późniejsze freeze_host i result. Po zatwierdzeniu semantyki dostawcy i zasad operatora adapter buduje oddzielne zamrożenie, przyjmuje dowód tego zamrożenia i wykonuje rozliczenie regulaminowych 90 minut. Gotowy forecast.json oczekuje w prywatnym katalogu do czasu poświadczenia. Dopisanie źródła/proof bez odbioru nie zmienia UNKNOWN.
- XG5_POISSON wymaga manifest_pin, bundle_pin i job_pin. Cel, komplet last5 i hash archiwum pochodzą z rzeczywistego receiptu. ENSEMBLE wymaga manifestu wcześniejszych wag TRAIN i dokładnie dopasowanych poświadczonych baz. Obydwa korzystają z odrębnego archiwum pregame, artifact_id i późniejszego result_pin. Do rzeczywistej publikacji źródeł potrzebne są potwierdzone prawa. [Protokół](KB3_P3_FORWARD_RESEARCH_PROTOCOL.md)
- Opcjonalny owner_quote_packet_pin wskazuje przyjęty prywatny pakiet zweryfikowanych cen z prawem do użycia w tym kanale. Dopasowanie wymaga strony, linii, ligi, meczu, kickoff i okresu. Cena niższa od 1,20 usuwa wybór, a 1,20 go zachowuje. W tym odbiorze brak kwalifikowanych rzeczywistych kursów.
- Następne rozliczenia kandydata i naturalny HOLDOUT mają nadejść z dotychczasowego harmonogramu. Zgody właściciela wymagają zmiana aktywnej wersji oraz udokumentowanie uprawnień i semantyki dodatkowych źródeł. Niezależnie pozostają trzy zmienione kickoff, GATE14 i formalne bramki GATE16/17.
