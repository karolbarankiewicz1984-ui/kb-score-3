# R13 — odebrany backfill i ponowna diagnoza gotowości
20.12.2026. Run 50600253522, job 156133346706, main
322f60628c46855935c6ee2406460bdad842b1eb. GitHub SUCCESS, 6m22s,
R13_COLLECTION_SEALED. Artefakt 17357665889, 309204 B, utworzony
2026-12-20T09:01:26Z, ZIP digest
b8210989ff1d2a36e6f555cc4324f1d3de8b9dc2597da4cf5cfbbfc9e3af3fc0.
Owner UserLAnd: R13_RESULT_RECEIVED, 173/173 attempts/observed, wszystkie
cztery pola oraz pełny komplet 173/173, ESP 73 GER 34 ITA 66.
SHA-256 odszyfrowanego raportu ze zrzutu właściciela:
1ed642542f82269a83fdec62427199eecf38d0781e1b0f980ea09bcc7af6eb80.
Nie odczytano prywatnego raportu w Cloud.

Następny krok: `scripts.kb3_r13_received_review` wyłącznie w UserLAnd,
bez nowych zapytań dostawców. Wymaga oryginalnego ZIP pod przypiętym digestem
GitHub (309 KB, ponowny odczyt z GitHub, nie PitchAPI), identycznego
ciphertextu z już odebranym artefaktem oraz dokładnego owner-reported SHA
odszyfrowanych bajtów. Nie wymaga ponownego odszyfrowania/hasła.
Przelicza 173 oryginalnych payloadów: ich SHA raw i canonical, kolejność i
tożsamość przypiętego planu, zegary po oryginalnym snapshot, przed hostem,
oba zespoły, dokładne All=FirstHalf+SecondHalf i cztery pola.
Więże 57 wcześniejszych kandydatów A7 z istniejącą zweryfikowaną kohortą i
receipt, dokładnie rozłączną partycję 230 (ESP 94 GER 55 ITA 81).
Świadectwo hosta dla nowych danych odnosi się do dokładnego ZIP i
potwierdzonego przez właściciela odszyfrowania; nie jest certyfikatem
historycznego PIT. Nie używa nowych danych przed czasem hosta.

Odczytuje istniejący cache Step17 (bez ENG) raz, stosuje zaktualizowany
preflight z #244 na **bieżący** czas, tylko do widocznych przyszłych
celów przed cutoff 2h, odrzuca zbyt stary indeks, konflikty, brak pełnych
okien i dowodów okresu. Nie zastępuje niezweryfikowanej obserwacji cache
danymi uzupełniającymi. Wynik pozostaje diagnozą kandydatów i nie
certyfikuje indeksu ani kompatybilności bukmacherskiej. 14 pierwotnych
celów pozostaje poza upoważnieniem do rozliczenia; nie odtwarza
prognoz historycznych, nie wykonuje fitu, freeze, settlement ani TOP.
Żadnych zmian produkcyjnych, API, nowych kont, kluczy i haseł.
Prywatne ID nie trafiają do publicznych logów.

Testy offline 76/76 R13; syntetyczne wejścia. Oryginały, aktualny cache
i rzeczywisty ponowny preflight dostępne tylko na telefonie właściciela.
