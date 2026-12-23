"use strict";
const leaderNames={poisson_last15:"Poisson last15",negative_binomial_last15:"Neg. bin. last15",negative_binomial_last5:"Neg. bin. last5",CATBOOST_NO_XG:"CatBoost bez xG"};
const leaderStatuses={NOT_CONFIGURED:"Nie skonfigurowano źródła",SOURCE_MISSING:"Brak lokalnego źródła",BUSY_RETRY:"Trwa cykl – następny odczyt automatyczny",UNVERIFIED:"Odrzucono niespójny dowód",NO_VERIFIED_FORECASTS:"Brak zweryfikowanych prognoz",VERIFIED_LOCAL:"Odczyt zweryfikowanych prognoz"};
const normalizedKick=x=>new Date(x).toISOString();
const leaderKey=r=>JSON.stringify([r.league,String(r.fixture),String(r.home),String(r.away),normalizedKick(r.kickoff),r.market,r.line??null]);
function validateLeaders(d){
 if(!d)return null;
 const probs=(p,keys)=>p&&Object.keys(p).length===keys.length&&keys.every(k=>typeof p[k]==="number"&&Number.isFinite(p[k])&&p[k]>=0&&p[k]<=1)&&Math.abs(keys.reduce((n,k)=>n+p[k],0)-1)<1e-8;
 if(d.schema!=="kb3-owner-research-leaders-v1"||d.research_only!==true||d.production_approved!==false||!Array.isArray(d.r13)||!Array.isArray(d.catboost)||!d.status||!["r13","catboost"].every(k=>Object.hasOwn(leaderStatuses,d.status[k])))throw Error("Badawczy dodatek odrzucony");
 const seen=new Set();
 for(const r of [...d.r13,...d.catboost]){
  if(!r||!["league","fixture","home","away","kickoff","generated_at","host_at"].every(k=>typeof r[k]==="string"&&r[k])||!Object.hasOwn(leaderNames,r.model)||!Number.isFinite(Date.parse(r.kickoff))||!Number.isFinite(Date.parse(r.host_at))||!Number.isFinite(Date.parse(r.generated_at))||Date.parse(r.generated_at)>Date.parse(r.host_at)||Date.parse(r.host_at)>=Date.parse(r.kickoff)||!(/^[a-f0-9]{64}$/).test(r.freeze_sha256))throw Error("Błędna prognoza badawcza");
  if(r.market==="1X2_90MIN"){if(r.model!=="CATBOOST_NO_XG"||!probs(r.p_1x2,["1","X","2"])||!probs(r.m0_p_1x2,["1","X","2"]))throw Error("Błędne 1X2")}
  else if(r.model==="CATBOOST_NO_XG"||typeof r.line!=="string"||typeof r.settled!=="boolean"||!probs(r.probabilities,["p_win","p_loss","p_push"])||r.probabilities.p_push!==0)throw Error("Błędne R13");
  const key=leaderKey(r);if(seen.has(key))throw Error("Powtórzona prognoza");seen.add(key);
 }
 return d;
}
function renderLeaderRow(tbody,r,settled){
 const tr=node("tr",undefined,"research-leader");
 const model=node("td",leaderNames[r.model]+" · badawczy");model.title="Lider dotychczasowych badań, niezatwierdzony";
 tr.append(model,node("td",pct(r.probabilities.p_win)),node("td",pct(r.probabilities.p_loss)));
 if(settled)tr.append(node("td","Bez oceny","ungraded"));
 tbody.append(tr);
}
function leaderCaption(item,r){
 item.append(node("p","Badawczy · host: "+when(r.host_at)+(r.market==="1X2_90MIN"?" · 90 min":" · R13, cutoff 2 h"),"research-leader-note"),node("p","Nie jest zatwierdzonym modelem. "+(r.market==="1X2_90MIN"?"Bez nowej oceny.":(r.settled?"Rozliczenie zapisane.":"Brak utrwalonego rozliczenia.")+" Metryki R13 po terminie przeglądu."),"muted"));
}
function standaloneLeader(target,r,showBase){
 const c=panel(target,team(r.league,r.home)+" – "+team(r.league,r.away));c.classList.add("match-card");
 c.append(node("p",leagueName(r.league)+" · "+when(r.kickoff),"muted"));
 const item=node("section",undefined,"market-row");c.append(item);
 const one=r.market==="1X2_90MIN";item.append(node("strong",one?"Wynik 1X2":names[r.market]+" · "+r.line.replace(".",",")));
 const table=node("table"),head=node("tr");for(const h of (one?["Model","1","X","2"]:["Model","Powyżej","Poniżej"])){const th=node("th",h);th.scope="col";head.append(th)}const thead=node("thead");thead.append(head);table.append(thead);const body=node("tbody");table.append(body);item.append(table);
 if(one){
  for(const [label,p,red] of [["M0 – Elo + Poisson",r.m0_p_1x2,false],["CatBoost bez xG · badawczy",r.p_1x2,true]]){
   if(!red&&!showBase)continue;
   const tr=node("tr",undefined,red?"research-leader":undefined);tr.append(node("td",label),...["1","X","2"].map(k=>node("td",pct(p[k]))));body.append(tr);
  }
 }else{renderLeaderRow(body,r,false);item.append(node("p","Brak pasującego zapisu A8/A9 w tym widoku.","muted"))}
 leaderCaption(item,r);
}
