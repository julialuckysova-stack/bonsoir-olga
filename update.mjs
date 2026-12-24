async function get(url){let r=await fetch(url,{signal:AbortSignal.timeout(20000)});if(!r.ok)throw Error();return r}
function films(html){
 let out=[],date
 for(let m of html.matchAll(/EventListDateSeparator_Date"[^>]*>(\d+) (\S+) (\d{4})|href="(https:\/\/kino.mail.ru\/cinema\/movies\/[\w-]+\/)"[^>]*PosterPictureLink[^>]*>[^]*?<img[^>]*?alt="([^"]+)"/g)){
 if(m[1])date=m[3]+'-'+String(1+'января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split(' ').indexOf(m[2])).padStart(2,'0')+'-'+m[1].padStart(2,'0')
 else if(date)out.push([date,m[5].replace(/: постер$/,'').replaceAll('&amp;','&').replaceAll('&quot;','"'),m[4],'Кинотеатры РФ'])
 }return out
}
async function schedule(q){
 if(/^\d{4}-(0[1-9]|1[012])$/.test(q)){let [y,m]=q.split('-');return films(await (await get('https://kino.mail.ru/cinema/soon/'+y+'/'+Number(m)+'/')).text())}
 if(/^\d{4}-\d\d-\d\d$/.test(q))return (await (await get('https://api.tvmaze.com/schedule/web?date='+q)).json()).filter(e=>e.number===1&&e.type==='regular').map(e=>{let s=e._embedded.show;return [e.airdate,s.name+' · сезон '+e.season,s.url,'Сериал · '+(s.webChannel?.name||'онлайн')]})
 return []
}
import fs from 'node:fs'
fs.mkdirSync('dates',{recursive:true})
const today=new Date(Date.now()+10800000)
const keys=[0,1,2].map(n=>new Date(Date.UTC(today.getUTCFullYear(),today.getUTCMonth()+n,1)).toISOString().slice(0,7))
for(let n=0;n<8;n++)keys.push(new Date(+today+n*86400000).toISOString().slice(0,10))
for(let k of (process.env.TVMAZE_FIXTURE?[]:keys))try{let v=await schedule(k);if(v.length||k.length===10)fs.writeFileSync('./'+k+'.json',JSON.stringify(v))}catch{console.warn('Missing',k)}

// TVmaze public data (CC BY-SA). Store compact, dated snapshots on GitHub Pages.
// Keep old snapshot if the service fails, rather than silently presenting empty data.
const snapshotPath='./tv-calendar.json';
const dateAt=n=>new Date(+today+n*86400000).toISOString().slice(0,10);
async function tvFetch(url){let r=await fetch(url,{signal:AbortSignal.timeout(45000),headers:{'User-Agent':'Bonsoir-Olga public TV calendar'}});if(!r.ok)throw Error('TVmaze HTTP '+r.status);return r.json()}
function compactSchedule(full,previous,recent=[]){
 if(!Array.isArray(full)||!full.length||!full.some(e=>e._embedded?.show?.id))throw Error('Full TVmaze schedule unavailable');
 let shows={},episodes=new Map(),start=dateAt(-14),end=dateAt(90),now=dateAt(0);
 function add(ep){let s=ep._embedded?.show||ep.show;if(!s?.id||!ep.airdate||ep.airdate<start||ep.airdate>end||!Number.isInteger(ep.season)||!Number.isInteger(ep.number)||ep.number<1||ep.type!=='regular'||!['Scripted','Animation','Documentary'].includes(s.type))return;
 let id=String(s.id);shows[id]=[s.name,(s.premiered||'').slice(0,4),s.externals?.imdb||'',s.url,s.webChannel?.name||s.network?.name||'',s.status||''];
 episodes.set(String(ep.id),[ep.airdate,id,ep.season,ep.number,ep.name||'',ep.url||'',String(ep.id)]);
 }
 // Preserve last two weeks, but never retain future entries removed from source.
 for(let v of previous?.episodes||[])if(v[0]>=start&&v[0]<now&&previous.shows?.[v[1]]){shows[v[1]]=previous.shows[v[1]];episodes.set(v[6],v)}
 for(let e of recent)add(e);for(let e of full)add(e);
 return {updated:new Date().toISOString(),source:'TVmaze',license:'CC BY-SA 4.0',from:start,through:end,shows,episodes:[...episodes.values()].sort((a,b)=>a[0].localeCompare(b[0])||a[1].localeCompare(b[1])||a[2]-b[2]||a[3]-b[3])}
}
async function refreshTV(){
 try{
  let previous;try{previous=JSON.parse(fs.readFileSync(snapshotPath,'utf8'))}catch{}
  let fixture=process.env.TVMAZE_FIXTURE,full=fixture?JSON.parse(fs.readFileSync(fixture,'utf8')):await tvFetch('https://api.tvmaze.com/schedule/full'),recent=[];
  if(!fixture)for(let n of [-2,-1,0])for(let u of ['schedule/web?date='+dateAt(n),'schedule?country=US&date='+dateAt(n),'schedule?country=GB&date='+dateAt(n),'schedule?country=FR&date='+dateAt(n),'schedule?country=KR&date='+dateAt(n)]){
    try{let a=await tvFetch('https://api.tvmaze.com/'+u);if(Array.isArray(a))recent.push(...a)}catch(e){console.warn('Recent schedule unavailable',u,String(e))}
    await new Promise(r=>setTimeout(r,700));
  }
  let out=compactSchedule(full,previous,recent);fs.writeFileSync(snapshotPath+'.tmp',JSON.stringify(out));fs.renameSync(snapshotPath+'.tmp',snapshotPath);
  console.log('TV calendar:',Object.keys(out.shows).length,'shows,',out.episodes.length,'episodes');
 }catch(e){console.warn('Preserving last TV calendar:',String(e));if(!fs.existsSync(snapshotPath))throw e}
}
await refreshTV();

// Run tennis in a separate process: its graceful exit on an unavailable feed
// must never terminate this shared refresh before the awards archive runs.
const {execFileSync}=await import('node:child_process');
try {
 execFileSync(process.execPath,['tennis-sync.mjs'],{stdio:'inherit',timeout:540000});
} catch(e) { console.warn('Tennis refresh unavailable; preserving previous snapshot:',String(e)); }

// Award archive and event calendar; keep cached results if an open source is unavailable.
try {
 execFileSync('python3',['awards-sync.py'],{stdio:'inherit',timeout:240000});
} catch(e) { console.warn('Awards refresh unavailable; preserving previous archive:',String(e)); }
