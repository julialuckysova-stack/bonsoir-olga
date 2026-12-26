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
    fill(z,'cast',list(dict.fromkeys(x['name'] for x in cast))[:10])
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
        info=api('/'+kind+'/'+str(tmdb_id),{'language':'ru-RU','append_to_response':'credits'})
        if info is None:return None
        if not merge(r,z,kind,tmdb_id,info):
            if info:return None
    z['tmdbChecked']=today
    return r[0],z

def update_ui():
    p=ROOT/'index.html';s=p.read_text()
    if 'data-tmdb-attribution' in s:return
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
    rows,d=base.read();today=dt.date.today().isoformat()
    cutoff=(dt.date.today()-dt.timedelta(days=90)).isoformat()
    try:priority=base.free_catalogue_rows(rows)
    except Exception:priority=set()
    def missing(r,z):
        return sum((not (r[4] and not meta(r).get('descriptionKind') or z.get('summaryRu')),not (r[9] or z.get('poster')),not (z.get('cast') or z.get('mazeCast')),not z.get('runtime')))
    candidates=[r for r in {r[0]:r for r in rows}.values() if d.get(r[0],{}).get('tmdbChecked','')<=cutoff and missing(r,d.get(r[0],{}))]
    candidates.sort(key=lambda r:(r[0] not in priority,bool(re.search(r'Россия|СССР',r[7])),not bool(meta(r).get('imdb')),-missing(r,d.get(r[0],{})),-int(r[2]) if str(r[2]).isdigit() else 0))
    processed=matched=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for i in range(0,min(args.limit,len(candidates)),24):
            if STOP.is_set() or time.monotonic()>=DEADLINE:break
            batch=candidates[i:min(i+24,args.limit)]
            for result in pool.map(lambda r:task(r,d.get(r[0],{}).copy(),today),batch):
                if result is None:continue
                key,z=result;d[key]=z;processed+=1;matched+=bool(z.get('tmdbId'))
    if processed:
        if matched or any(z.get('tmdbId') for z in d.values()):update_ui()
        base.write(d)
    print(f'TMDB: checked {processed}, matched {matched}; pending {len(candidates)-processed}',flush=True)

if __name__=='__main__':main()
