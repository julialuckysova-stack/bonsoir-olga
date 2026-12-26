#!/usr/bin/env python3
"""Incremental, non-commercial TMDB metadata enrichment. No secrets in output."""
import argparse, base64, concurrent.futures, datetime as dt, json, os, re, threading, time, unicodedata
import urllib.parse as U, urllib.request as R, urllib.error as E
import enrich_catalogue as base

ROOT=base.ROOT
TOKEN=os.environ.get('TMDB_READ_TOKEN','').strip()
STOP=threading.Event()
LOCK=threading.Lock()
NEXT=0.0
DEADLINE=0.0
API='https://api.themoviedb.org/3'
WEB='https://www.themoviedb.org'
LOGO='PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHhtbG5zOnhsaW5rPSJodHRwOi8vd3d3LnczLm9yZy8xOTk5L3hsaW5rIiB2aWV3Qm94PSIwIDAgMjczLjQyIDM1LjUyIj48ZGVmcz48c3R5bGU+LmNscy0xe2ZpbGw6dXJsKCNsaW5lYXItZ3JhZGllbnQpO308L3N0eWxlPjxsaW5lYXJHcmFkaWVudCBpZD0ibGluZWFyLWdyYWRpZW50IiB5MT0iMTcuNzYiIHgyPSIyNzMuNDIiIHkyPSIxNy43NiIgZ3JhZGllbnRVbml0cz0idXNlclNwYWNlT25Vc2UiPjxzdG9wIG9mZnNldD0iMCIgc3RvcC1jb2xvcj0iIzkwY2VhMSIvPjxzdG9wIG9mZnNldD0iMC41NiIgc3RvcC1jb2xvcj0iIzNjYmVjOSIvPjxzdG9wIG9mZnNldD0iMSIgc3RvcC1jb2xvcj0iIzAwYjNlNSIvPjwvbGluZWFyR3JhZGllbnQ+PC9kZWZzPjx0aXRsZT5Bc3NldCAzPC90aXRsZT48ZyBpZD0iTGF5ZXJfMiIgZGF0YS1uYW1lPSJMYXllciAyIj48ZyBpZD0iTGF5ZXJfMS0yIiBkYXRhLW5hbWU9IkxheWVyIDEiPjxwYXRoIGNsYXNzPSJjbHMtMSIgZD0iTTE5MS44NSwzNS4zN2g2My45QTE3LjY3LDE3LjY3LDAsMCwwLDI3My40MiwxNy43aDBBMTcuNjcsMTcuNjcsMCwwLDAsMjU1Ljc1LDBoLTYzLjlBMTcuNjcsMTcuNjcsMCwwLDAsMTc0LjE4LDE3LjdoMEExNy42NywxNy42NywwLDAsMCwxOTEuODUsMzUuMzdaTTEwLjEsMzUuNDJoNy44VjYuOTJIMjhWMEgwdjYuOUgxMC4xWm0yOC4xLDBINDZWOC4yNWguMUw1NS4wNSwzNS40aDZMNzAuMyw4LjI1aC4xVjM1LjRoNy44VjBINjYuNDVsLTguMiwyMy4xaC0uMUw1MCwwSDM4LjJaTTg5LjE0LjEyaDExLjdhMzMuNTYsMzMuNTYsMCwwLDEsOC4wOCwxLDE4LjUyLDE4LjUyLDAsMCwxLDYuNjcsMy4wOCwxNS4wOSwxNS4wOSwwLDAsMSw0LjUzLDUuNTIsMTguNSwxOC41LDAsMCwxLDEuNjcsOC4yNSwxNi45MSwxNi45MSwwLDAsMS0xLjYyLDcuNTgsMTYuMywxNi4zLDAsMCwxLTQuMzgsNS41LDE5LjI0LDE5LjI0LDAsMCwxLTYuMzUsMy4zNywyNC41MywyNC41MywwLDAsMS03LjU1LDEuMTVIODkuMTRabTcuOCwyOC4yaDRhMjEuNjYsMjEuNjYsMCwwLDAsNS0uNTVBMTAuNTgsMTAuNTgsMCwwLDAsMTEwLDI2YTguNzMsOC43MywwLDAsMCwyLjY4LTMuMzUsMTEuOSwxMS45LDAsMCwwLDEtNS4wOCw5Ljg3LDkuODcsMCwwLDAtMS00LjUyLDkuMTcsOS4xNywwLDAsMC0yLjYzLTMuMThBMTEuNjEsMTEuNjEsMCwwLDAsMTA2LjIyLDhhMTcuMDYsMTcuMDYsMCwwLDAtNC42OC0uNjNoLTQuNlpNMTMzLjA5LjEyaDEzLjJhMzIuODcsMzIuODcsMCwwLDEsNC42My4zMywxMi42NiwxMi42NiwwLDAsMSw0LjE3LDEuMyw3Ljk0LDcuOTQsMCwwLDEsMywyLjcyLDguMzQsOC4zNCwwLDAsMSwxLjE1LDQuNjUsNy40OCw3LjQ4LDAsMCwxLTEuNjcsNSw5LjEzLDkuMTMsMCwwLDEtNC40MywyLjgyVjE3YTEwLjI4LDEwLjI4LDAsMCwxLDMuMTgsMSw4LjUxLDguNTEsMCwwLDEsMi40NSwxLjg1LDcuNzksNy43OSwwLDAsMSwxLjU3LDIuNjIsOS4xNiw5LjE2LDAsMCwxLC41NSwzLjIsOC41Miw4LjUyLDAsMCwxLTEuMiw0LjY4LDkuMzIsOS4zMiwwLDAsMS0zLjEsM0ExMy4zOCwxMy4zOCwwLDAsMSwxNTIuMzIsMzVhMjIuNSwyMi41LDAsMCwxLTQuNzMuNWgtMTQuNVptNy44LDE0LjE1aDUuNjVhNy42NSw3LjY1LDAsMCwwLDEuNzgtLjIsNC43OCw0Ljc4LDAsMCwwLDEuNTctLjY1LDMuNDMsMy40MywwLDAsMCwxLjEzLTEuMiwzLjYzLDMuNjMsMCwwLDAsLjQyLTEuOEEzLjMsMy4zLDAsMCwwLDE1MSw4LjZhMy40MiwzLjQyLDAsMCwwLTEuMjMtMS4xM0E2LjA3LDYuMDcsMCwwLDAsMTQ4LDYuOWE5LjksOS45LDAsMCwwLTEuODUtLjE4aC01LjNabTAsMTQuNjVoN2E4LjI3LDguMjcsMCwwLDAsMS44My0uMiw0LjY3LDQuNjcsMCwwLDAsMS42Ny0uNywzLjkzLDMuOTMsMCwwLDAsMS4yMy0xLjMsMy44LDMuOCwwLDAsMCwuNDctMS45NSwzLjE2LDMuMTYsMCwwLDAtLjYyLTIsNCw0LDAsMCwwLTEuNTgtMS4xOCw4LjIzLDguMjMsMCwwLDAtMi0uNTUsMTUuMTIsMTUuMTIsMCwwLDAtMi4wNS0uMTVoLTUuOVoiLz48L2c+PC9nPjwvc3ZnPg=='

