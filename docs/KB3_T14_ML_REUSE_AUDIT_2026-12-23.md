# T14 — audyt powtórzeń ML (23.12.2026)

**Status: T14_EXISTING_ML_METRICS_REVERIFIED_READ_ONLY / NEW_CHALLENGER_DEFERRED.** To wynik audytu i decyzja o zakresie badania, nie nowy fit, walidacja prospektywna, promocja ani kolejna bramka formalna. Formalne 15/29, GATE16/GATE17 PENDING; T11 pełna rzeczywista parity PENDING, T12 challenger proponowany, nieuruchomiony.

## 1. Zakres i decyzja właściciela

Badany stan main: `d9fb038573717a00a9118b6da1375e4392636376`. Przejrzano drzewo main (6372 wpisy, bez truncation), rejestry, wyszukiwanie nazw LightGBM/XGBoost/LGBMClassifier/XGBClassifier i historii commitów oraz listę 26 otwartych PR i wybrane powiązane drafty #115, #126, #141, #144, #150, #161, #167, #175, #198, #201, #232. Nie znaleziono dowodu istniejącego fitu LightGBM/XGBoost w tym zakresie; nie jest to dowód nieistnienia we wszystkich historycznych/usuniętych gałęziach lub prywatnym cache. 

Właściciel 23.12: „Limity mamy tylko w oddspapi. Reszta API jest dostępna.” Zapis deklaracji dostępności i priorytetu budżetowego, bez weryfikacji aktualnego salda u dostawców. Nie traktować innych API jako domyślnie niedostępnych z powodu budżetu; w następnym audycie użyć istniejącego cache, a rzeczywiste braki pozyskiwać celowo po ustaleniu zakresu i zgodnie z kontraktem/guardami. Nie usuwać istniejących kontroli rate limit, ledgera ani zatwierdzonych ograniczeń poszczególnych kampanii. T14 nie wymaga żadnego wywołania sportowego API (w tym OddsPapi), nie zwiększa limitów i nie uruchamia workflow.

## 2. Inwentarz już zrealizowanych prac

