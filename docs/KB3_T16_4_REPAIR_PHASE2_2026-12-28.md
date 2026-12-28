# KB3 T16.4 — naprawy N2/N3/N4, 28.12.2026 (Europe/Warsaw)

**Status:** RESEARCH_PROPOSAL_AND_OVERLAP_GUARD_OFFLINE_PASS / NOT_ACTIVATED; SHIFTED_KICKOFF_INVENTORY_PASS / WAIT_OWNER_KEY_MAPPING; PENDING_CLOCK_REPORT_OFFLINE_PASS / WAIT_NEXT_SCHEDULED_RUN. Polecenie właściciela: „Wykonaj tyle czynności naprawczych ile jesteś w stanie. Codex do dyspozycji”. Kontynuacja [pierwszej naprawy](KB3_T16_4_REPAIR_2026-12-28.md), base `078ab9ddacc88997b8e16e8170c3c71674e5d091`. Nie zmieniono workflow, rejestru produkcyjnego #201, modelu, chronionych zbiorów, budżetów ani P0/R13. Nie wykonywano sport API, dispatch/rerun, fit ani promocji. Odczyt zaplanowanych runów 28.12: M0 52207339591 success; operational 52207581398 success; HOLDOUT50 52216430256 failure sprzed naprawy; istniejący M0 52208821755 success (workflow_dispatch, nie nasz dispatch). Brak nowego odbioru planowego HOLDOUT50 w momencie kontroli.

## N2/N3 — wykonany kod badawczy, wykrycie konfliktów, rzeczywisty nieaktywny manifest

`research/t16/forward_cohort_guard.py`: wyłącznie badawczy, SQLite mode=ro/immutable=1 + query_only, hash pliku przed/po, forecast hash/tożsamość/clock, host proof hash/clock wewnątrz przypiętego snapshotu, ścisły wybór jeszcze nierozliczonych przyszłych fixture native PitchAPI w ośmiu ligach z zakresu 2026/27 M0. FIT/HOLDOUT ID tylko przez json_extract; SQLite authorizer odrzuca m.in. score_home, score_away, outcome oraz ENG, inne tabele i modyfikacje. Nie oblicza metryk wynikowych ani nie certyfikuje wyników. Propozycja nie zależy od prawdopodobieństw ani trafności. Pełny ledger/proof/receipt użytego snapshotu zweryfikowano w poprzednim audycie. Nowy guard nie zastępuje tej weryfikacji ani potwierdzenia zdarzenia hosta.

`check_disjoint` wykrywa ten sam forecast ID i tę samą kanoniczną tożsamość meczu mimo innego forecast ID; nieznany consumer lub nieustalony cross-provider crosswalk = fail closed. Wywoływać przed dopuszczeniem etykiet w konkurencyjnym badaniu. `audit_proposal` porównuje pierwotny przypięty manifest ze świeżymi metadanymi, raportuje dojrzałość wg oryginalnego clock, proof, konkurencyjne użycie, brakujące inwentarze i nigdy nie kwalifikuje próby samodzielnie. Lista consumerów wymaga potwierdzenia kompletności; ID konkurencyjnych consumerów trzeba odwzorować na canonical M0 forecast/fixture, nie porównywać nieuzgodnionych przestrzeni ID.

Pinned source artifact 18015197434, UTC 2026-12-28 02:23:07, SQLite SHA256 `7338dcde5134bce1fe83657be4417db02efcfa8c510015e4cf98a1ee5c1f08e0`. Manifest powstał w trybie offline o lokalnym zegarze 09:09:15 UTC (nie host proof rzeczywistej rezerwacji). Przypięty [manifest PROPOSAL](../research/t16/evidence/forward-cohort-proposal-2026-12-28.json), canonical SHA256 `6038b0388d9c33e2ce8d03cbc1cbd69863d64b78264a411584dd72135a560f9f`, identyczny replay bytes, [baseline audit](../research/t16/evidence/forward-cohort-audit-2026-12-28.json), lista 348 wcześniejszych operational TRAIN/eval ID wyłącznie metadata, pozostałe wcześniej rozliczone rekordy konserwatywnie wykluczone niezależnie od wykorzystania. Dwie dostępne inwentaryzacje #201, brak kompletnego dowodu pozostałych consumerów. Plan obejmuje 2–3.01.2027, godziny 11:30–20:00 UTC jako granice całej listy.

