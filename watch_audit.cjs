const fs=require('fs'),vm=require('vm');
const el={innerHTML:'',style:{setProperty(){}},dataset:{},classList:{add(){},remove(){}},addEventListener(){},remove(){},querySelector(){return this},querySelectorAll(){return []}};
const c={console,document:{querySelector(){return el},getElementById(){return el},querySelectorAll(){return []},documentElement:el,addEventListener(){}},window:{addEventListener(){}},localStorage:{getItem(){return null},setItem(){},removeItem(){}},location:{hash:''},history:{replaceState(){}},scrollTo(){},requestAnimationFrame:f=>f(),fetch:async()=>({ok:false}),alert(){},confirm(){return false},prompt(){},setTimeout(){return 1},clearTimeout(){},Date,URL,Blob};
vm.createContext(c);
for(const f of ['catalogue-extra.js','catalogue-details.js'])vm.runInContext(fs.readFileSync(f,'utf8'),c);
let s=fs.readFileSync('index.html','utf8').match(/<script>([\s\S]*?)<\/script>/)[1];s=s.slice(0,s.lastIndexOf('snapshotLocal();render();loadFreeSources();'));vm.runInContext(s,c);c.payload=JSON.parse(fs.readFileSync('free-watch.json','utf8'));
const metrics=JSON.parse(vm.runInContext(`ingestFreeSources(payload);
let counts={total:0,movies:0,series:0,foreign:0,direct:0,directMovies:0,directSeries:0,foreignDirect:0,free:0,freeMovies:0,freeSeries:0,foreignFree:0,foreignIncludingCoproductions:0,cardLinks:0,freeCardLinks:0};
let urls=new Set(),freeUrls=new Set(),providers={},metadata={russianDescription:0,englishFallback:0,poster:0,cast:0,director:0,runtime:0,completeRussian:0,freeForeignWithRuntime:0,castRechecked:0,orderedCast:0,castWithRoles:0};
const urlKey=u=>u.replace(/\\/play\\/?$/,'').replace(/\\/$/,'');
for(let i of all){
 let [id,t,y,g,d,o,tv,c]=data[i],v=verifiedWatch[id], options=freeOptions(i),players=playersFor(i);
 let list=v?[['Okko',v[0],false]]:o?[['Okko','https://okko.tv/movie/'+o,false]]:[];
 list.push(...options.map(v=>[v[0],v[1],!!v[2]]),...(officialExtra[id]||[]).map(v=>[v[0],v[1],false]),...providerPages(i).map(v=>[v[0],v[1],false]),...players.map(v=>['RUTUBE','https://rutube.ru/video/'+v[1]+'/',true]));
 let m=new Map();for(let [p,u,f] of list){if(!safe(u))continue;let k=urlKey(u);if(!m.has(k)||f)m.set(k,[p,f])}
 ++counts.total;++counts[tv?'series':'movies'];if(foreign(i))++counts.foreign;let z=extraInfo(i),ru=!!filmDescription(i),en=!!(z.summaryEn||data[i][13]?.summaryEn),poster=homeHasPoster(i),cast=actorNames(i).length>0,runtime=Number(z.runtime)>0;metadata.russianDescription+=Number(ru);metadata.englishFallback+=Number(!ru&&en);metadata.poster+=Number(poster);metadata.cast+=Number(cast);metadata.director+=Number(!!z.director?.length);metadata.runtime+=Number(runtime);metadata.completeRussian+=Number(ru&&poster&&cast&&runtime);metadata.freeForeignWithRuntime+=Number(foreign(i)&&isFree(i)&&runtime);metadata.castRechecked+=Number(z.tmdbCastVersion===2);metadata.orderedCast+=Number(!!z.tmdbCast?.length);metadata.castWithRoles+=Number(!!z.tmdbCast?.some(a=>a[3]));
 if(m.size){counts.direct++;counts[tv?'directSeries':'directMovies']++;if(foreign(i))counts.foreignDirect++}
 if([...m.values()].some(v=>v[1])){counts.free++;counts[tv?'freeSeries':'freeMovies']++;if(foreign(i))counts.foreignFree++;if(foreign(i)||(players.length&&c.includes(',')))counts.foreignIncludingCoproductions++}
 counts.cardLinks+=m.size;for(let [u,[p,f]] of m){urls.add(u);let a=providers[p]??={cards:new Set(),urls:new Set(),freeCards:new Set(),freeUrls:new Set()};a.cards.add(id);a.urls.add(u);if(f){a.freeCards.add(id);a.freeUrls.add(u);freeUrls.add(u);counts.freeCardLinks++}}
}
JSON.stringify({counts,metadata,uniqueUrls:urls.size,uniqueFreeUrls:freeUrls.size,providers:Object.fromEntries(Object.entries(providers).map(([k,v])=>[k,Object.fromEntries(Object.entries(v).map(([a,b])=>[a,b.size]))])),update:payload.updated},null,2)`,c));
const payload=c.payload;let old={};try{old=JSON.parse(fs.readFileSync('watch-report.json','utf8'))}catch{};
const now=new Date(),date=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Moscow',year:'numeric',month:'2-digit',day:'2-digit'}).format(now);
const snapshot={date,counts:metrics.counts,metadata:metrics.metadata,uniqueUrls:metrics.uniqueUrls,uniqueFreeUrls:metrics.uniqueFreeUrls,providers:metrics.providers};
const history=[...(old.history||[]).filter(v=>v.date!==date),snapshot].sort((a,b)=>a.date.localeCompare(b.date)).slice(-40);
const report={generatedAt:now.toISOString(),date,sourceUpdated:payload.updated,sourceStatus:payload.status||{},...metrics,history};
fs.writeFileSync('watch-report.tmp',JSON.stringify(report,null,2)+'\n');fs.renameSync('watch-report.tmp','watch-report.json');console.log(JSON.stringify(snapshot));
