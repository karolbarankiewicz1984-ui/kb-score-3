# Jednorazowy pilot PitchAPI dla historycznego ENG

Plan `ENG_HIST_2023_2026_RETRO_V1` obejmuje 18 meczów i najwyżej 36 prób HTTP do PitchAPI. Przypięty SHA-256 oryginalnego pliku to `2367e6bcd31a4cb4b7e8741bdfa9f60a5d5c99fba6f59cdd2b9936ed33ce425e`. Bieżące potwierdzenie z UserLAnd obejmuje obecność klucza i wykorzystanie 0/36 prób. Uruchomienie wymaga odrębnego odbioru.

Kolektor przygotowany w drafcie wykonuje jeden `GET /v1/matches/{id}/stats` na mecz, czyli najwyżej 18 z 36 prób. Ten wariant wymaga potwierdzenia na oryginalnym planie. Przy błędzie zatrzymuje się i zachowuje zaszyfrowany raport częściowy. Używa wyłącznie statystyk `All` z potwierdzoną tożsamością meczu i kolejnością obu drużyn. Przelicza kompletność fauli, rożnych, strzałów ogółem i strzałów celnych. Pole liczy się do kompletu, jeśli ma poprawną liczbę dla każdej strony. Raport obejmuje każde pole oraz wspólny komplet czterech pól względem 18 zaplanowanych meczów. Odpowiedź zbiorcza PitchAPI może zawierać kartki. Kolektor pomija je i archiwizuje wyłącznie cztery pola oraz metadane odczytu. Wynik ma charakter retrospektywny.

## Odbiór przed uruchomieniem

1. W prywatnym UserLAnd potwierdzić SHA-256 oryginalnego pliku oraz zgodność struktury i metody pobrania. Adapter oczekuje w JSON kluczy `plan_id`, `league` (`ENG`), `max_http_attempts` (`36`) i tablicy `fixtures` z 18 unikatowymi rekordami. Każdy rekord zawiera `match_id`, `season` (`2023/24`, `2024/25` albo `2025/26`), `home_team_id`, `away_team_id`. Ustalić te informacje wyłącznie z zatwierdzonego planu. Oryginału brakuje w checkoutcie, więc zgodność adaptera z nim pozostaje do sprawdzenia. Jeżeli struktura lub metoda się różni, dostosować kod w drafcie i ponowić testy offline. Zachować bajty oryginału i jego hash.
2. W panelu dostawcy potwierdzić, że istniejący klucz obejmuje wszystkie planowane odczyty bez dopłat, z zapasem do limitu pilota. Potwierdzić bezpłatny standardowy runner w publicznym repozytorium i brak dodatkowej opłaty za jednodniowy artefakt. Odbiór kosztu opiera się na tych ustawieniach kont. Kod nie wykonuje dodatkowych prób HTTP do weryfikacji kwoty i nie może sam zweryfikować warunków rozliczeniowych.
3. Przed wprowadzeniem sekretów skonfigurować GitHub Environment `eng-pitchapi-pilot-v1`, dozór zatwierdzającego, wyłączenie samodzielnego zatwierdzania i dostęp tylko z `main`. Dodać regułę chroniącą tag `kb3-eng-hist-2023-2026-retro-v1-reserved` przed aktualizacją i usunięciem, z dozwolonym utworzeniem przez workflow. Tag powstaje atomowo przed pierwszym odczytem i zużywa następne uruchomienie nawet po przerwaniu. Zachować tag także wtedy, gdy upload artefaktu się nie powiedzie lub artefakt wygaśnie.
4. W tym dedykowanym środowisku umieścić `ENG_PILOT_PLAN_B64` z oryginalnymi bajtami planu zakodowanymi w Base64 bez zawijania linii oraz `ENG_PILOT_RECIPIENT` z publicznym kluczem OpenPGP odbiorcy. Niezależnie potwierdzić w UserLAnd odcisk klucza i możliwość odszyfrowania. Klucz prywatny zostaje w UserLAnd. Workflow korzysta z istniejącego sekretu repozytorium `PITCHAPI_API_KEY`.
5. Po osobnym odbiorze umieścić w tym środowisku sekret `ENG_PILOT_APPROVAL` w formacie JSON z polami poniżej. Workflow wymaga ręcznego `workflow_dispatch` na `main` z dokładnym SHA-256 planu oraz akceptacji zadania w dedykowanym środowisku.

| Pole zgody | Wartość |
| --- | --- |
| `plan_sha256` | SHA-256 podany powyżej |
| `route` | `GET_MATCH_STATS_ALL` |
| `used_http_attempts` | `0` |
| `max_http_attempts` | `36` |
| `max_additional_eur` | `0` |
| `pitchapi_included_without_overage` | `true` po potwierdzeniu rozliczeń PitchAPI |
| `github_runner_and_artifact_at_zero_cost` | `true` po potwierdzeniu rozliczeń GitHub |
| `expires_utc` | Termin ważności w UTC, ISO 8601 |
| `recipient_fingerprint` | Pełny odcisk głównego klucza OpenPGP, wielkie litery szesnastkowe |

## Odbiór w UserLAnd

Po zatwierdzonym przebiegu pobrać artefakt `eng-pitchapi-pilot-userland` w ciągu jednego dnia także wtedy, gdy job oznaczył wynik jako częściowy. Rozpakować wyłącznie do prywatnego katalogu poza repozytorium. Odszyfrować plik i odczytać z JSON klucze `complete_both_sides_by_field`, `complete_all_four`, `validated_responses` i `attempted_http_requests`. Szczegóły meczów pozostają w tym samym lokalnym raporcie.

```bash
umask 077
gpg --output eng-pitchapi-pilot.json --decrypt eng-pitchapi-pilot.json.gpg
```

## Testy offline

```bash
python3 -m unittest discover -s tests -p test_kb3_eng_pitchapi_pilot.py -v
```