def api(path,params):
    global NEXT
    with LOCK:
        if STOP.is_set() or time.monotonic()>=DEADLINE: return None
        delay=max(0,NEXT-time.monotonic())
        NEXT=max(NEXT,time.monotonic())+.16
    if delay: time.sleep(delay)
    if STOP.is_set() or time.monotonic()>=DEADLINE: return None
    try:
        req=R.Request(API+path+'?'+U.urlencode(params),headers={'Authorization':'Bearer '+TOKEN,'Accept':'application/json','User-Agent':'BonsoirOlga/4.0'})
        with R.urlopen(req,timeout=min(12,max(1,DEADLINE-time.monotonic()))) as f:
            out=json.load(f)
        return out if isinstance(out,dict) and out.get('success') is not False else None
    except E.HTTPError as e:
        if e.code in (401,403,429):
            STOP.set()
            print('TMDB paused: HTTP',e.code,flush=True)
        return {} if e.code==404 else None
    except (OSError,ValueError):
        return None

def meta(r):
    return r[13] if len(r)>13 and isinstance(r[13],dict) else {}
def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKC',str(s or '')).casefold() if c.isalnum())
def fill(z,k,v):
    if v and not z.get(k): z[k]=v
def image(path,size):
    return 'https://image.tmdb.org/t/p/'+size+path if isinstance(path,str) and re.fullmatch(r'/[A-Za-z0-9._-]+',path) else ''
