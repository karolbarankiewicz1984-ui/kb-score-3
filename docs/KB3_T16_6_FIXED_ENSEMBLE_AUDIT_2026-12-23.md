# T16.6 — ensemble: jedna mieszanka o stałych równych wagach, 23.12.2026

**T16_6_FIXED_WEIGHT_DIAGNOSTIC_COMPLETE / NO_PROSPECTIVE_FREEZE / NO_PROMOTION.** Realny scoring archiwalnych prawdopodobieństw 1X2 na dokładnie wspólnych 160 meczach. Wagi 1/3,1/3,1/3 dla M0, Elo-only, CatBoost no-xG ustalono jako jedyną nieuczoną regułę przed nowym scoringiem; to badanie już oglądanej próbki, nie dowód historycznej rejestracji wag lub nowy niezależny TEST. Wynik nie pokonuje CatBoost w obu proper losses. Keep M0, bez wdrożenia.

## 1. Nie dublować #198

- Main przed audytem dcb323fe233c3c96cccd9a4cb5ef0215911932c3, tree 4b34d50908b58394c69661f83f5c48d83d9c691e. Sprawdzono drzewo, T06/T14/T16/T16.5, #115 (5-engine scorer, merged 4c26eb47fabd609f85d85b1d6bea23ba314d8e89), #198 (merged fdf77b87be130cc56fc40eede0392ca968e4002c), #201 (merged 9861a3b68992fee8f716d52d94b851ef83d82b24), wyszukiwanie ensemble/equal weight/fixed weight/50/50. Istnieje P3 prototype, nie odnaleziono równoważnego wyniku tej konkretnej mieszanki na strict224 intersection (nie jest to dowód globalnej nieobecności).
- P3 protocol blob 66735dc573086947010fba364718fece54000e2c, src/kb3_xg_forward_research.py blob 1655ae2d9ed8f5fc326575fc2a0af3cebfeca328: freeze_ensemble wymaga TRAIN_ONLY approved manifest, SHA, wcześniejszego pin przed podstawowymi forecastami, dokładnych model/fixture/clock pins, niezależnych host archives i własnego niezależnego archive ensemble. Brak pinów => fail closed. config/kb3_operational_market_pins.json blob 151a1f6fbb4b61b906862d6e6141d6a3d356c31c, entries=[]; prywatne pakiety poza zakresem. Nie uruchomiono freeze_ensemble i nie nadano syntetycznej attestation.
- Bazy w src/kb3_step17_forward_challengers.py blob 2a3f1748a06c8add0f1f9c1bde273ecf7e50d493: M0_ELO_POISSON_RESEARCH_720TRAIN_V1 (param pin 55310f0e1dd3842e6d876069ef21b1380901b3a6cc6884cf6ec6ea351a5812d1; manifest add298d85ec2957f657bf6a6765cc093b284119bb2f45e001278bfd0c90da8bb), KB3_STEP17_ELO_ONLY_TRAIN720_DRAW_V1 (ten sam param SHA, inna funkcja expected points + TRAIN draw), KB3_STEP17_CATBOOST_M1R_BASE_TRAIN720_NOXG_V1 (CBM pin 07af285ff9dd45fa13dd54fd5e805270aff469434955cce998b601875f8fdab8, 85 cech, TRAIN720). Są trzy różne funkcje prognozy, nie statystycznie niezależne źródła: Elo i M0 dzielą Elo; wszystkie mają wspólny cutoff/parent/feature lineage. Żadnych dodatkowych głosów dla temperatur T=.7. No new binary reauthentication or inference. Prosty comparator TRAIN720 frozen class prior (1=314/720, X=168/720, 2=238/720; source original training audit blob ba9472f5d924322bd01feb635f8cab5387f7784b), nie nowy fit.

## 2. Tożsamość i dokładna kohorta

