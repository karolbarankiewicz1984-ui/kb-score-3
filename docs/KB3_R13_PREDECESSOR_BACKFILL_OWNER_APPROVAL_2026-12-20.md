# R13 — odrębna zgoda właściciela na 173 próby stats

Zgoda w rozmowie po odbiorze R13 reuse: „Potwierdzam zgodę”.
Zakres: 73 ESP, 34 GER, 66 ITA, łącznie 173 dojrzałe poprzedniki.
57 A7 odzyskanych, 14 przyszłych rozliczeń poza zakresem; zero ENG, POL,
FRA, shots, kart, dodatkowych indeksów, ponowień, produkcji i treningu.

Odniesienie: PR #244, head 9baeeca0a34f13cb86ba4614b1f0986a75efcb26,
odbiór i plan 173. Prywatne pliki pozostają w UserLAnd.
Osobna manual-only workflow, existing owner-reviewed environment
eng-pitchapi-pilot-v1, istniejące PITCHAPI_API_KEY i klucz publiczny
odbiorcy (pin fingerprint). Nie tworzono kont ani haseł.

## Guardy

- Lokalna weryfikacja oryginalnego r13-report.json po raw SHA, r13-reuse.json
  po statusie, przypiętym A7, dokładnej partycji 230+14 i braku kolizji.
  Ponowny **odczyt** istniejącej kohorty A7 po jej canonical SHA, bez fitu,
  odliczenie 57 dokładnych meczów oraz wykluczenie dowolnego ID A7 z GET.
- Plan 173 konkretnych identyfikatorów, scope oraz dojrzałość na oryginalnym
  snapshot; plan digest i approval z terminem 3h; lokalny plan jako secret.
- Owner-only main, workflow_dispatch, run attempt 1; oddzielna trwała
  rezerwacja tagu kb3-r13-predecessors-20261220-reserved; osobny ruleset
  z blokadą aktualizacji/usuwania, brak bypass; bez zmian reguł ENG.
- Bez retry lub redirect, maks. jedna próba na ID i 2 sekundy odstępu;
  przerwać po pierwszym HTTP non-200, błędzie transportu/identity/clock
  albo wygaśnięciu zgody. Zero innych endpointów dostawcy.
- Szyfrowanie oryginalnych odpowiedzi i SHA; logi tylko bezpieczne kody.
  Raport pola ma status kandydatów okresów All/FirstHalf/SecondHalf,
  pełne sumowanie obu stron, formaty i shots consistency. Wynik wymaga
  lokalnej kwalifikacji, dowodu czasu hosta i kompletnego indeksu przed
  cutoffem. Żadnego automatycznego freeze, ponownego benchmarku ani
  rozliczania pierwotnych 14 celów; nie odtwarzać prognoz po cutoffie.
- Artefakt jedynie ciphertext (7 dni retencji), także wynik częściowy;
  nie ponawiać dispatch nawet przy błędzie po rezerwacji.

## Testy i ograniczenia

20/20 nowych testów syntetycznych (45/45 R13 łącznie) PASS;
sprawdzony import dokładnego zestawu plików sparse checkout,
składnia skryptu owner-local. Istniejący ENG helper request/reserve/Recipient
pozostaje bez zmian. Dodatkowy stary test GPG nie mógł stworzyć klucza
testowego w aktualnym Cloud (gpg-agent nie startuje); pozostałe 23 testy
helpera przeszły. Na UserLAnd istniejący klucz i odszyfrowanie już wcześniej
zweryfikowano. W nowej workflow GPG recipient preflight jest warunkiem
przed rezerwacją i wywołaniem provider API. Rzeczywiste prywatne wejścia
sprawdzi dopiero UserLAnd. Brak zapytań API podczas przygotowania.
