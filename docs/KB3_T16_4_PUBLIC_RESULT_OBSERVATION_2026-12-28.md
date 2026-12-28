# T16.4 — nowa publiczna obserwacja trzech historycznych wyników

Nową paczkę zebrano **28.12.2026 o 18:17:32 UTC** z renderu czterech publicznych stron ligowych w czytniku WWW. Zegar UTC zapisano przed i po odczycie, z rozdzielczością jednej sekundy. Żądania HTTPS z terminala do obu domen były blokowane przez konfigurację sieci. Paczka przechowuje znormalizowane fakty z renderu, a SHA256 dotyczy dokładnych bajtów zapisanych plików JSON.

| Przypadek z audytu | Gospodarz – gość | Wynik regulaminowy | Zmieniony termin UTC |
|---|---|---:|---|
| FRA `m_1ronn6` | Auxerre – Paris FC | 0:1 | 07.11.2026 18:00 |
| FRA `m_264TKg` | Paris Saint-Germain – Troyes | 1:0 | 07.11.2026 20:05 |
| POL `m_4dpQ5H` | Radomiak Radom – Wisła Kraków | 0:0 | 21.11.2026 19:45 |

Podsumowanie 10. kolejki Ligue 1 podaje oba końcowe wyniki FRA. Osobny komunikat ligi podaje zmienione godziny 19:00 i 21:05 CET. Relacja Ekstraklasy pokazuje końcowe 0:0, godzinę 20:45 CET oraz koniec meczu w doliczonym czasie. Artykuł ze skrótem potwierdza wynik i pełną datę POL. [Wyniki Ligue 1](https://ligue1.com/en/articles/l1_article_6054-j10-les-enseignements-du-week-end-ligue-1-2026-2027) · [Komunikat o zmianie godzin](https://ligue1.com/fr/articles/l1_article_6040-) · [Relacja Ekstraklasy](https://ekstraklasa.org/mecz/3141ed0a-7da2-482a-8126-065afd29c91d/radomiak-radom-wisla-krakow/relacja/) · [Datujący wynik artykuł Ekstraklasy](https://ekstraklasa.org/aktualnosci/skrot-radomiak-radom-00-wisla-krakow-okazji-nie-brakowalo/)

[Osobny manifest](../research/t16/evidence/public-observation-2026-12-28T181732Z/public-observation-manifest.json) wiąże cztery pliki źródłowe, ich bajtowe SHA256, trzy ID prognoz i SHA256 [poprzedniego audytu](../data/audits/KB3_T16_4_SHIFTED_OFFLINE_PREFLIGHT_2026-12-28.json). Oryginalna paczka `.capture` pozostaje niedostępna. Jej zapisane historyczne hashe i dowody zachowano. Pierwszy czas publikacji wyniku pozostaje nieustalony. Nowa obserwacja ma zakres publicznego potwierdzenia rezultatu. Lokalny podpis właściciela ma osobną domenę `T16.4/public-result-observation/v1` i potwierdza przegląd tego manifestu. Ścieżka rozliczeń wciąż wymaga własnego dowodu natywnego i decyzji właściciela. Trzy mecze historyczne pozostają w kwarantannie.

Manifest przekazany do podpisu ma SHA256 `31ef09271e1d0b7a38743d71b39ddbf335eca7b384d966c4e08f7174d69b1c96`.

## Powtórzenie obserwacji

1. Utwórz nowy prywatny katalog z bieżącym czasem UTC w nazwie. Przed otwarciem każdej z czterech publicznych stron zapisz `date -u +%FT%TZ`. Zapisz `observed_at_utc` z tego samego zegara po odczycie potrzebnych danych. Użyj publicznego widoku WWW albo powyższego czytnika i zachowaj odpowiednią wartość `method` ze schematu. Zbieranie nie wymaga tokenów ani wywołań sportowego API.
2. Użyj struktury czterech przykładowych JSON-ów z nowej paczki. W każdym zapisz URL, metodę, start, koniec i fakty widoczne na danej stronie. Rozróżnij wynik końcowy po 90 minutach z czasem doliczonym, terminarz i datę meczu. Przelicz podaną godzinę lokalną na UTC. Wykorzystaj powiązanie z ID przypadku z audytu dopiero po porównaniu ligi, daty i kolejności drużyn. Jeśli widok jest niedostępny, niejednoznaczny lub sprzeczny z audytem, zachowaj zebrany materiał jako diagnostykę i wstrzymaj podpis.
3. Z checkoutu gałęzi badawczej uruchom `python -m research.t16.public_result_observation assemble /prywatny/katalog/nowa-obserwacja`. Weryfikator waliduje wszystkie cztery wejścia i tworzy nowy manifest tylko pod nieistniejącą nazwą. Zestaw oczekiwanych meczów i wyników pochodzi z przypiętego audytu, wcześniejszego przeglądu i crosschecku. Pola manifestu wynikają z nowej treści i jej zegarów.
4. Uruchom odczytową weryfikację z procedury poniżej. Udostępnij manifest z czterema JSON-ami, podając SHA256 manifestu i archiwum osobno. Zachowaj każdą udaną obserwację jako oddzielną paczkę.

## Lokalny przegląd i podpis właściciela

Rozpakuj ZIP do prywatnego katalogu. Z zaufanego checkoutu gałęzi `research/t16-4-append-only`, ze środowiskiem Python KB3 i pakietem `cryptography`, zweryfikuj paczkę.

```bash
python -m research.t16.public_result_observation verify /prywatny/katalog/observation
```

Oczekiwany komunikat to `CONTENT_VERIFIED_OWNER_SIGNATURE_PENDING` z trzema przypadkami i podanym wyżej SHA256. Sprawdź bieżący render czterech stron oraz przypisanie gospodarza, gościa, wyniku i godziny. Jeżeli treść się zgadza, podpisz lokalnie nową obserwację.

```bash
python -m research.t16.public_result_observation sign /prywatny/katalog/observation \
  --owner-key /prywatny/katalog/klucz-wlasciciela.pem \
  --signature /prywatny/katalog/owner-public-observation.json
```

Polecenie w terminalu pokazuje treść przeglądu, URL i SHA256. Wymaga ręcznego potwierdzenia `PODPISUJĘ WYŁĄCZNIE NOWĄ OBSERWACJĘ T16.4`. Podpis RSA-PSS/SHA-256 wiąże dokładne bajty manifestu i rzeczywisty czas przeglądu z przypiętym publicznym kluczem właściciela. Podpis powstaje w oddzielnym pliku 0600. Klucz prywatny pozostaje na urządzeniu właściciela. Podpis można zweryfikować bez niego.

```bash
python -m research.t16.public_result_observation verify /prywatny/katalog/observation \
  --signature /prywatny/katalog/owner-public-observation.json
```
