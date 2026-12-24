async function get(url){let r=await fetch(url,{signal:AbortSignal.timeout(8500)});if(!r.ok)throw Error();return r}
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
const keys=[0,1].map(n=>new Date(Date.UTC(today.getUTCFullYear(),today.getUTCMonth()+n,1)).toISOString().slice(0,7))
for(let n=0;n<8;n++)keys.push(new Date(+today+n*86400000).toISOString().slice(0,10))
for(let k of keys)try{let v=await schedule(k);if(v.length||k.length===10)fs.writeFileSync('./'+k+'.json',JSON.stringify(v))}catch{console.warn('Missing',k)}
