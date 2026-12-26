# T15.3A — wykonalność historycznych profili sędziów w POL (26.12.2026)

**OFFLINE PASS / REAL LOCAL READ-ONLY PLAN PENDING / 0 HTTP AUTHORIZED / NO TRAINING / NO PIT.**

## Dlaczego teraz POL i źródło native

T15.2A potwierdził na 4 nowych szczegółach 4 ID sędziego, 3 różne ID. T15.2B1–B3b zakończyły pilot Soccer Data Pro dla siedmiu pozostałych lig: 16 zaakceptowanych statystyk i szczegółów, 15 odrębnych ID. T15.2B4 dał 8 kandydatów do cross-provider porównania, ale żadnego reviewed crosswalk ani certyfikowanej semantyki/ID. Nie utożsamiać native ID różnych dostawców. Nie repeat B2/B3/B4. Najlepiej najpierw zmierzyć, czy istnieje wystarczająca historia jednego dostawcy w POL; wcześniejsze 918 fixtures i 917 statystyk (historyczny inventory) nie są automatycznie 917 profilowymi parami.

## Odczyt i plan

1. Zweryfikować prywatny plik SQLite w `mode=ro`, `query_only=ON`, transakcja odczytowa; istniejące receipt/raw SHA, coverage, 306 zakończonych fixture w każdym z 3 sezonów POL, canonical 4 pages, unikalne native IDs, dopasowanie subresources i daty receipt. Odczyt offline nie pyta API, nie wypisuje ID/nazw sędziów, wyników meczów ani kluczy.
2. Dla statystyk i details wymagać receipt po kickoff+3h i nie później niż uruchomienie; jeżeli jest zegar observation, również w tym przedziale i nie później niż receipt. Brak zegara observation nie jest dowodem PIT. All/H1/H2: rzeczywiste całkowite nieujemne liczby obu drużyn, All=H1+H2. Zgodność identyczności list/detail, nie przypisywać samego nazwiska jako ID. Rozłączyć historyczne stats i referee-ID coverage, braki, konflikty i pary; dla fauli, żółtych i czerwonych osobno liczba sędziów z ≥2/5/10 meczami. Dane po meczu nie certyfikują przedmeczowej nominacji.
3. Propozycja dalszego małego, deterministycznego bloku: pierwsze 27 historycznych spotkań POL 2025/26 wg kickoff UTC i native ID; wyboru bloku nie uzależniać od wyniku, braków czy sędziego. Nie zastępować luk kolejnymi meczami. Planować tylko details nieobecne i bez uprzedniej próby, bez konfliktu ID, z prawidłowym co najmniej jednym polem. Zachować listę bloku i exact stats receipt SHA w hashu planu. Nie pobierać nowych stats/lineups.
4. Przyszłe, osobno zatwierdzane maksimum 28 HTTP (do 27 details i jedna świeża kontrola limitu). Faktyczna liczba i SHA dopiero z odczytu. Nie uruchamiać teraz HTTP. Zachować 800/UTC dzień, 30/min lokalne guards i istniejące 5 ściśle zweryfikowanych wykluczeń B2, zatrzymać przy innych unresolved, pending, limitach lub drift; nie zmieniać polityki globalnej ani ponawiać. Brak nowego wykonawcy API w tym kroku.
5. Nadal retrospekcja tylko: nie trenować, nie publikować modelu, nie odczytywać chronionego ENG TEST/HOLDOUT50, nie odczytywać indywidualnych etykiet HOLDOUT, nie zmieniać workflow/P0/R13 ani produkcyjnych baz. Kolejny krok zależy od faktycznego wyniku (coverage, support per field, liczba eligible, guard, plan SHA). W razie braku dostępu STOP; nie zastępować braków szacunkiem.

## Dowody offline

- `research/t15/kb3_t15_3a_pol_profile_plan.py` Git blob `902bbd1f9f2252a6ab99a4ab8464a9635b84feb7`.
- `tests/test_t15_3a_pol_profile_plan.py` Git blob `ea2456fdf6385382500b5202e7c494a77e7389e6`.
- `research/t15/run_t15_3a_pol_profile_plan_readonly.sh` Git blob `7446e05350697c0bcd17aceea83e3306305894a1`.
- 14 nowych testów, 177/177 łącznie offline PASS; runner bash syntax PASS; runner na telefonie przewiduje 40 testów (12 B3a + 14 B3b planner + 14 nowych), przypięte zależności Git SHA. Rzeczywiste prywatne bytes nie były dostępne asystentowi; oczekujemy na odczyt właściciela.
- [T15.2B4](KB3_T15_2B4_CROSS_PROVIDER_READONLY_2026-12-26.md) — wynik audytu i blokady.
