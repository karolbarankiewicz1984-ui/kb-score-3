/* Offline DOM contract test, no browser binary required. */
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
class Element{
 constructor(tag,text,cl){this.tag=tag;this.textContent=text;this.className=cl;this.children=[];this.classList={add:()=>{}}}
 append(...c){this.children.push(...c)}
}
const ctx=vm.createContext({node:(...a)=>new Element(...a),pct:p=>String(100*p)+"%",when:x=>x,team:(_,x)=>x,leagueName:x=>x,names:{fouls:"Faule"},panel:(target,title)=>{const a=new Element("article",title);target.append(a);return a}});
const source=fs.readFileSync("ui/owner-panel/research-leaders.js","utf8");
vm.runInContext(source+`
const r={league:"ESP",fixture:"m_123456",home:"t_123456",away:"t_654321",kickoff:"2027-01-02T15:00:00Z",market:"fouls",line:"24.5",model:"poisson_last15",generated_at:"2027-01-02T10:00:00Z",host_at:"2027-01-02T10:01:00Z",freeze_sha256:"a".repeat(64),settled:false,probabilities:{p_win:.6,p_loss:.4,p_push:0}};
const one={...r,market:"1X2_90MIN",line:null,model:"CATBOOST_NO_XG",freeze_sha256:"b".repeat(64),p_1x2:{"1":.5,"X":.3,"2":.2},m0_p_1x2:{"1":.4,"X":.3,"2":.3}};
const data={schema:"kb3-owner-research-leaders-v1",research_only:true,production_approved:false,r13:[r],catboost:[one],status:{r13:"VERIFIED_LOCAL",catboost:"VERIFIED_LOCAL"}};
globalThis.result={valid:validateLeaders(data)===data,keysSame:leaderKey(r)===leaderKey({...r,kickoff:"2027-01-02T16:00:00+01:00"}),keysDifferent:leaderKey(r)!==leaderKey({...r,line:"25.5"}),sidesDifferent:leaderKey(r)!==leaderKey({...r,home:r.away,away:r.home})};
const body=node("tbody");renderLeaderRow(body,r,true);globalThis.result.row=body.children[0];
const card=node("main");standaloneLeader(card,one,true);globalThis.result.card=card;
try{validateLeaders({...data,r13:[{...r,probabilities:{p_win:.9,p_loss:.4,p_push:0}}]})}catch(e){globalThis.result.invalid=true}
try{validateLeaders({...data,r13:[r,r]})}catch(e){globalThis.result.duplicate=true}
`,ctx);
const v=ctx.result;
assert(v.valid&&v.keysSame&&v.keysDifferent&&v.sidesDifferent&&v.invalid&&v.duplicate);
assert.equal(v.row.className,"research-leader");assert.equal(v.row.children.length,4);assert.equal(v.row.children[1].textContent,"60%");assert.equal(v.row.children[3].textContent,"Bez oceny");
const html=fs.readFileSync("ui/owner-panel/native.html","utf8");
assert(html.includes("--research-red:#a4192b")&&html.includes("--research-red:#ff9aa7")&&html.includes("mode===\"leaders\"")&&html.includes("byKey.get(leaderKey(r))"));
const scripts=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];for(const s of scripts)new vm.Script(s[1]);
console.log("T16_10_DOM_CONTRACT_PASS red row, identity, side/line/time, invalid/duplicate, inline syntax");