def ru_text(s):
    return isinstance(s,str) and bool(re.search(r'[А-Яа-яЁё]',s))
def title_candidates(r):
    return {norm(s) for s in (r[1],r[11] if len(r)>11 else '') if norm(s)}
def match(r,z):
    kind='tv' if r[6] else 'movie'
    if z.get('tmdbId') and z.get('tmdbType')==kind:
        return kind,int(z['tmdbId'])
    imdb=meta(r).get('imdb') or z.get('imdb') or ''
    if re.fullmatch(r'tt\d+',imdb):
        obj=api('/find/'+imdb,{'external_source':'imdb_id','language':'ru-RU'})
        if obj is None:return None
        hits=[x for x in obj.get(kind+'_results',[]) if x.get('id')]
    else:
        year=str(r[2])
        if not re.fullmatch(r'\d{4}',year):return (kind,0)
        query=(r[11] if len(r)>11 and r[11] else r[1])
        obj=api('/search/'+kind,{'query':query,'language':'ru-RU','include_adult':'false','first_air_date_year' if kind=='tv' else 'year':year})
        if obj is None:return None
        if obj.get('total_pages',1)>1:return (kind,0)
        valid=title_candidates(r)
        hits=[x for x in obj.get('results',[]) if x.get('id') and str(x.get('first_air_date' if kind=='tv' else 'release_date',''))[:4]==year and valid.intersection({norm(x.get('name' if kind=='tv' else 'title')),norm(x.get('original_name' if kind=='tv' else 'original_title'))})]
    ids={int(x['id']) for x in hits}
    return (kind,next(iter(ids)) if len(ids)==1 else 0)

CAST_VERSION=2
def ranked_cast(kind,info):
    """Movie billing order; TV series-wide appearances, with season-level fallback."""
    regular=(info.get('credits') or {}).get('cast',[])
    aggregate=(info.get('aggregate_credits') or {}).get('cast',[]) if kind=='tv' else []
    def integer(v,default=0):
        return v if isinstance(v,int) else default
    if aggregate:
        people=sorted(aggregate,key=lambda v:(-integer(v.get('total_episode_count')),integer(v.get('order'),99999)))
        people+=sorted(regular,key=lambda v:integer(v.get('order'),99999))
    else:people=sorted(regular,key=lambda v:integer(v.get('order'),99999))
    seen=set();out=[]
    for person in people:
        pid=person.get('id');name=person.get('name') or person.get('original_name')
        if not isinstance(pid,int) or pid<=0 or not name or pid in seen:continue
        seen.add(pid)
        roles=sorted(person.get('roles') or [],key=lambda r:-integer(r.get('episode_count')))
        names=list(dict.fromkeys(str(r.get('character') or '').strip() for r in roles if r.get('character')))
        role=' / '.join(names[:2]) if names else str(person.get('character') or '')
        out.append([pid,str(name),str(person.get('original_name') or name),role[:180],image(person.get('profile_path'),'w185')])
        if len(out)==16:break
    return out

def catalogue_rows(rows):
    # Include the free viewing cards that are added dynamically in the browser.
    try:payload=json.loads((ROOT/'free-watch.json').read_text())
    except (OSError,ValueError):return rows
    ids={r[0] for r in rows};out=list(rows);by={}
    def key(r):return (norm(r[1]).replace('ё','е'),str(r[2]),bool(r[6]))
    for r in rows:by.setdefault(key(r),[]).append(r)
    for source in ('rutube','vk','tvigle','rutube_foreign'):
        for entry in payload.get('sources',{}).get(source,{}).values():
            r=entry.get('row')
            if not isinstance(r,list) or len(r)<12 or not r[0] or r[0] in ids:continue
            k=key(r);existing=by.get(k,[])
            if source in ('rutube','vk'):existing=[x for x in existing if re.search(r'Россия|СССР',x[7])]
            if source=='rutube_foreign':existing=[x for x in existing if x[0]==entry.get('cardId')]
            if source=='tvigle' and r[7]:existing=[x for x in existing if not x[7] or set(r[7].split(', '))&set(x[7].split(', '))]
            if existing or (source=='tvigle' and k in by):continue
            out.append(r);ids.add(r[0]);by.setdefault(k,[]).append(r)
    for r in payload.get('archive',{}).values():
        if isinstance(r,list) and len(r)>=12 and r[0] not in ids:out.append(r);ids.add(r[0])
    return out