T06 run 51227123509, artifact 17618653086, snapshot 23.12 02:22:48 UTC. Pobrany istniejący ZIP SHA256 f16428920fa33f4fe2ae188e848929978029ae02f944160daa2b63967e46bc01; SQLite SHA256 7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da przed/po; mode=ro&immutable=1, query_only, integrity ok, no FK violations. 503 M0 forecasts, 489 proof+settlement metadata; 430+430 original child rows (638 child proofs), 307 complete settled triple metadata zgodne z T06 (bez ponownego odczytu chronionych etykiet).
- Exact FIT100 / HOLDOUT50 fixed metadata PIN z T16, strict224 ID SHA fa1710dbc7136295630b55c40385274608893ed7f3dd08b2bfca39a95f1f360e. Przed odczytem etykiet/probabilities wykluczono FIT100, HOLDOUT50, wszystkie uchybienia do strict post-review (capture/kickoff po 23.11 02:47:33 UTC), oraz brak kompletu 2 child proofs. 160/224 (71.43%); 64 brakujących wspólnych meczów, brak imputacji; 50 z 307 należy do chronionego HOLDOUT, metadata only, nie scoring. 97 earlier non-HOLD common (w tym 27 FIT100) tylko metadata; nie zakwalifikowano jako TRAIN dla T16.7, nie badano jeszcze ich outcome ani dojrzałości względem przyszłego fit cutoff.
- 160 parent forecast hashes, 160 parent proof hashes, exact 160 settlement hashes (reuse T16.5 verified_pairs blob 4a6e21c49bb9fe3eb6e267dfa2e8f893e59fbeea), 320 child forecast hashes, 320 child proof hashes. Każdy model/version/pin, match/league/kick/freeze, feature/source chain, 90min horizon, common parent and artifact ID/server time, pre-kickoff−90 min, audit and settlement before snapshot verified. Child host proof logic corresponds to src/kb3_step17_challenger_provenance.py blob 692ee004b8698baa2c421d73308f5b548986cd0d. Spójność zachowanych attestation, nie ponowne zewnętrzne uwierzytelnienie każdego hosta. ENG TEST nieczytany, no other HOLDOUT50 labels, no duplicate fixtures.
- Membership SHA 9f36d33692e33f98a22fad1a107e24a2e5dc22d8b10c7aeafe7fb87c113e9466; proof/settlement map SHA 06ce2638d496dbf2fc9f1d50457b0ea03bde4c9bdc0c8ecf5ffedce170b8ceb4. Classes 1/X/2=67/39/54. Weeks W48=20, W49=54, W50=23, W51=61, W52=2. 5 weeks, no new independent future test. No partial-coverage extrapolation.
- 160/160 different vectors per each of the 3 base pairs; mean total variation M0–Elo .051848, M0–Cat .111638, Elo–Cat .094616, top1 disagreement 6/18/18. Wykrywa brak identyczności, nie niezależność. Nie używać 480 predykcji jako 480 meczów.

## 3. Jedna wcześniej określona formuła i nowy diagnostic rescore

p_mix(label) = (p_M0(label) + p_Elo(label) + p_Cat(label))/3, dla każdego label 1/X/2. Brak strojenia, usuwania silnika według wyniku lub dodatkowych wariantów. Użyto existing metric/prob/paired_ci (blob 5ae07b0c4c8504423376171091e10950c8d3cba6) na identycznych 160 meczach, Brier multiclass sum3 (not /3), natural LL, ECE top1 5 bins. Diagnostic only: brak historycznego pin i własnego host artifact dla mix, nie przekazano go jako FORWARD_GITHUB_HOST_ATTESTED do formalnego compare.

| Model | N | LL | Brier sum3 | Top1 acc | ECE5 |
|---|---:|---:|---:|---:|---:|
| M0 | 160 | 1.02710057 | .61578962 | .50000 | .04653796 |
| Elo-only | 160 | 1.02650598 | .61686249 | .50000 | .02527679 |
| CatBoost no-xG | 160 | 1.00521259 | .59869224 | .53125 | .05173273 |
| Equal three | 160 | 1.01101139 | .60481362 | .51875 | .01970832 |
| TRAIN720 prior | 160 | 1.07583533 | .65178627 | .41875 | .01736111 |

