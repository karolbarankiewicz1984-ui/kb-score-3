# T04 — rzeczywisty odbiór A7 i następne porównanie ID, 23.12.2026

**A7_AGGREGATE_READ_ONLY_PASS — właściciel, zrzut UserLAnd 11:13 CET. T04 nadal otwarty: WAITING_EXACT_LOCAL_DELTA.** Poprzedni [raport T04](KB3_T04_A7_DELTA_AUDYT_2026-12-23.md) utrwala stan przed odczytem; niniejszy dokument aktualizuje jego UNKNOWN dla liczebności. Właściciel uruchomił przypięte polecenie z commit db804e1a4af1bb48d185f056ec87ef39b88cafef, blob 3550963f28d76474d4cb42acf230d07f81bca6a7. Marker T04_A7_AGGREGATE_READ_ONLY_PASS. Sprawdzone liczniki, SHA pliku A7, powiązanie report/cohort receipt, flags; nie ponowiono fitu.

| Liga | TRAIN | VALID | EVAL | A7 | Obserwacje 16.12 | Różnica liczników |
|---|---:|---:|---:|---:|---:|---:|
| BEL | 483 | 120 | 133 | 736 | 744 | +8 |
| ESP | 858 | 160 | 159 | 1177 | 1188 | +11 |
| FRA | 696 | 131 | 125 | 952 | 962 | +10 |
| GER | 683 | 144 | 128 | 955 | 965 | +10 |
| ITA | 785 | 185 | 148 | 1118 | 1139 | +21 |
| NED | 706 | 136 | 125 | 967 | 972 | +5 |
| POL | 112 | 94 | 163 | 369 | 374 | +5 |
| TUR | 810 | 126 | 119 | 1055 | 1060 | +5 |
| Razem 8 lig | 5133 | 1096 | 1100 | 7329 | 7404 | +75 |

UCL 284 poza A7; sumy 7688-284=7404. +75 jest różnicą liczników, nie dowodem 75 nowych meczów. Nie mieszać odrębnych źródeł POL ani ENG. NED +5 i TUR +5 nie stanowią jeszcze listy brakujących ID. 

## Następny odczyt tylko lokalny

Wykorzystać istniejący prywatny plik `~/KB3/private/laliga-counts-source-v1.sqlite`, odnotowany przy preflight #233 w rejestrze 18.12. To pełny historyczny snapshot (7688 obserwacji w raporcie xG5; raw SHA 57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d, m.in. [STEP17_XG5_ABLATION_50407258813_1](../data/audits/step17_xg5_ablation/STEP17_XG5_ABLATION_50407258813_1.json)). Nie utożsamiać raw SHA po zapisie cache z SHA sprzed cache w ROLLING_AFTER_RECHECK. Skrypt wymaga dokładnego raw SHA i liczników wszystkich 8 lig z migawki 16.12. Gdy plik nie istnieje albo SHA się nie zgadza, STOP; żadnego automatycznego pobrania ani zastępowania bieżącym main.

Porównanie po (scope, match_id) oraz kickoff i home/away ID, wszystkich czterech natywnych wartościach obu stron i SHA payload. EXACT_REUSE oznacza zgodne ID, czas, drużyny, wartości i receipt; odmienny receipt przy zgodnych wartościach osobno; niespójne ID/values osobno; DB_ONLY to obserwacje spoza A7, dla których nadal brak przypiętego A6 okresu. Nie uznawać All w znormalizowanej SQLite za nowe potwierdzenie FirstHalf+SecondHalf. A7_ONLY przypisać do sezonu indeksu jeśli dostępny, inaczej UNKNOWN. NED/TUR: tylko istniejący split A7, cel i poprzednicy z EXACT_REUSE, rzeczywiste ostatnie 5/10/15 zakończonych indeksowanych meczów obu drużyn, bez pomijania brakujących, nie są to certyfikowane przedmeczowe features. Wynik to liczebność strukturalna RETRO, nie metryki, fit, PIT ani nowy niezależny test. T04 nie zamknięty do odbioru wyników.

Skrypt odczytuje prywatną kohortę przypiętą do istniejącego raportu, nie odczytuje klucza, nie wypisuje ID, ścieżek, wartości, parametrów lub sekretów; SQLite immutable read-only, zapytania tylko dla ośmiu jawnych scope, ENG TEST nietknięty. Brak zapisu do plików prywatnych, modeli, ksiąg, provider calls, workflow. P0/R13 dalej działają. Składnia i 2 przypadki syntetyczne PASS (różnice ID/value/receipt oraz zmieniony pin bazy); rzeczywisty wynik dopiero od właściciela.

