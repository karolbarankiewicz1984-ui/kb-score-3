# T13 — antyduplikacyjny audyt Poisson/NB, pooling i siły rywala, 23.12.2026

**T13_REUSE_EXISTING_SINGLE_LEAGUE_POOLING_AND_ADJUSTED_MODELS / CROSS_LEAGUE_HIERARCHY_DEFERRED.**
Baza `main cf0d3bd1672b499d600c569d100122a766873905`. Właściciel słusznie wskazał, że te prace mogły zostać wykonane. Odczyt backlogu, rejestru, pełnego drzewa main (6370 wpisów, not truncated), wyszukiwanie kodu/commitów oraz źródła **z przypiętych draftów, nie tylko main**. Brak nowego fitu, modelu, nowych prognoz, workflow dispatch i sport API; bez zmian działających P0/R13, budżetów, ENG TEST, 15/29, formalnych GATE16/17 i wcześniejszych protokołów. Nowy wariant T12 pozostaje nieaktywną propozycją, nie rozpoczynać drugiego challengera.

## 1. Dowody kodu — co realnie istnieje i czego NIE przebudowywać

| Pozycja | Przypięte źródło | Wniosek |
|---|---|---|
| A7 #191/#204/#205 | main: `scripts/kb3_p2_native_retro_train.py` blob 7a770da6e2b59a767fb3e36eaf00624e66246ea4; `src/kb3_p2_count_research.py` blob 71d6dbd15840b784dcd4a7d5522765d37b8c8978 | 8 lig × 4 natywne pola = 32 zestawy dopasowanych średnich/dyspersji; statyczny Poisson/NB moments, niezależne parametry ligowe TRAIN, granica Poissona przy braku overdispersion. Nie ma nowego pooling między ligami. |
| ESP [#233](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/233) | head 5a991922ce582d3a67583dfaff2d1d8b5c41b08b, `src/kb3_laliga_count_comparison.py` blob 9691ea31d71593f867fdfe94e6cf167a4eea917f | rolling_mean, PRIOR_MATCHES=5, for/against przeciwnika, role home/away, zagnieżdżone last5/10/15; 9 wariantów. |
| GER [#235](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/235) | head fc148ba06602a1e54b96b1fa4735f05595ce1907, `src/kb3_bundesliga_count_comparison.py` blob 9f1c7127037081bdaf35050762e85b4a581d2f37 | Ten sam algorytm, odrębny TRAIN, identyczne funkcje rolling_mean. |
| FRA [#236](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/236) | head 8a633b8c83ab842ae8dd9da0888214d545ccd59c | wspólny `src/kb3_rolling_count_comparison.py` blob 26b0515b9dfb4ad2c477a117a73bd3601d7e0fed |
| ITA [#237](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/237) | head 5648f0613c4b485a28fe6a11e8093405f6be750a | dokładnie ten sam blob co FRA, parametry ligowe osobno |
| [#229 R11e](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/229) | head a430a6193dda2fdb799f21396ba00e5b73e21d68; `scripts/kb3_r11e_experiment.py` blob 1d8ac8838c9db7bcbbb608b852f019526752e958 | strata Poissona z ridge 12, osobny efekt drużyny i przeciwnika, obie oceny Elo, all/home/away, rolling, min. 5 wystąpień drużyny, półokres ważenia 120 dni, NB2 z nadmiaru wariancji reszt sum. To regularyzacja efektów (częściowe ściąganie), nie pełny hierarchiczny model wieloligowy. |
| [#230 R11f](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/230) | head 27a0c9e6b3e810619a570b9dd8818eb0a354efeb; `scripts/kb3_r11f_experiment.py` blob f9db0206a79e7629942d720c5b9957b44f3691b2 | reuse R11e; osobny freeze/kalibracja, stała 50/50 i empirical FIT, 305 meczów POL. Soccer Data nie mieszać z PitchAPI. |
| [#249 R13](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/249) | `scripts/kb3_r13_shadow_start.py` blob c14b76b224158700cd00370819d29003848ddf61 na head 5a53ee364d81d228243b444db399519e1db5656c, **identyczny blob na oryginalnym starcie b2445f21a5bdbf63a5b24a5b0751ebe84bb0d5d1**, identyczny count probability blob co main | Prospektywne przeniesienie dokładnego wzoru R05/R11 na zachowane fit i historię, nie nowy fit. Nie ingerować w owner-local loop. |

Wzór już używany (dla każdej roli i każdego N=5,10,15): q_H=(H_for+A_against)/2, q_A=(A_for+H_against)/2, μ=(μ_H+μ_A)/2, λ_N = suma po rolach [μ_role/μ × (N·q_role+5·μ)/(N+5)] dla μ>0, inaczej 0. Zagnieżdżone warianty uśredniają λ dla okien do N; Poisson/NB używa odpowiednich parametrów dyspersji z TRAIN. To udział średniej ligowej 5/(N+5) (50%, 33.3%, 25%); nie nazywać tego nową funkcją. R11e wykorzystuje jawne Elo i odrębne parametry role/team w regularyzowanym modelu; bardziej kompleksowe niż proste okno.

### Nowy, wyłącznie odczytowy dowód równoważności

Pobrano 8 plików kodu z podanych headów, wszystkie Git blob SHA zgodne z pobranymi bajtami. Zweryfikowano też identyczność oryginalnego kodu R13 z head aktualnego draftu, bez lokalnej sesji właściciela.
- AST funkcji `rolling_mean` z #233, #235, #236, #237: **4/4 identyczne** bez metadanych linii.
- Z izolowanych, oryginalnych funkcji `rolling_mean`, `forecasts` R13 oraz `line_number`, `probabilities` z main odtworzono **96 syntetycznych par**: 4 zestawy średnich ról (w tym 0/0), 2 rodziny, 3 okna, 4 progi, losowanie syntetycznych count seed 20261223; wszystkie cztery wersje rolling_mean dawały identyczne średnie, R13 probability parity 96/96, maksymalna różnica = 0.0. Kontrole statyczna i empirical również identyczne z referencją. Żadna funkcja fit/forecast live ani jakikolwiek import z I/O nie został uruchomiony; ekstrakcja wyłącznie sprawdzonych funkcji AST. Próg 4.5 jest tylko testem matematyki, nie zgodą na kartki. To test równoważności wzoru, nie empirycznej trafności, certyfikacji PIT, adaptera okien ani bieżącego procesu telefonu.

## 2. Już odebrane wyniki (zachowane agregaty z rejestru, nie nowy odczyt prywatnych JSON)

| Scope | Rynek | Wariant | LL empirical | LL wariantu | Brier empirical | Brier wariantu | RETRO HOLDOUT N |
|---|---|---|---:|---:|---:|---:|---:|
| ESP | faule 24.5 | P15 | .6952 | .6594 | .5020 | .4666 | 209 |
| GER | faule 24.5 | NB15 | .4886 | .4427 | .3060 | .2732 | 171 |
| FRA | faule 24.5 | P15 | .6815 | .6368 | .4883 | .4455 | 161 |
| ITA | faule 24.5 | P15 | .7019 | .6788 | .5087 | .4862 | 214 |
| POL (odrębne źródło) | strzały 24.5 | P calibrated | .6168 | .6087 | .4249 | .4174 | 305 |

Cztery ligowe wyniki rolling dla fauli miały ujemne CI95 obu strat versus empirical i własna statyczna rodzina, ale w żadnej z nich nie udowodniono przewagi nominowanego last15 nad last10 dla obu strat. Nie sumować różnych rynków jako niezależnych meczów, nie rankować lig wg niewspólnego LL, to retrospektywa, nie PIT i nie dowód awansu. Wszystkie cztery badania z decyzją NO-GO wdrożeniową, kandydatury już objęte R13. Strzały P calibrated POL jest osobną nominacją, nie R13 czterech lig.
R11e (306 HOLDOUT 2024/25): żadna surowa adjusted wersja nie pokonała najlepszego prostego wariantu jednocześnie w Brier i LL; po temperaturze faul A-NB .6962 LL, celne A-P/A-NB .6935, nadal powyżej stałego .693147. R11f (305/35 tygodni, 2025/26): faule adjusted NB calibrated LL .6961 vs empirical .6915, Brier .5024 vs .4984, CI LL [-.026719,.037492], Brier [-.025584,.03483]. Strzały adjusted P calibrated LL .6896 i Brier .4956 znacząco punktowo gorsze od prostego P calibrated .6087/.4174. Celne adjusted P calibrated .6948/.5016 vs empirical .6923/.4991; oba CI obejmują zero. Złożoność nie wykazała ogólnej przewagi; nie powtarzać tych prób ani nie stroić po wynikach.
Ostatnie utrwalone dane operacyjne #249: 26 frozen rows/12 meczów, 7 settlement rows z 4 meczów (22.12 po odczycie właściciela); nie jest to dzisiejszy odczyt z telefonu ani benchmark jakości. Oryginalny review R13 16 tyg. + 7 dni; minimum 50 różnych rozliczonych meczów i 8 tygodni per liga/rynek pozostaje. Zmiana na 7 tygodni właściciela dotyczy formalnego Step17, nie R13.

## 3. Jedyny możliwy rzeczywiście nowy temat — odłożyć, nie trenować

Nie znaleziono w przejrzanym main, kodzie powyższych draftów ani wynikach wyszukiwania commitów pooling/cross-league/hierarch/shrinkage wykonanej walidacji **wspólnie estymowanego wieloligowego modelu count z częściowo współdzielonymi parametrami lig i drużyn**. Nie jest to dowód obejmujący każdą historyczną/usuniętą gałąź. Globalny CatBoost dla 1X2 nie jest takim count modelem. Osobne ligowe efekty i fixed prior 5 już są; nie nazywać ich nowym wieloligowym modelem.

Jeśli kiedyś odrębnie uzasadnione: jedno pole faule 24.5 90min (spójny PitchAPI; osobno od Soccer Data), kontrola dokładnie obecnego fixed-prior lastN i statycznego/empirical na identycznych meczach; współdzielenie siły między ligami oceniane poza znanymi foldami, nie ponawiać treningu na odsłoniętym HOLDOUT. Odrębny protokół przed uruchomieniem, gwarancja niezależnego czasu i train/forward, dopuszczona definicja, naprawa braku pełnego parity T11, brak zaglądania do wyników; co najmniej porównanie wspólnych par z LL/Brier oraz CI, ocena per liga. Nie aprobować fitu, nie aktywować drugiego challengera; odroczyć ze względu na otwarte T12/T11/R13. Nie trzeba czekać bezczynnie: T14 odczytowa inwentaryzacja LightGBM/XGBoost/istniejącego ML z pinami i wynikami, jeśli wcześniej wykonane — REUSE/NO-GO zamiast implementacji. T15 analogicznie. W każdej kolejnej decyzji najpierw główny rejestr oraz **niezmergowane drafty**, przypięty kod + wynik z odbioru; nie utożsamiać braku w main z brakiem pracy. Nie uruchamiać modeli tylko dlatego, że istnieją w backlogu.

**Odbiór T13: audyt duplikacji zakończony, dotychczasowe elementy REUSE.** Brak nowego modelu/fit/prognoz, brak dodatkowego sport API, nie zmieniono modeli, produkcji, P0/R13, budżetu; brak nowego benchmarku i przewagi, formalny stan 15/29 bez zmian.
