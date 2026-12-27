# KB3 — T15.7A, plan prospektywnego pilotażu obsad sędziowskich POL
Data: 27.12.2026 (Europe/Warsaw). Status: przygotowano narzędzia odczytowe i kontrakt syntetyczny; wykonanie audytu na urządzeniu właściciela oczekuje. Nie oznacza certyfikacji PIT.

## Punkt wyjścia
T15.6: 162 testy OK na urządzeniu, wszystkie 18 opisowych przedziałów tygodniowego bootstrapu dla różnic R−B obejmują zero; 8/7 tygodni VALID/RESERVE, jeden tydzień wspólny. NO-GO promotion, no independent holdout, no PIT; 0 przedmeczowych obsad certyfikowanych. T15.7 ma zbadać rzeczywistą dostępność ID sędziego przed cutoffem, nie trenować ani nie poprawiać wyników retrospektywnych. Pilotaż: jeden mecz POL 2026/27, nie próba statystyczna do oceny modelu.

## Reuse, bez wydatku dodatkowego
Wykorzystać autentyczne istniejące potwierdzenia R13 faza A z 23.12.2026 (2 rezerwacje i potwierdzenia, 2 kandydatów; SHA-256 listy aa0639cd1a288af44432075c268cabd36d4bc0d2ad4ff306718990715b1d2046). Pierwszy deterministyczny kandydat: match_svjpdsqewg7d, Radomiak Radom – GKS Katowice. Historycznie zapisany kickoff 29.01.2027 17:00 UTC (18:00 CET); cutoff 15:30 UTC (16:30 CET), maturity 20:00 UTC (21:00 CET). Terminarz NIE jest świeżo potwierdzony; gdy zmiana, stop/replan, bez podmiany ID. Lokalnie audyt stanu fazy A na dokładnych bajtach, starych powiązaniach i hashach, jawna kontrola prywatności ścieżek, read-only SQLite, brak klucza i transportu. Sprawdzić również istniejące próby/receipts/checkpoints konkretnego targetu oraz lokalne zabezpieczenia (800/dzień UTC, 30/min w przesuwanym oknie; brak pending i ostatni HTTP 200). Jeśli istnieje dowód, poddać go przeglądowi w pierwszej kolejności. Nie ponawiać fazy A ani nie modyfikować harmonogramu R13.

## Okna i proponowany budżet (nieautoryzowany)
| Slot | UTC | CET | Maks. HTTP prób |
|---|---|---|---:|
| EARLY | 27.01 17:00 – 28.01 17:00 | 27.01 18:00 – 28.01 18:00 | 2 (probe + details) |
| FINAL | 29.01 15:00 – 15:30 | 29.01 16:00 – 16:30 | 2 (probe + details) |
| RESULT | od 29.01 20:00 | od 29.01 21:00 | 3 (probe + details + stats) |

Razem maksymalnie 7 proponowanych prób; aktualnie 0 autoryzowanych na ten krok, 0 nowych wywołań dostawcy. Każde okno oddzielna autoryzacja, świeża kontrola limitu, brak retry, stany STOP po niepewności. Jeżeli istniejące przyszłe receipts R13 B/C spełnią ten sam ścisły kontrakt i chronologię, rozważyć ich użycie przed wydatkiem (nie zakładać możliwości reuse i nie zmieniać R13). Limit dostawcy aktualnie nieznany bez świeżej kontroli; bez zwiększania globalnych limitów.

## Czysty kontrakt (syntetyczny)
Tylko jawny natywny ID sędziego, bez mapowania po nazwie. Details z HTTP 200 i X-Cache MISS, powiązanie właściwego endpointu i fixture, status scheduled. Czas start <= observation <= record <= seal w odpowiednim oknie, FINAL najpóźniej kickoff−90 min. Nie inferować źródłowego czasu publikacji z generic updated_at; nie zastępować brakującego FINAL wcześniejszym ID. Rezultat po maturity: status finished, regulaminowy wynik, identyfikacja stats, rozłączne próby, dokładne pola fouls/yellow_cards/red_cards dla home/away jako All=1H+2H, brak/niezgodność None (rzeczywiste zero zachowane), zmiana sędziego po kickoff tylko flaga diagnostyczna, nigdy nadpisanie zamrożenia. Modelowy typ Envelope przyjmuje dane syntetyczne, nie uwierzytelnia zegara ani receipt od dowolnego wywołującego; konieczna osobna implementacja autoryzowanego rzeczywistego writer/transport opartego o wspólny ledger, z atomowym trwałym zapisem przed cutoff, własną weryfikacją świeżości, aktualnego terminarza, limitów i zgody. Nie ma jeszcze automatycznego pobierania ani realnego freeze.

## Kod i weryfikacja
- Runner commit 8b2ffb8b7877ba57c4afddb9ab66f6c47a416948, blob 3f13320f9972d4104fcded665d8e25de98fc5303, research/t15/run_t15_7a_pol_referee_forward_plan.sh.
- Kontrakt i planner blob 6bfe7e57e536a1e69d9a46d04d5ee087f5139b1c; nowe testy blob 64aebcb538955e8b95e05e44956fd8a1b9ff1e22. 59/59 lokalnie offline (27 nowych, w tym 4 syntetyczne integracje, oraz 32 wcześniejsze testy kontraktu R13). bash -n OK. Runner pobiera tylko zatwierdzone pliki kodu z GitHub, weryfikuje ich obiekty git; nie wywołuje dostawcy.
- Właściciel uruchamia runner w UserLAnd; wynik oczekiwany przed oknem (jeśli dowody i guardy poprawne, brak prób): T15_7A_STATUS WAIT_FOR_EARLY_WINDOW_SEPARATE_APPROVAL. Alternatywy STOP/review, brak backfill. T15_7A_AUTHORIZED_HTTP 0; T15_7A_PREMATCH_ASSIGNMENT_CERTIFIED 0 ACTUAL_FREEZE 0.
- Brak nowych API, prywatnych zapisów, treningu, certyfikacji, zmian produkcyjnych, zmian R13 i P0. Następny krok: po realnym audycie przygotować osobnego executora i zgody przed oknami; nie zbierać do treningu jednego meczu.