```bash
PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
import hashlib, json, sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

SCOPES = "BEL ESP FRA GER ITA NED POL TUR".split()
PARTS = ("RETRO_TRAIN", "RETRO_VALIDATION", "RETRO_EVALUATION")
FIELDS = ("corners", "fouls", "total_shots", "ShotsOnTarget")
EXPECTED = dict(zip(SCOPES, (736,1177,952,955,1118,967,369,1055)))
OBS = dict(zip(SCOPES, (744,1188,962,965,1139,972,374,1060)))
DB_SHA = "57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d"

def need(ok, msg):
    if not ok:
        raise SystemExit("T04_STOP_" + msg)

def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024*1024), b""):
            h.update(b)
    return h.hexdigest()

def clock(x):
    d = datetime.fromisoformat(x.replace("Z","+00:00"))
    need(d.tzinfo is not None, "NAIVE_CLOCK")
    return d

def identity(ko,home,away):
    return clock(ko),home,away

def four(items):
    result = {}
    for field in FIELDS:
        vals = [i for i in items if i["key"] == field]
        for side in ("home","away"):
            nums = set()
            for item in vals:
                try:
                    v = Decimal(str(item[side]))
                    if not v.is_finite() or v < 0 or v != v.to_integral_value():
                        return None
                    nums.add(int(v))
                except (InvalidOperation, ValueError, TypeError):
                    return None
            if len(nums) != 1:
                return None
            result[field,side] = nums.pop()
    return result

def main():
    private = Path.home() / "KB3/private"
    cfg = json.loads((private/"A89_P0_CONFIG.json").read_bytes())
    raw = Path(cfg["a7_report"]).expanduser().read_bytes()
    need(hashlib.sha256(raw).hexdigest() ==
         "b196948ba89841802b017cb1700aadded53c63797144f242e6f9b047b115760a", "A7_PIN")
    a = json.loads(raw)
    c = json.loads(Path(cfg["private_cohort"]).expanduser().read_bytes())
    rc = json.loads(Path(cfg["cohort_report"]).expanduser().read_bytes())
    canonical = json.dumps(c,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
    need(c["schema"]=="kb3-private-p2-host-bound-candidate-v1" and
         a["cohort_sha256"]==rc["private_cohort_canonical_sha256"]==
         hashlib.sha256(canonical).hexdigest(), "COHORT_PIN")
    need(set(c["split"])==set(PARTS) and
         [len(c["split"][p]) for p in PARTS]==[5133,1096,1100], "SPLIT")
    a7={}
    for p in PARTS:
        for r in c["split"][p]:
            k=(r["scope"],r["match_id"])
            need(k[0] in SCOPES and k not in a7, "A7_IDENTITY")
            a7[k]=(p,r)
    need(Counter(k[0] for k in a7)==EXPECTED, "A7_SCOPE_COUNTS")
    path=private/"laliga-counts-source-v1.sqlite"
    need(path.is_file(), "PINNED_DB_NOT_LOCAL")
    need(sha(path)==DB_SHA, "HISTORY_DB_PIN")
    # Verified standalone snapshot, read only. Explicit league allowlist excludes ENG.
    marks=",".join("?" for _ in SCOPES)
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        fixtures={}
        for s,season,m,ko,h,w in db.execute(
            "SELECT scope,season,match_id,kickoff_utc,home_team_id,away_team_id FROM finished_fixture_index WHERE scope IN ("+marks+")",SCOPES):
            fixtures[s,m]=(season,identity(ko,h,w))
        ob={}
        for s,season,m,ko,h,w,payload,items in db.execute(
            "SELECT scope,season,match_id,kickoff_utc,home_team_id,away_team_id,stats_payload_sha256,stat_items_json FROM observations WHERE scope IN ("+marks+")",SCOPES):
            ob[s,m]=(season,identity(ko,h,w),payload,four(json.loads(items)))
    need(Counter(k[0] for k in ob)==OBS, "HISTORY_SCOPE_COUNTS")
    need(all(k in fixtures and fixtures[k]==v[:2] for k,v in ob.items()), "INDEX_IDENTITY")
    counts=defaultdict(Counter)
    exceptions=defaultdict(Counter)
    roles=defaultdict(Counter)
    strong=set()
    for k in a7.keys()|ob.keys():
        s=k[0]
        season=fixtures.get(k,("UNKNOWN",None))[0]
        cnt=counts[s]
        ex=exceptions[s,season]
        if k not in ob:
            cnt["A7_ONLY"]+=1; ex["A7_ONLY"]+=1
            roles[s,a7[k][0]]["A7_ONLY"]+=1
            continue
        if k not in a7:
            cnt["DB_ONLY"]+=1; ex["DB_ONLY"]+=1
            if ob[k][3] is None:
                cnt["DB_ONLY_INCOMPLETE"]+=1
            continue
        cnt["COMMON_ID"]+=1
        role,r=a7[k]
        roles[s,role]["COMMON"]+=1
        if ob[k][1]!=identity(r["kickoff_utc"],r["home_id"],r["away_id"]):
            cnt["IDENTITY_CONFLICT"]+=1; ex["IDENTITY_CONFLICT"]+=1
            continue
        expected={(f,side):r["values"][f][side] for f in FIELDS for side in ("home","away")}
        if ob[k][3]!=expected:
            cnt["VALUE_CONFLICT"]+=1; ex["VALUE_CONFLICT"]+=1
        elif ob[k][2]!=r["payload_sha256"]:
            cnt["RECEIPT_DIFFERENT"]+=1; ex["RECEIPT_DIFFERENT"]+=1
        else:
            cnt["EXACT_REUSE"]+=1
            strong.add(k)
    need(sha(path)==DB_SHA,"HISTORY_DB_CHANGED")
    print("SCOPE COMMON A7_ONLY DB_ONLY EXACT_REUSE ID_CONFLICT VALUE_CONFLICT RECEIPT_DIFF DB_ONLY_INCOMPLETE")
    keys="COMMON_ID A7_ONLY DB_ONLY EXACT_REUSE IDENTITY_CONFLICT VALUE_CONFLICT RECEIPT_DIFFERENT DB_ONLY_INCOMPLETE".split()
    for s in SCOPES:
        print(s,*(counts[s][k] for k in keys))
    print("TOTAL",*(sum(counts[s][k] for s in SCOPES) for k in keys))
    print("SEASON_EXCEPTIONS SCOPE SEASON A7_ONLY DB_ONLY ID_CONFLICT VALUE_CONFLICT RECEIPT_DIFF")
    ek="A7_ONLY DB_ONLY IDENTITY_CONFLICT VALUE_CONFLICT RECEIPT_DIFFERENT".split()
    for (s,season),v in sorted(exceptions.items()):
        if any(v.values()):
            print(s,season,*(v[k] for k in ek))
    print("A7_ONLY_BY_SPLIT SCOPE TRAIN VALID EVAL")
    for s in SCOPES:
        print(s,*(roles[s,p]["A7_ONLY"] for p in PARTS))
    # Structural retrospective availability only; no prediction or feature values.
    # Both teams must have actual last N indexed matches strictly earlier than target,
    # with exact A7 reuse as proof for every predecessor. Do not skip missing matches.
    histories=defaultdict(list)
    for k,(_, (ko,h,w)) in fixtures.items():
        if k[0] in ("NED","TUR"):
            for team in (h,w):
                histories[k[0],team].append((ko,k))
    for seq in histories.values():
        seq.sort()
    print("ROLLING_A7_NED_TUR SCOPE SPLIT EXACT_TARGETS BOTH_LAST5 BOTH_LAST10 BOTH_LAST15")
    for s in ("NED","TUR"):
        for p in PARTS:
            n=[0,0,0,0]
            for k,(role,r) in a7.items():
                if k[0]!=s or role!=p or k not in strong:
                    continue
                ko,h,w=fixtures[k][1]
                prior=[[v for v in histories[s,t] if v[0]<ko] for t in (h,w)]
                n[0]+=1
                for j,window in enumerate((5,10,15),1):
                    if all(len(seq)>=window and
                           len({v[0] for v in seq[-window:]})==window and
                           (len(seq)==window or seq[-window-1][0]!=seq[-window][0]) and
                           all(v[1] in strong for v in seq[-window:]) for seq in prior):
                        n[j]+=1
            print(s,p,*n)
    print("T04_DELTA_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION")

try:
    main()
except (OSError, sqlite3.Error, KeyError, TypeError, ValueError, AttributeError):
    raise SystemExit("T04_STOP_LOCAL_INPUT_UNAVAILABLE_OR_INVALID") from None
PY
```

Oczekiwany marker `T04_DELTA_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION`. PASS oznacza wykonany odczyt, nie brak konfliktów. Po odbiorze zapisać tylko agregaty; wyjątki rozstrzygnąć wg dowodu okresu/clock, bez powtarzania bazowego A7, następnie T10/T11 lub dokumentacyjna blokada. Formalne 15/29 bez zmian.
