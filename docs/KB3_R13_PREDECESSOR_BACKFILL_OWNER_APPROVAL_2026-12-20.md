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

## 20.12.2026 — awaria przed rezerwacją, odbiór logów

Run 50597844300, job 156125846096, commit 6895456302b6bbb4060d863207d76a84a068e33b:
właściwy krok zakończył się `RECIPIENT_PUBLIC_KEY_MISMATCH`, zero artefaktów.
Przyczyna: w R13 wpisano 41 znaków fingerprintu (nadmiarowe E po BC8B).
Pierwotny fingerprint UserLAnd ma 40 znaków, potwierdzony wcześniejszym
lokalnym GPG_KEY_VERIFIED i udanym odbiorem ENG. Recipient sprawdza pin
przed atomową rezerwacją, więc ten run nie mógł wykonać GET PitchAPI.
Poprawka nie modyfikuje istniejącego klucza ani sekretu ENG.

Wyłącznie dla tej udokumentowanej awarii właściciel może użyć
`--recover-recipient`: skrypt wymaga dokładnie jednego zakończonego
niepowodzeniem runu o podanym ID i SHA, attempt 1, kodu błędu, braku
artefaktów, braku tagu, istniejącej ochrony tagu oraz lokalnego testu
oryginalnego klucza publicznego. Przypięty plan pozostaje identyczny:
cfd89f4d91684036841ed7412b675e4b6e48d157b811298f7730d87c8388e009.
Nowa zgoda czasu wykonania dotyczy dokładnie tego planu, max 173.
Nie ma nowej rezerwacji alternatywnej, nie usuwa się istniejącej.
Drugi dispatch po tym recovery jest blokowany, a runner nadal wymaga
atomowego utworzenia tego samego tagu i samodzielnej zgody właściciela.
Testy R13 offline: 63/63 PASS, w tym fingerprint i guard recovery.