def merge(r,z,kind,tmdb_id,info):
    if info.get('id')!=tmdb_id:return False
    source=WEB+'/'+kind+'/'+str(tmdb_id)
    z['tmdbId']=tmdb_id;z['tmdbType']=kind;z['tmdbUrl']=source
    summary=info.get('overview')
    if not (r[4] and not meta(r).get('descriptionKind')) and not z.get('summaryRu') and ru_text(summary):
        z['summaryRu']=summary.strip();z['summarySource']='TMDB'
    if not r[9] and not z.get('poster'):
        poster=image(info.get('poster_path'),'w342')
        if poster:z['poster']=poster;z['posterCredit']=source
    credits=info.get('credits') or {}
    cast=[x for x in credits.get('cast',[]) if x.get('name')]
    ranked=ranked_cast(kind,info)
    if ranked:z['tmdbCast']=ranked
    fill(z,'cast',[x[1] for x in ranked][:10])
    directors=[x['name'] for x in credits.get('crew',[]) if x.get('job')=='Director' and x.get('name')]
    fill(z,'director',list(dict.fromkeys(directors))[:6])
    if kind=='tv':fill(z,'creators',list(dict.fromkeys(x['name'] for x in info.get('created_by',[]) if x.get('name')))[:6])
    if not z.get('runtime'):
        values=([info.get('runtime')] if kind=='movie' else (info.get('episode_run_time') or [(info.get('last_episode_to_air') or {}).get('runtime')]))
        times=[x for x in values if isinstance(x,int) and 1<=x<=600]
        if times:z['runtime']=times[0];z['runtimeSource']='TMDB'
    if info.get('vote_count',0)>0 and 0<info.get('vote_average',0)<=10:
        z['tmdbRating']=round(info['vote_average'],1)
    photos=z.get('castPhotos',{}).copy()
    existing=set(z.get('cast',[]))|set(z.get('mazeCast',[]))
    for person in cast[:12]:
        name=person['name'];pic=image(person.get('profile_path'),'w185')
        if name in existing and pic and person.get('id') and name not in photos:
            photos[name]=[pic,WEB+'/person/'+str(person['id'])]
    if photos:z['castPhotos']=photos
    return True

def task(r,z,today):
    matched=match(r,z)
    if matched is None:return None
    kind,tmdb_id=matched
    if tmdb_id:
        info=api('/'+kind+'/'+str(tmdb_id),{'language':'ru-RU','append_to_response':'credits,aggregate_credits' if kind=='tv' else 'credits'})
        if info is None:return None
        if not merge(r,z,kind,tmdb_id,info):
            if info:return None
    z['tmdbChecked']=today
    z['tmdbCastChecked']=today
    z['tmdbCastVersion']=CAST_VERSION
    return r[0],z

def update_ui():
    p=ROOT/'index.html';s=p.read_text()
    if 'data-tmdb-attribution' in s:
        update_cast_ui();return
    replacements=[
      ("if(d.wikiEn)links.push(link('Wikipedia (EN)',d.wikiEn));","if(d.wikiEn)links.push(link('Wikipedia (EN)',d.wikiEn));if(d.tmdbUrl)links.push(link('TMDB',d.tmdbUrl));"),
      ("?'Описание: Википедия · CC BY-SA':'Источники сведений'","?'Описание: '+(d.summarySource||'Википедия · CC BY-SA'):'Источники сведений'"),
      ("+(d.summaryRu?'<small>'+link('Лицензия CC BY-SA'","+(d.summaryRu&&d.summarySource!=='TMDB'?'<small>'+link('Лицензия CC BY-SA'"),
      ("x[13]?.mazeRating?'TVmaze '+x[13].mazeRating:''","x[13]?.mazeRating?'TVmaze '+x[13].mazeRating:m.tmdbRating?'TMDB '+m.tmdbRating:''"),
      ("let cast=actorNames(i);if(cast.length)info.push","if(d.creators?.length)info.push('<div><small>Создатели сериала</small><span>'+esc(d.creators.join(', '))+'</span></div>');let cast=actorNames(i);if(cast.length)info.push"),
      ("+' · '+link('CC BY-SA','https://creativecommons.org/licenses/by-sa/4.0/','link')+'</footer>","+' · '+link('CC BY-SA','https://creativecommons.org/licenses/by-sa/4.0/','link')+'<div data-tmdb-attribution style=\"margin-top:12px\"><a href=\"https://www.themoviedb.org\" target=\"_blank\" rel=\"noopener noreferrer\"><img alt=\"TMDB\" width=\"76\" height=\"10\" src=\"data:image/svg+xml;base64,"+LOGO+"\"></a><br>This product uses the TMDB API but is not endorsed or certified by TMDB.</div></footer>")
    ]
    for old,new in replacements:
        if s.count(old)!=1:raise RuntimeError('Site attribution patch needs review')
        s=s.replace(old,new,1)
    tmp=p.with_suffix('.tmp');tmp.write_text(s);tmp.replace(p)
    update_cast_ui()