| Liga | Propozycja TRAIN | Proof w snapshot | Brak proof | Faktycznie kwalifikowane TRAIN / EVAL |
|---|---:|---:|---:|---:|
| BEL | 0 | 0 | 0 | 0/0 |
| ESP | 9 | 5 | 4 | 0/0 |
| FRA | 9 | 5 | 4 | 0/0 |
| GER | 0 | 0 | 0 | 0/0 |
| ITA | 10 | 6 | 4 | 0/0 |
| NED | 0 | 0 | 0 | 0/0 |
| POL | 0 | 0 | 0 | 0/0 |
| TUR | 0 | 0 | 0 | 0/0 |
| **Razem** | **28** | **16** | **12** | **0/0** |

**Ważna blokada:** 16 unikalnych meczów spośród propozycji występuje już jako *zamrożenia* w każdej z trzech rejestrowanych wersji operacyjnych 47/207/276 (16 unikalnych, nie 48). 0 rozliczeń propozycji w sprawdzonych #201 evaluation, 0 w TRAIN, ale to tylko baseline przed propozycją, nie dowód braku innych consumerów/nowego użycia. Istniejący operational_cycle wykonuje settle/evaluate automatycznie po pobraniu snapshotu; postfit i Step17 także konsumują wyniki. Nie można jednostronnie wyłączyć z istniejącego formalnego #201/GATE17 ani blokować działających pętli. Kod guard NIE został podpięty do żadnego istniejącego consumer. Sam zapis propozycji w GitHub nie jest wdrożeniem embargo. Należy uzgodnić i dowieść izolacji w każdej ścieżce przed rozpoczęciem meczów (najwcześniejszy cutoff 02.01 10:00 UTC). Jeżeli nie da się zachować obowiązujących polityk, analizę tej propozycji traktować jako obserwacyjną, nie TRAIN/EVAL. Brak nowego fitu, 0/8 lig gotowych, TRAIN80/20 per class i niezależna EVAL100/7 ISO tygodni bez zmian. Nie dodawać EVAL przed prawdziwym freeze kandydata.

### Jak kontynuować monitoring tylko odczytowy

Na nowym zweryfikowanym SQLite i prawdziwej dacie snapshotu, po przygotowaniu metadanych aktualnie zaobserwowanych consumerów:

```bash
python -m research.t16.forward_cohort_guard \
  --db /path/to/verified.sqlite --db-sha256 VERIFIED_SHA \
  --snapshot-as-of VERIFIED_UTC \
  --audit-proposal research/t16/evidence/forward-cohort-proposal-2026-12-28.json \
  --proposal-sha256 6038b0388d9c33e2ce8d03cbc1cbd69863d64b78264a411584dd72135a560f9f \
  --observed-consumer-ids /path/to/verified-consumer-id-metadata.json \
  --output /tmp/new-readonly-proposal-audit.json
```

Brak aktualnych consumer inventories oznacza brak pełnego dowodu; nie zgłaszać niezależności, nie kopiować starych statystyk jako nowych. Output nowy plik (exclusive create), nigdy na źródłowy DB. Historyczny baseline ma `snapshot_precedes_proposal_local_clock=true`.

## N4 — rzeczywisty odczyt i naprawa klasyfikacji przesuniętych kickoffów

`pending_settlement_review` w `scripts/kb3_review_postfit_readonly.py`: dodano wyłącznie diagnostyczne oba zegary i liczniki per league (bez automatycznej zmiany statusu, żadnej ingerencji w ledger). Na exact artifact 18013958582 z 28.12 02:10:51 UTC (SQLite SHA `e53bbde25f749cb1db7368d476980ff4207dcbc424c5352267409dc8e24e9961`) rzeczywisty read-only wynik: `MATURITY_NOT_REACHED=2` (NED – oryginalny clock mature, updated provider clock future), `MATURITY_REACHED_RESULT_NOT_VERIFIED=3` (FRA 2, POL 1). Dojrzałość zegara nie jest potwierdzeniem zakończenia ani rezultatu. Guard ręcznej kwarantanny unchanged.

