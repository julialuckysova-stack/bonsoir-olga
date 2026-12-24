import fs from 'node:fs';
const path='./tennis-calendar.json',now=new Date(),msk=new Date(+now+10800000),year=msk.getUTCFullYear(),today=msk.toISOString().slice(0,10),since=new Date(+msk-62*86400000).toISOString().slice(0,10),until=new Date(+msk+21*86400000).toISOString().slice(0,10);
const fixture=process.env.TENNIS_FIXTURE;
async function get(url,asText=false){let r=await fetch(url,{signal:AbortSignal.timeout(60000),headers:{'User-Agent':'Bonsoir-Olga public tennis calendar'}});if(!r.ok)throw Error('HTTP '+r.status);return asText?r.text():r.json()}
const iso=(x)=>/^\d{4}-\d{2}-\d{2}/.test(x||'')?x.slice(0,10):'';
const key=s=>String(s||'').normalize('NFD').replace(/\p{Diacritic}/gu,'').toLowerCase().replace(/[^a-z0-9]/g,'');
const major=s=>/australian open|roland.?garros|wimbledon|^us open$/i.test(s);
function officialWTA(html,y){let out=[];for(let m of html.matchAll(/<script[^>]*type=["']application\/ld\+json["'][^>]*>(.*?)<\/script>/gis)){try{let x=JSON.parse(m[1]);for(let z of x.mainEntity?.itemListElement||[]){let e=z.item;if(e?.name&&iso(e.startDate).startsWith(String(y))&&iso(e.endDate)&&/^https:\/\/www\.wtatennis\.com\/tournaments\//.test(e['@id']))out.push({id:'wta-'+e['@id'].split('/').filter(Boolean).slice(-3).join('-')+'-'+y,name:e.name,start:iso(e.startDate),end:iso(e.endDate),tour:'WTA',major:major(e.name),source:'WTA',url:e['@id']})}}catch{}}
 if(out.length<10)throw Error('WTA tournament list incomplete');return out;
}
// Main-draw starts as published in the ATP Tour 2027 calendar. Provider period
// is retained separately and can include qualifying; the main-draw date is informational.
const atpStart2027={'970':'01-04','925':'01-11','971':'01-04','611':'01-11','154':'01-17','29':'02-01','836':'02-08','4':'02-08','299':'02-08','119':'02-15','296':'02-15','375':'02-15','25':'02-22','620':'02-22','711':'02-22','411':'03-03','713':'03-17','28':'03-29','145':'03-29','974':'03-29','42':'04-04','12':'04-12','338':'04-12','413':'04-21','414':'05-05','396':'05-16','942':'05-16','172':'05-23','49':'06-07','415':'06-07','27':'06-14','129':'06-14','637':'06-20','444':'06-21','188':'06-28','7':'07-12','22':'07-12','941':'07-12','304':'07-19','400':'07-19','424':'07-26','888':'07-26','421':'08-01','718':'08-12','363':'08-22','189':'08-29','441':'09-22','1001':'09-22','5':'09-29','959':'09-29','315':'10-06','110':'10-18','148':'10-18','708':'10-18','10':'10-25','23':'10-25','13':'11-01','440':'11-07','339':'11-14'};
function providerEvents(x,tour,tournaments,matches){if(!Array.isArray(x.events))throw Error('Invalid ESPN response');
 for(let e of x.events){let start=iso(e.calendar?.startDate||e.date),end=iso(e.calendar?.endDate||e.endDate);if(!start||!end||!e.id||!e.name)continue;
 let id=tour.toLowerCase()+'-'+e.id,main=e.id.endsWith('-2027')&&tour==='ATP'&&atpStart2027[e.id.split('-')[0]]?'2027-'+atpStart2027[e.id.split('-')[0]]:'', url=(e.links||[]).find(l=>/^https:\/\/www\.espn\.com\/tennis\/scoreboard/.test(l.href))?.href||'https://www.espn.com/tennis/scoreboard';
 tournaments.set(id,{id,name:e.name,start,end,tour,major:!!e.major||major(e.name),location:e.venue?.displayName||'',source:'ESPN',url,main});
 for(let group of e.groupings||[]){let kind=group.grouping?.slug||'';if(kind!==(tour==='ATP'?'mens-singles':'womens-singles'))continue;
 for(let c of group.competitions||[]){let d=iso(c.date),status=c.status?.type;if(!d||d<since||d>until||!status||!c.id||!Array.isArray(c.competitors)||c.competitors.length!==2)continue;
 let ps=c.competitors.slice().sort((a,b)=>(a.order||0)-(b.order||0)).map(p=>({id:String(p.id||''),name:p.athlete?.displayName||'',country:p.athlete?.flag?.alt||'',win:!!p.winner,sets:(p.linescores||[]).map(l=>typeof l.value==='number'?l.value:null)}));
 if(ps.some(p=>!p.name||/^(TBD|BYE)$/i.test(p.name)||Number(p.id)<0))continue;
 // Do not display future matches as results even if a source response is inconsistent.
 if(d>today&&status.state==='post')continue;
 matches.set(tour+'-'+c.id,{id:tour+'-'+c.id,tournament:id,name:e.name,tour,date:d,time:c.timeValid&&c.date?c.date:'',round:c.round?.displayName||'',state:status.state||'',status:status.shortDetail||status.description||'',players:ps,url});
 }}
 }}
let old={};try{old=JSON.parse(fs.readFileSync(path,'utf8'))}catch{}
let tournaments=new Map(),matches=new Map(),official=[],errors=[],success=0;
let seasons=msk.getUTCMonth()>=10?[year,year+1]:[year];
async function fetchProvider(tour,period){
 try{let x=fixture?JSON.parse(fs.readFileSync(fixture+'/'+tour.toLowerCase()+'-'+period+'.json','utf8')):await get('https://site.api.espn.com/apis/site/v2/sports/tennis/'+tour.toLowerCase()+'/scoreboard?dates='+period);providerEvents(x,tour,tournaments,matches);success++}catch(e){errors.push(tour+' '+period+': '+String(e))}
}
if(fixture){for(let tour of ['ATP','WTA'])for(let k of ['2027','202611'])await fetchProvider(tour,k)}
else {
 for(let tour of ['ATP','WTA'])for(let y of seasons)await fetchProvider(tour,y);
 // Fetch the previous month separately near a year boundary.
 if(msk.getUTCMonth()<=1){let prior=new Date(Date.UTC(year,msk.getUTCMonth()-1,1)).toISOString().slice(0,7).replace('-','');for(let tour of ['ATP','WTA'])await fetchProvider(tour,prior)}
}
for(let y of (fixture?[2027]:seasons))try{let html=fixture?fs.readFileSync(fixture+'/wta-official.html','utf8'):await get('https://www.wtatennis.com/tournaments?status=all&year='+y,true);official.push(...officialWTA(html,y))}catch(e){errors.push('WTA official '+y+': '+String(e))}
if(!success&&!official.length){console.warn('Tennis update failed: preserving snapshot',errors);if(!old.updated)throw Error('No tennis data');process.exit(0)}
// Keep last good data for any partially unavailable feed or year. Official WTA dates take priority.
for(let t of old.tournaments||[])if(t.end>=since&&!tournaments.has(t.id)&&!official.some(o=>o.id===t.id)){if(errors.length||t.source==='WTA'&&!official.some(o=>o.start.slice(0,4)===t.start.slice(0,4)))tournaments.set(t.id,t)}
for(let o of official){
 let same=[...tournaments.values()].filter(t=>t.tour==='WTA'&&t.start.slice(0,4)===o.start.slice(0,4)&&Math.abs(Date.parse(t.start)-Date.parse(o.start))<8*86400000&&(key(t.name)===key(o.name)||(/wta finals/i.test(t.name)&&/wta finals/i.test(o.name))));
 if(same.length===1){let p=same[0];tournaments.delete(p.id);o.location=p.location;o.espnId=p.id;if(/wta finals/i.test(o.name)&&/charlotte/i.test(o.name))o.location='Charlotte, USA';}
 if(/united cup/i.test(o.name))o.tour='ATP/WTA';tournaments.set(o.id,o)
}
// When official WTA season is supplied, use its calendar rather than unmatched third-party future entries.
for(let [id,t] of tournaments)if(t.tour==='WTA'&&t.source==='ESPN'&&t.start>=today&&official.some(o=>o.start.slice(0,4)===t.start.slice(0,4)))tournaments.delete(id);
// Keep historical results if partial.
for(let m of old.matches||[])if(errors.length&&m.date>=since&&m.date<=until&&!matches.has(m.id))matches.set(m.id,m);
let result={updated:new Date().toISOString(),partial:!!errors.length,sources:['ESPN','WTA'],tournaments:[...tournaments.values()].filter(t=>t.end>=since).sort((a,b)=>a.start.localeCompare(b.start)||a.tour.localeCompare(b.tour)),matches:[...matches.values()].sort((a,b)=>a.date.localeCompare(b.date)||a.time.localeCompare(b.time))};
fs.writeFileSync(path+'.tmp',JSON.stringify(result));fs.renameSync(path+'.tmp',path);console.log('Tennis:',result.tournaments.length,'tournaments,',result.matches.length,'singles matches',errors.length?'partial':'OK');