Delta mix−M0 LL −.01608918 (−1.57%), Brier −.01097600 (−1.78%), accuracy +1.875pp; mix−Elo LL −.01549459/Brier −.01204887; mix−Cat LL +.00579881/Brier +.00612138, accuracy −1.25pp. ECE top1 mix lower than single models, but prior even lower without predictive skill; not a promotion criterion by itself. CatBoost best observed proper losses; mix does not beat best standalone. All six paired loss CI null (five weeks vs existing min7), no inference or formal winner. Not a new forward ensemble freeze. Do not select weights or leagues on this viewed subset.

| Liga | strict224 | Common | Mix LL | M0 LL | Cat LL |
|---|---:|---:|---:|---:|---:|
| BEL | 21 | 14 | 1.017978 | 1.045851 | 1.010039 |
| ESP | 37 | 24 | .932765 | .972518 | .896902 |
| FRA | 20 | 10 | 1.174962 | 1.093399 | 1.317021 |
| GER | 29 | 20 | .917828 | .946699 | .887448 |
| ITA | 34 | 24 | 1.095853 | 1.097624 | 1.097524 |
| NED | 27 | 23 | 1.045855 | 1.045239 | 1.054415 |
| POL | 23 | 17 | .968443 | .986116 | .963835 |
| TUR | 33 | 28 | 1.007104 | 1.047797 | .973976 |

Małe grupy i ograniczone coverage, opisowe. Nie dostrajać per liga. Pełne aggregate metrics per league/week i pairwise w evidence. T16.4 TRAIN80 odrębne zadanie; R13 i count nie oceniano, P0/R13 continuity niezależnie.

## 4. Weryfikacja i decyzja

Nowe audyt/test/evidence w research/t16_6. Canonical report SHA256 e41a640b6ad1b4fa7e9f655585f86324f32356f274bc9eaea79291c2fc58245e, file SHA256 a0dfc3a1a8e8ad1a2a457b2a3c2e3f6f6ab67ee4428e92398801e5724ef83d6f. Dwa realne przebiegi identical byte-for-byte; zły DB SHA odrzucony bez output. 20/20 new synthetic tests, 50/50 T16, 19/19 T16.5 i 9/9 Step17 scorer: razem 98/98; nie pełne repo CI. W testach tożsamość obiektów, geometry simplex, exact 3 bases, duplikaty, selected IDs, tampered proof/pin, late host, future audit. Brak nowych raw files w repo.
  
```bash
PYTHONDONTWRITEBYTECODE=1 python -m unittest research.t16_6.test_audit_fixed_ensemble -q
PYTHONDONTWRITEBYTECODE=1 python -m research.t16_6.audit_fixed_ensemble ledger.sqlite --output equal-three.json
```

**T16.6 diagnostic complete / equal weight not nominated for deployment.** T16.7: odczyt wcześniejszych 97 common non-HOLD metadata (27 FIT100) pod kątem prawdziwego chronologicznego TRAIN and mature outcome cutoff, nie automatycznie gotowy TRAIN. Zaproponować jeden constrained simplex weights fit z regularizacją w stronę equal, tylko kwalifikowane wcześniejsze dane, bez doboru na strict160/224 lub chronionym HOLDOUT. Ustalić z góry jedną procedurę, benchmark frozen M0/Elo/Cat/equal, potem versioned manifest w odpowiednim czasie, własne prospective freeze+host archive, nowe rozliczenia na identycznych meczach i min 7 tygodni/>=100 paired dla formalnego Step17 wraz z pozostałymi warunkami. Jeśli nie ma dostatecznych kwalifikowanych wcześniejszych danych, odłożyć fit i mierzyć brak. T16.8/9 separate. Nie uruchamiać prototypu bez właściwych pinów, nie nazywać fixed equal weight produkcyjnym. Formalne 15/29, GATE16 i GATE17 PENDING, full-five 0 w pinned source. Zero sport API/OddsPapi, workflow dispatch, fit, zmian modeli/prod, pętli P0/R13, nowych metryk R13, ENG TEST. Bez zmian harmonogramu monitoringu T16.4.