ACTOR_JS="let castAliasCache=null;\nfunction castNameKey(n){return searchKey(n)||String(n||'').normalize('NFKC').toLowerCase().trim()}\nfunction castAliasIndex(){if(castAliasCache)return castAliasCache;let idx=new Map();for(let z of Object.values(window.OLGA_DETAILS||{})){for(let a of z.tmdbCast||[]){for(let n of [a[1],a[2]]){let k=castNameKey(n);if(!k)continue;let id='tmdb:'+a[0];if(!idx.has(k))idx.set(k,id);else if(idx.get(k)!==id)idx.set(k,null)}}}return castAliasCache=idx}\nfunction actorKey(n){let k=castNameKey(n);return castAliasIndex().get(k)||k}\nfunction actorNames(i){let d=extraInfo(i);let names=d.tmdbCast?.length?d.tmdbCast.map(a=>a[1]):[...(leadCast[data[i][0]]||[]),...(d.cast||[]),...(d.mazeCast||[])];let seen=new Set();return names.filter(n=>{let k=actorKey(n);if(!k||seen.has(k))return false;seen.add(k);return true}).slice(0,16)}\nfunction actorFavourite(n){let key=actorKey(n);return Object.keys(actorFav).some(k=>k===key||actorKey(actorFav[k])===key)}\nfunction normalizeActorFav(values){let out={};for(let n of Object.values(values||{})){if(typeof n==='string'&&n){let k=actorKey(n);if(k&&!out[k])out[k]=n}}return out}"
CAST_JS='function castRoleList(d,names){if(!d.tmdbCast?.length)return esc(names.join(\', \'));return d.tmdbCast.map(a=>\'<span class="cast-role-line">\'+esc(a[1])+(a[3]?\'<small> — \'+esc(a[3])+\'</small>\':\'\')+\'</span>\').join(\'\')}\nfunction castPortraits(d,names){let photos=d.castPhotos||{};let ranked=d.tmdbCast||[];let four=names.slice(0,4).map(n=>{let a=ranked.find(a=>a[1]===n),p=a?.[4]?[a[4],\'https://www.themoviedb.org/person/\'+a[0]]:photos[n];return p?\'<a href="\'+esc(p[1])+\'" target="_blank" rel="noopener noreferrer" title="Источник фото"><img loading="lazy" alt="\'+esc(n)+\'" src="\'+esc(p[0])+\'" onerror="this.remove()"><small>\'+esc(n)+\'</small></a>\':\'<div><small>\'+esc(n)+\'</small></div>\'});return four.some(x=>x.startsWith(\'<a \'))?\'<div class="cast-portraits">\'+four.join(\'\')+\'</div>\':\'\'}'
def update_cast_ui():
    p=ROOT/'index.html';s=p.read_text()
    if 'castAliasCache=null' in s:return
    def line_replace(start,new):
        nonlocal s
        a=s.index(start);b=s.index('\n',a);s=s[:a]+new+s[b:]
    def replace(old,new):
        nonlocal s
        if s.count(old)!=1:raise RuntimeError('Cast interface patch needs review: '+old[:70])
        s=s.replace(old,new,1)
    line_replace('function actorNames(',ACTOR_JS)
    # The old actorKey is replaced as part of ACTOR_JS.
    replace('\nfunction actorKey(n){return searchKey(n)}','')
    line_replace('function castPortraits(',CAST_JS)
    replace("'+esc(cast.join(', '))+'","'+castRoleList(d,cast)+'")
    replace("let actors=[...(leadCast[x[0]]||[]),...(d.cast||[]),...(d.mazeCast||[])];","let actors=[...(leadCast[x[0]]||[]),...(d.cast||[]),...(d.mazeCast||[]),...(d.tmdbCast||[]).flatMap(a=>[a[1],a[2]])];")
    replace("actors:new Set(actors.map(searchKey))","actors:new Set(actors.map(actorKey))")
    # Keep stored older name keys valid on import and normalize after merge.
    replace("k===actorKey(v)&&v.length<=160","(k===actorKey(v)||k===searchKey(v)||/^tmdb:[0-9]+$/.test(k))&&v.length<=160")
    replace("actorFav={...actorFav,...x.actorFav};","actorFav=normalizeActorFav({...actorFav,...x.actorFav});")
    replace("if(actorFav[key])delete actorFav[key];else actorFav[key]=name;","actorFav=normalizeActorFav(actorFav);if(actorFav[key])delete actorFav[key];else actorFav[key]=name;")
    replace("function actorLibrary(){let a=Object.values(actorFav);","function actorLibrary(){let a=Object.values(normalizeActorFav(actorFav));")
    s=s.replace("actorFav[actorKey(n)]","actorFavourite(n)")
    replace("for(let k of Object.keys(actorFav))add(a,k,9);","for(let k of Object.keys(normalizeActorFav(actorFav)))add(a,k,9);")
    replace(".cast-portraits a,.cast-portraits>div{color:",".cast-role-line{display:block;overflow-wrap:anywhere}.cast-role-line small{font-size:.86em;color:#d8b2a1}.film-facts>div{grid-template-columns:88px minmax(0,1fr)}.cast-portraits a,.cast-portraits>div{min-width:0;display:flex;flex-direction:column;align-items:center;overflow-wrap:anywhere;color:")
    tmp=p.with_suffix('.tmp');tmp.write_text(s);tmp.replace(p)