| Dowód | Faktyczny zakres | Decyzja |
|---|---|---|
| GATE14-B/GATE15, M1-R | 720 TRAIN, 374 VALID; M0 lepszy w LL/Brier; osobny wynik binarny T12 | Zachować, bez duplikacji |
| [#126](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/126) | wcześniejszy trzyprofilowy train-only, 720 | Nie utożsamiać train-only z niezależnym TEST |
| [#141](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/141) | xG5 ablation: 1457 TRAIN, 625 VALID, 14 vs 18 cech. Bez xG LL 1.02389350, Brier .61303374, acc 49.92%; xG5 LL 1.02259856, Brier .61198726, acc 49.12% | Mała różnica historyczna, brak dowodu formalnego PIT/promo |
| [#144](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/144) | 12 fitów CatBoost 1.2.8, 3 warianty × 4 okna, trzy walk-forward i 942 wspólne VALID; szczegóły niżej | REUSE; ponowny scoring PASS |
| [#150](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/150), [#167](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/167), [#175](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/175) | clock/xG/three-engine readiness; V3 shared 87 contract NOT_TRAINED; Shadow Six | Nie nazywać protokołu fitem |
| [#161](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/161) | optional xG 683 TRAIN/256 VALID: delta LL +.004830, Brier +.003122; complete xG 196/74: +.004038,+.000984; card ablation +.000807,+.001820 | Brak potwierdzonego zysku, nie powtarzać |
| [#232](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/232) | La Liga CatBoost bez xG i Elo, last5/10/15, istniejący odbiór NO-GO | Nie powtarzać okien |
| [T06](KB3_T06_STEP17_SEVEN_WEEK_POLICY_2026-12-23.md) / rejestr T06 | 307 wspólnych meczów, 7 tygodni; CatBoost no-xG Brier .585779, LL .987040, acc 55.70%; CI strat obejmują zero | Nie są nowym niezależnym TEST; full-five nadal brak |
| [#115](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/115), [#198](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/198), [#201](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/201) | Ensemble prototype/freeze, badawczy scorer, registry 47 fit/calibrated NO_NEW_DATA; brak tu dowodu nowego fitu ensemble na niezależnych parach | REUSE mechanizmu; nie dopasowywać wag na obejrzanych VALID |

R08: istniejący `src/kb3_xg_forward_research.py` (blob `1655ae2d9ed8f5fc326575fc2a0af3cebfeca328`) zawiera `freeze_ensemble`, fail-closed `APPROVED_ENSEMBLE_TRAIN_WEIGHTS_REQUIRED`, co najmniej dwie odrębne bazy, przypięte SHA i wcześniej zatwierdzone wagi z dowodem czasu. Wersjonowany `config/kb3_operational_market_pins.json` ma entries=[]; prywatnego manifestu nie badano. Nie jest to dowód aktywnej promocji ani przewagi ensemble.

## 3. Niezależny odczyt i ponowne liczenie #144

Head draftu `d5d52232021ff81f09963025b2e14abdab38dd57`. Źródła przypięte w tym head:

| Ścieżka w docs/audits | Git blob |
|---|---|
| CATBOOST_ABC_SUMMARY_2026-11-03.json | ba6d326adee99c5bc38eac06c1daf3a053297b0b |
| CATBOOST_ABC_PREDICTIONS_2026-11-03.jsonl.gz | 4225aa9f1c3e916a3f296a3d6f2a94740252d099 |
| CATBOOST_ABC_FULL_RESULTS_2026-11-03.json.gz | 062bec164a53761e04f4d50d21e8c193efdf2f52 |

- Predictions gzip SHA256 `544cd9d3822fa9541591c1bbd8e47c8004a6b4b66b1e3d8edbc0aebc5f426209`.
- Full results gzip SHA256 `2dabaacba0830087e4e23984afa38c8fb0a45e99608ea7ae49b54b0da1469e33`.
- Kanoniczny content report SHA256 `c22367973c4c0ea247b2109edd03d4b18d38bd54e7f1cabe21841cbb3a7c7939`.
- Wszystkie zgodne z historycznym summary. Surowe archiwum 3167 odrębnych (scope, fixture_id), BEL/ESP/FRA/GER/ITA/NED/POL/TUR; fold1 640, fold2 746, fold3 839, VALID 942 (6505 TRAIN w późniejszym podziale; 19 tygodni).
- Każde p 1X2 dodatnie, skończone, sumuje się do 1; ponownie policzono n, Brier multiclass suma 3, naturalny Log Loss, dokładność top1 i ECE top1 5 binów, dla wszystkich czterech silników, foldów, per liga, VALID oraz pooled WF. Sprawdzono train_last_kickoff+3h <= eval_first_cutoff dla każdego podziału, nie indywidualny PIT wszystkich cech.
- `METRIC_AND_N_CHECKS 740 MAX_DELTA 1.9984014443252818e-15` (tolerancja 1e-12); PASS. Pierwsze uruchomienie skryptu wykazało, że summary nie zawiera całych metryk per liga; użyto pełnego raportu, zgodnego z jego SHA, zamiast upraszczać kontrolę. Nie był to błąd danych.
- Odczyt i scoring archiwalnych prawdopodobieństw, bez ponownego trenowania, bez reautentykacji raw source, bez ponownej weryfikacji bytes wszystkich historycznych modeli, bez odkrywania nowej prawdy o przewadze. Nie odczytano chronionego ENG TEST.

### VALID (942 identyczne cele)

| Model | Brier sum3 | LL | Accuracy (%) | ECE5 |
|---|---:|---:|---:|---:|
| M0_FIXED720_REPLAY | .5965390964 | 1.0001867441 | 52.4416136 | .06566026 |
| A (bez xG) | .5892553063 | .9900833984 | 52.7600849 | .01874945 |
| B (+xG5) | .5904948314 | .9916295331 | 52.5477707 | .01915047 |
| C (rozszerzony) | .5919125007 | .9937884676 | 52.4416136 | .01837521 |

W przypiętym archiwalnym raporcie (nie nowe bootstrapy) parowane 95% CI blokowo po ISO week A minus M0: LL -.01010335 [-.02234460,.00409367]; Brier -.00728379 [-.01486239,.00119659]. Dla B i C również oba CI obejmują zero. A najlepszy liczbowo, ale nie potwierdzono poprawy; 26 pełnych xG5 w VALID, wcześniejsze użycie w #141, historyczna rekonstrukcja nie jest oryginalnym PIT ani nowym holdoutem. Nie porównywać tych metryk bezpośrednio z inną próbą 307, 374 lub #232.

## 4. Rozstrzygnięcie i warunki nowego badania

- CatBoost, ablacja xG i konstrukcja ensemble: wykorzystać istniejące dowody/implementacje. T14 odebrany odczytowo.
- LightGBM i XGBoost: nie potwierdzono gotowego fitu. **DEFERRED**, nie FAIL i nie "wytrenowano". Nie uzasadniać kolejnego fitu wyłącznie dostępnością API. Nie uruchamiać obu równocześnie.
- Jeśli po T11 powstanie prawdziwa wspólna chronologiczna próba z dowodem cech przed cutoff i rozliczeniami, możliwy **jeden** predeklarowany LightGBM no-xG na tym samym V3-R 14-feature manifest, tych samych meczach i cutoff co M0/Elo/CatBoost. Tuning i imputacja tylko TRAIN/VALID, nowa oddzielna ocena sparowana z coverage/LL/Brier/ECE i blokami; formalne 7 tygodni nie zastępuje wymogów liczebności i niezależności. Bez uruchomienia do potwierdzenia protokołu, bez użycia ENG TEST i bez wag strojonym na starym obserwowanym holdoucie. XGBoost odłożony. T12 propozycja pozostaje odrębna, nie aktywowana. 
- Nie zmieniano modeli/konfiguracji aktywnych, pętli P0/R13, budżetu, TOP, Step17, Watchdog ani Recovery Dispatch. Żadnego workflow dispatch, żadnych nowych żądań do dostawcy sportowego. Formalne bramki bez zmian.

## 5. Następny T15 — audyt nowych źródeł cech

Sędzia, skład, absencje, odpoczynek: najpierw sprawdzić wcześniejsze implementacje i jakie wartości już są w cache (rest days występowały w #144). Szczególnie dla fauli/kartek, ale bez założenia przewagi. Zidentyfikować źródło, ID, timestamp i dostępność przed cutoff, rozróżnić brak vs zero; zweryfikować tylko rzeczywiste braki, zaktualizować listę dostępności API zgodnie z deklaracją właściciela. Odróżnić historyczny końcowy skład/sędziego od informacji faktycznie znanej przed cutoff; ewentualne pozyskanie celowe odrębne od automatycznych workflow. Wybrać max jedną cechę dla niezależnej ablacji dopiero po dowodach, bez równoległego treningu challengerów. Nie ponawiać pełnych audytów A6/A7.

## Aneks — odtworzenie kontroli

W izolowanym katalogu umieścić trzy przypięte pliki jako summary.json, full.json.gz, predictions.jsonl.gz. Uruchomiono poniższy kod ze standardowym Python 3, bez bibliotek ML ani dostawcy sportowego. Nie korzystać z chronionego katalogu ENG TEST.

```python
import gzip,json,hashlib,collections,math
from pathlib import Path
from datetime import datetime,timedelta
from statistics import fmean
s=json.loads(Path('summary.json').read_text())
raw=Path('predictions.jsonl.gz').read_bytes()
assert hashlib.sha256(raw).hexdigest()==s['independent_verification']['predictions_sha256']
report_raw=Path('full.json.gz').read_bytes()
assert hashlib.sha256(report_raw).hexdigest()==s['full_report_file_sha256']
report=json.loads(gzip.decompress(report_raw))
digest=hashlib.sha256(json.dumps({k:v for k,v in report.items() if k!='report_sha256'},sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
assert digest==report['report_sha256']==s['full_report_content_sha256']
rows=[json.loads(line) for line in gzip.decompress(raw).splitlines()]
assert len(rows)==3167
assert all(x['scope'] in {'BEL','ESP','FRA','GER','ITA','NED','POL','TUR'} for x in rows)
assert len({(x['scope'],x['fixture_id']) for x in rows})==len(rows)
groups=collections.defaultdict(list)
for row in rows: groups[row['partition']].append(row)
parts={f'fold{i+1}':x for i,x in enumerate(report['walk_forward'])}|{'validation':report['validation']}
print('ROWS', len(rows),'PARTITIONS',dict((k,len(v)) for k,v in sorted(groups.items())))
assert set(groups)==set(parts)
engines=['M0_FIXED720_REPLAY','A','B','C']; labs=('1','X','2')
checks=0; max_delta=0
def check(rows,metrics):
    global checks,max_delta
    for engine in engines:
        briers=[];losses=[];top1=[];bins=[[] for _ in range(5)]
        for row in rows:
            p=row['predictions'][engine]['p_1x2']; y=row['outcome_1x2']
            assert y in labs and set(p)==set(labs) and all(type(v) in (float,int) and math.isfinite(v) and 0<v<1 for v in p.values()) and abs(sum(p.values())-1)<1e-12
            top=max(labs,key=p.__getitem__)
            briers.append(sum((p[k]-(k==y))**2 for k in labs))
            losses.append(-math.log(p[y]));top1.append(top==y)
            bins[min(4,int(p[top]*5))].append((p[top],top==y))
        got={'n':len(rows),'brier_multiclass_sum3':fmean(briers),'log_loss':fmean(losses),'top1_accuracy':fmean(top1),'top1_ece_5_bins':sum(len(b)/len(rows)*abs(fmean(x[0] for x in b)-fmean(x[1] for x in b)) for b in bins if b)}
        for k,v in got.items():
            d=abs(v-metrics[engine][k]);max_delta=max(max_delta,d)
            assert d<=1e-12,(engine,k,d)
            checks+=1
        if metrics is report['validation']['metrics']: print('VALIDATION',engine,json.dumps(got))
for k,part in parts.items():
    rs=groups[k]; assert len(rs)==part['eval_n']
    assert datetime.fromisoformat(part['train_last_kickoff'].replace('Z','+00:00'))+timedelta(hours=3)<=datetime.fromisoformat(part['eval_first_cutoff'].replace('Z','+00:00'))
    assert set(x['scope'] for x in rs)==set(part['per_league'])
    check(rs,part['metrics'])
    for league,m in part['per_league'].items():check([r for r in rs if r['scope']==league],m)
pooled=[r for r in rows if r['partition']!='validation']
check(pooled,report['walk_forward_aggregate']['metrics'])
assert all(report['validation']['metrics'][e][k]==v for e,m in s['validation']['metrics'].items() for k,v in m.items())
print('METRIC_AND_N_CHECKS',checks,'MAX_DELTA',max_delta)
print('NO_FIT NO_PROVIDER_CALLS NO_ENG_TEST')
print('VALIDATION_VS_M0_CI',json.dumps(s['validation']['paired_vs_m0']))
```