Wyszukano wszystkie 5 oryginalnych i aktualizujących zaszyfrowanych pakietów (4 original source bundles + 1 settlement source bundle) i przypięto 15 Git blobów, rozmiary, canonical receipt SHA, provider chain i ciphertext SHA w [planie owner-only](../research/t16/evidence/shifted-kickoff-owner-plan-2026-12-28.json), canonical `b19fcb2c50d2407de0a6fdcf8461bfb8659d33306b4ec1526dd12d47737fb5b0`. `SHIFTED_OWNER_INVENTORY_PASS 5 BUNDLES 5 CASES` rzeczywiście otrzymane offline na pakietach z artifactu. W środowisku roboczym brak dostępu do lokalnego klucza właściciela, dlatego nie ogłoszono mapowania native ID ↔ nazwa. Zbudowano `shifted_kickoff_owner_readonly.py`, który bez ledgerów i bez select wyniku odtwarza tylko autentyczne source bundles, weryfikuje pełną kryptograficzną chain, exact native fixture ID, sides, clock i nazwy. Nie drukuje raw payload, wyników, klucza/nazwy pliku klucza. Nawet przy pozytywnej weryfikacji nazw nie potwierdza oficjalnego wyniku ani rozliczenia.

Launcher `research/t16/run_shifted_kickoff_owner_readonly.sh` pobiera przypięty kod i pakiety z GitHub do temp, sprawdza wszystkie Git object piny, używa istniejącego KB3 venv, nie dotyka repo/worktree/DB ani P0/R13, usuwa temp. Opcjonalne przeszukanie wyłącznie wskazanego katalogu KB3 private w poszukiwaniu klucza RSA pasującego do fingerprint (PEM/KEY/PRIV <=64KiB, bez symlink, limit 256 plików, żadnej transmisji klucza); jeżeli nie znaleziono, podać ścieżkę istniejącego klucza lokalnie. Runner SHA blob można sprawdzić w commicie naprawczym. Uruchomić w drugiej sesji; po otrzymaniu wyników zweryfikować 3 kandydatów oficjalnych na podstawie starego cross-check 24.11 i wynik 90 min oraz brak walkowera/administracyjnego przyznania. NED przyszły termin, nie rozliczać. Nie ponawiać sport API.

## Dowody testów

- 36/36 regresji w czterech lokalnych suites workflow HOLDOUT50 (33 poprzednie + 3 nowe), self-test `KB3_HOLDOUT_READONLY_SELFTEST_PASS`.
- 69/69 T16 unit tests (50 wcześniejszych + 13 nowych guard/proposal + 6 owner diagnostic), razem **105/105**. Testy wyłącznie syntetyczne. Runner bash syntax i offline symulacja GitHub GET na rzeczywiście przypiętych kopiach: PASS. Real metadata replay co do bajtu PASS, oba SHA SQLite niezmienne przed/po.
- Odbiór rzeczywistej diagnostyki z codziennego planowego HOLDOUT50 nadal oczekuje. Nie uruchomiono workflow.

**Następnym krokiem wykonawczym** jest lokalna identyfikacja pięciu źródeł (jedno krótkie polecenie właściciela, bez klucza w czacie) i decyzja o technicznym odseparowaniu consumerów w badaniu, bez modyfikacji istniejących formalnych polityk. Brak dowodu = brak kwalifikacji. 

**Aktualizacja istniejącego monitoringu 08:00:** potwierdzono zmianę wyłącznie treści automatyzacji „Monitoring KB3 T16.4” (ID `Automation_9e4c4568c1408191acf2440af2a6beff`), dodając odczyt tego samego manifestu i jego overlap, oba zegary pending oraz odbiór HOLDOUT50; zachowano oryginalne wymagania, harmonogram `08:00 Europe/Warsaw`, aktywność i następny termin 29.12.2026 08:00 CET. Nie uruchomiono automatyzacji ręcznie ani żadnego workflow. Automatyzacja pozostaje wyłącznie odczytowa, nie aktywuje rezerwacji i nie zmienia repo/modeli.