def main():
    global DEADLINE
    parser=argparse.ArgumentParser()
    parser.add_argument('--seconds',type=int,default=420)
    parser.add_argument('--limit',type=int,default=650)
    args=parser.parse_args()
    if not TOKEN:
        print('TMDB_READ_TOKEN is not configured; no changes.');return
    DEADLINE=time.monotonic()+args.seconds
    # Auth preflight avoids thousands of wasted checks.
    if not api('/configuration',{}):
        print('TMDB authentication or service unavailable; retaining previous catalogue.');return
    rows,d=base.read();rows=catalogue_rows(rows);today=dt.date.today().isoformat()
    cutoff=(dt.date.today()-dt.timedelta(days=90)).isoformat()
    try:priority=base.free_catalogue_rows(rows)
    except Exception:priority=set()
    def missing(r,z):
        return sum((not (r[4] and not meta(r).get('descriptionKind') or z.get('summaryRu')),not (r[9] or z.get('poster')),not (z.get('cast') or z.get('mazeCast')),not z.get('runtime')))
    candidates=[r for r in {r[0]:r for r in rows}.values() if d.get(r[0],{}).get('tmdbCastVersion')!=CAST_VERSION or d.get(r[0],{}).get('tmdbCastChecked','')<=cutoff]
    # One-time priority for reported card, followed by existing free/known cards.
    candidates.sort(key=lambda r:(r[0]!='m762227',r[0] not in priority,not bool(d.get(r[0],{}).get('tmdbId')),not bool(d.get(r[0],{}).get('cast')),bool(re.search(r'Россия|СССР',r[7])),not bool(meta(r).get('imdb')),-missing(r,d.get(r[0],{})),-int(r[2]) if str(r[2]).isdigit() else 0))
    processed=matched=ranked_count=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for i in range(0,min(args.limit,len(candidates)),24):
            if STOP.is_set() or time.monotonic()>=DEADLINE:break
            batch=candidates[i:min(i+24,args.limit)]
            for result in pool.map(lambda r:task(r,d.get(r[0],{}).copy(),today),batch):
                if result is None:continue
                key,z=result;d[key]=z;processed+=1;matched+=bool(z.get('tmdbId'));ranked_count+=bool(z.get('tmdbCast'))
    if processed:
        if matched or any(z.get('tmdbId') for z in d.values()):update_ui()
        base.write(d)
    print(f'TMDB: checked {processed}, matched {matched}; ordered cast {ranked_count}; pending {len(candidates)-processed}',flush=True)

if __name__=='__main__':main()
