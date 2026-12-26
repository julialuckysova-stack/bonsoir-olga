#!/usr/bin/env python3
"""Incremental, free catalogue metadata enrichment from Wikidata and ru.wikipedia.
Published source links and attribution are included in each card. No paid services.
"""
import argparse, concurrent.futures, datetime as dt, json, pathlib, re, time, urllib.parse as U, urllib.request as R, urllib.error as E
ROOT=pathlib.Path(__file__).resolve().parent
HEAD={'User-Agent':'BonsoirOlga/2.2 (non-commercial catalogue; https://julialuckysova-stack.github.io/bonsoir-olga/)','Accept':'application/json'}
PREFIX='PREFIX wd: <http://www.wikidata.org/entity/> PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> PREFIX schema: <http://schema.org/> PREFIX p: <http://www.wikidata.org/prop/> PREFIX psv: <http://www.wikidata.org/prop/statement/value/> PREFIX ps: <http://www.wikidata.org/prop/statement/> PREFIX pq: <http://www.wikidata.org/prop/qualifier/> PREFIX wikibase: <http://wikiba.se/ontology#> '
def request(url,timeout=40):
    with R.urlopen(R.Request(url,headers=HEAD),timeout=timeout) as f:return json.load(f)
# Public and mirror endpoints both expose the same CC0 data. A 429 disables
# that endpoint for the rest of the run rather than retrying aggressively.
SPARQL_ENDPOINTS=('https://qlever.cs.uni-freiburg.de/api/wikidata?','https://query.wikidata.org/sparql?')
blocked=set()
def sparql(q):
    for url in SPARQL_ENDPOINTS:
        if url in blocked:continue
        try:
            rows=request(url+U.urlencode({'query':PREFIX+q,'format':'json'}),45)['results']['bindings']
            if isinstance(rows,list):return rows
        except Exception as e:
            if getattr(e,'code',None)==429:blocked.add(url)
            print('Metadata source temporarily unavailable:',type(e).__name__,getattr(e,'code',''),flush=True)
    return None
def v(x,k):return x.get(k,{}).get('value','')
def qid(value):return value.rsplit('/',1)[-1]
def chunks(x,n):
    for i in range(0,len(x),n):yield x[i:i+n]
def read():
    s=(ROOT/'index.html').read_text();a=json.JSONDecoder().raw_decode(s[s.index('data=[')+5:])[0]
    b=json.JSONDecoder().raw_decode((ROOT/'catalogue-extra.js').read_text().split('=',1)[1].lstrip())[0]
    p=ROOT/'catalogue-details.js';d=json.JSONDecoder().raw_decode(p.read_text().split('=',1)[1].lstrip())[0] if p.exists() else {}
    return a+b,d
def write(d):
    p=ROOT/'catalogue-details.js';tmp=p.with_suffix('.tmp');tmp.write_text('window.OLGA_DETAILS = '+json.dumps(d,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8');tmp.replace(p)
def query_kp(rows):
    if not rows:return {}
    ids=' '.join(json.dumps(x[0]) for x in rows)
    b=sparql(f'SELECT ?kp ?item WHERE {{ VALUES ?kp {{ {ids} }} ?item wdt:P2603 ?kp. }}')
    if b is None:return None
    a={}
    for x in b:a.setdefault(v(x,'kp'),set()).add(qid(v(x,'item')))
    return {i:next(iter(q)) for i,q in a.items() if len(q)==1}
def query_titles(rows):
    if not rows:return {}
    vals=' '.join('('+json.dumps(x[0])+' '+json.dumps(x[1],ensure_ascii=False)+'@ru '+str(x[2])+' '+('wd:Q5398426' if x[6] else 'wd:Q11424')+')' for x in rows if re.fullmatch(r'\d{4}',str(x[2])))
    if not vals:return {}
    b=sparql('SELECT DISTINCT ?id ?item WHERE { VALUES (?id ?title ?year ?type) { '+vals+' } ?item rdfs:label ?title; wdt:P31 ?type. ?item (wdt:P577|wdt:P580) ?date. FILTER(YEAR(?date)=?year) }')
    if b is None:return None
    a={}
    for x in b:a.setdefault(v(x,'id'),set()).add(qid(v(x,'item')))
    return {i:next(iter(q)) for i,q in a.items() if len(q)==1}
def metadata(qids):
    vals=' '.join('wd:'+x for x in qids if re.fullmatch(r'Q\d+',x))
    if not vals:return {}
    q='''SELECT DISTINCT ?item ?kind ?value ?person ?lang ?unit ?ord ?pic WHERE { VALUES ?item { '''+vals+''' }
      { ?item wdt:P57 ?person. ?person rdfs:label ?value. FILTER(LANG(?value) IN ("ru","en")) BIND(LANG(?value) AS ?lang) BIND("director" AS ?kind) }
      UNION { ?item p:P161 ?statement. ?statement ps:P161 ?person. OPTIONAL { ?statement pq:P1545 ?ord. } OPTIONAL { ?person wdt:P18 ?pic. } ?person rdfs:label ?value. FILTER(LANG(?value) IN ("ru","en")) BIND(LANG(?value) AS ?lang) BIND("cast" AS ?kind) }
      UNION { ?item p:P2047/psv:P2047 ?quantity. ?quantity wikibase:quantityAmount ?value; wikibase:quantityUnit ?unit. BIND("runtime" AS ?kind) }
      UNION { ?item wdt:P1657 ?rating. ?rating rdfs:label ?value. FILTER(LANG(?value)="en") BIND("mpaa" AS ?kind) }
      UNION { ?value schema:about ?item; schema:isPartOf <https://ru.wikipedia.org/>. BIND("wiki" AS ?kind) }
      UNION { ?item wdt:P3383 ?value. BIND("poster" AS ?kind) }
    }'''
    b=sparql(q)
    if b is None:return None
    out={x:{} for x in qids};people={}
    for z in b:
        i=qid(v(z,'item'));kind=v(z,'kind');x=out.setdefault(i,{});value=v(z,'value')
        if kind in ('cast','director'):
            k=(i,kind,qid(v(z,'person')));old=people.get(k)
            if not old or v(z,'lang')=='ru':people[k]=(value,v(z,'lang'),v(z,'ord'),v(z,'pic'))
        elif kind=='runtime':
            try:
                n=float(value);unit=qid(v(z,'unit'));n=round(n*(60 if unit=='Q25235' else 1/60 if unit=='Q11574' else 1)) if unit in ('Q7727','Q25235','Q11574') else 0
                if 1<=n<=600:x.setdefault('runtime',n)
            except ValueError:pass
        elif kind=='mpaa':
            if value in ('G','PG','PG-13','R','NC-17'):x['mpaa']=value
            elif 'rating' in value.lower():x['mpaa']=value.replace(' rating','').replace('MPAA ','')[:30]
        elif kind=='wiki' and value.startswith('https://ru.wikipedia.org/wiki/'):x['wiki']=value
        elif kind=='poster' and 'commons.wikimedia.org/wiki/Special:FilePath/' in value:
            x['poster']=value.replace('http://','https://',1)+'?width=320';x['posterCredit']=value.replace('http://','https://',1).replace('/Special:FilePath/','/File:')
    def cast_order(p):
        key,val=p
        try:return (key[0],key[1],int(val[2]))
        except (ValueError,TypeError):return (key[0],key[1],10000)
    for (i,kind,_),(name,lang,ord,pic) in sorted(people.items(),key=cast_order):
        a=out[i].setdefault(kind,[])
        if name not in a and len(a)<8:
            a.append(name)
            if kind=='cast' and pic and 'commons.wikimedia.org/wiki/Special:FilePath/' in pic and len(a)<=4:
                p=pic.replace('http://','https://',1)
                out[i].setdefault('castPhotos',{})[name]=[p+'?width=180',p.replace('/Special:FilePath/','/File:')]
    return out
def wiki_extract(rows,details):
    wanted={}
    for x in rows:
        meta=x[13] if len(x)>13 and isinstance(x[13],dict) else {}
        d=details.setdefault(x[0],{});url=d.get('wiki') or meta.get('wiki')
        if d.get('summaryRu') or d.get('wikiChecked'):continue
        if not url or not url.startswith('https://ru.wikipedia.org/wiki/'):continue
        d['wiki']=url
        title=U.unquote(url.split('/wiki/',1)[1]).replace('_',' ')
        if title:wanted.setdefault(title,[]).append(x[0])
    deadline=time.monotonic()+180
    for batch in chunks(list(wanted),8):
        if time.monotonic()>deadline:break
        params={'action':'query','format':'json','formatversion':'2','prop':'extracts','exintro':'1','explaintext':'1','exlimit':'max','exsentences':'4','titles':'|'.join(batch),'redirects':'1','maxlag':'5'}
        try:
            q=request('https://ru.wikipedia.org/w/api.php?'+U.urlencode(params),30).get('query',{})
            redirects={a['from']:a['to'] for a in q.get('normalized',[])+q.get('redirects',[])}
            pages={p['title']:p for p in q.get('pages',[])}
            for title in batch:
                t=title
                for _ in range(3):t=redirects.get(t,t)
                p=pages.get(t,{})
                if not p:continue
                s=re.sub(r'\s+',' ',p.get('extract','')).strip()
                if len(s)>70:
                    if len(s)>850:s=s[:847].rsplit(' ',1)[0]+'…'
                    for i in wanted[title]:
                        details[i]['summaryRu']=s;details[i]['summarySource']='Википедия · CC BY-SA'
                for i in wanted[title]:details[i]['wikiChecked']=True
        except Exception as e:print('Wikipedia batch skipped:',type(e).__name__,flush=True)
        time.sleep(.8)
def maze_id(row):
    m=row[13] if len(row)>13 and isinstance(row[13],dict) else {}
    mid=m.get('mazeId') or (row[0][2:] if row[0].startswith('tm') else '')
    return str(mid) if re.fullmatch(r'\d+',str(mid)) else ''
def maze_detail(row):
    mid=maze_id(row)
    if not mid:return None
    try:
        x=request('https://api.tvmaze.com/shows/'+mid+'?embed=cast',22)
        if str(x.get('id'))!=mid:return None
        # The catalogue already stores an exact TVmaze identifier, not a title guess.
        from html import unescape
        summary=unescape(re.sub(r'<[^>]+>',' ',x.get('summary') or ''))
        summary=re.sub(r'\s+',' ',summary).strip()
        if len(summary)>900:summary=summary[:897].rsplit(' ',1)[0]+'…'
        d={}
        if summary:d['summaryEn']=summary
        url=x.get('url') or ''
        if url.startswith('https://www.tvmaze.com/shows/'):d['maze']=url
        image=(x.get('image') or {}).get('medium')
        if image and image.startswith('https://static.tvmaze.com/'):
            d['poster']=image
            if 'maze' in d:d['posterCredit']=d['maze']
        cast=[]
        for c in x.get('_embedded',{}).get('cast',[]):
            name=(c.get('person') or {}).get('name')
            if name and name not in cast:cast.append(name)
            if len(cast)>=8:break
        if cast:d['mazeCast']=cast;d['cast']=cast
        duration=x.get('averageRuntime') or x.get('runtime')
        if isinstance(duration,int) and 1<=duration<=600:d['runtime']=duration
        if x.get('type'):d['mazeType']=x['type']
        return d
    except Exception as e:
        print('TVmaze metadata skipped:',getattr(e,'code',type(e).__name__),flush=True)
        return None
def free_catalogue_rows(rows):
    """Prioritise cards with verified free offers so evening filters become more useful."""
    from free_sources import key
    payload=json.loads((ROOT/'free-watch.json').read_text()) if (ROOT/'free-watch.json').exists() else {}
    entries=[entry for source in payload.get('sources',{}).values() for entry in source.values() if entry.get('players') or any(len(v)>2 and v[2] is True for v in entry.get('links',[]))]
    keys={key(e['title'],e['year'],int(bool(e.get('tv')))) for e in entries if e.get('title') and e.get('year')}
    ids={r[0] for r in rows}; existing={key(r[1],r[2],int(bool(r[6]))) for r in rows}
    for e in entries:
        r=e.get('row')
        if isinstance(r,list) and len(r)>=12 and r[7] and any(c.strip() not in ('Россия','СССР') for c in r[7].split(',')) and r[0] not in ids and key(r[1],r[2],int(bool(r[6]))) not in existing:
            rows.append(r);ids.add(r[0]);existing.add(key(r[1],r[2],int(bool(r[6]))))
    return {r[0] for r in rows if key(r[1],r[2],int(bool(r[6]))) in keys and r[7] and any(c.strip() not in ('Россия','СССР') for c in r[7].split(','))}
def maze_refresh(rows,details,limit,now,priority=None):
    if limit<=0:return
    # Prefer those with a missing poster, then missing cast/description.
    cutoff=(dt.date.today()-dt.timedelta(days=180)).isoformat()
    todo=[r for r in rows if maze_id(r) and details.get(r[0],{}).get('mazeOrderChecked','')<cutoff]
    todo.sort(key=lambda r:(r[0] not in (priority or set()),bool(details.get(r[0],{}).get('runtime')),bool(r[9] or details.get(r[0],{}).get('poster')),bool(details.get(r[0],{}).get('cast')), -int(r[2]) if str(r[2]).isdigit() else 0))
    n=0; deadline=time.monotonic()+240
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for batch in chunks(todo[:limit],2):
            if time.monotonic()>deadline:break
            for r,md in zip(batch,pool.map(maze_detail,batch)):
                if md is None:continue
                z=details.setdefault(r[0],{})
                for k,val in md.items():
                    if not z.get(k) or k in ('mazeCast','mazeType'):z[k]=val
                z['mazeChecked']=now;z['mazeOrderChecked']=now;n+=1
            if n and n%20==0:write(details)
            time.sleep(1.2) # under public TVmaze rate limit; do not bombard API
    if n:write(details)
    print('TVmaze supplemented:',n,flush=True)

WATCH_QUERY="""SELECT ?item ?prop ?value ?kp ?imdb WHERE {
 VALUES ?prop { wdt:P11682 wdt:P14727 wdt:P11606 wdt:P10173 }
 ?item ?prop ?value. OPTIONAL {?item wdt:P2603 ?kp.} OPTIONAL {?item wdt:P345 ?imdb.}
} LIMIT 30000"""
WATCH_FORMATS={
 'P11682':('Иви','https://www.ivi.ru/watch/','[a-zA-Z0-9_-]+'),
 'P14727':('Okko','https://okko.tv/movie/','[a-zA-Z0-9_-]+'),
 'P11606':('Мосфильм','https://cinema.mosfilm.ru/films/','[1-9][0-9]*'),
 'P10173':('Смотрим','https://smotrim.ru/brand/','[1-9][0-9]*'),
}
def watch_refresh(rows,details,now,bindings=None):
    """Match published provider identifiers by exact Wikidata/KP/IMDb identity.
    Links are title pages, not evidence of a current free licence or playback."""
    if bindings is None:bindings=sparql(WATCH_QUERY)
    if not bindings:return 0
    previous=sum(bool(a.get('providerLinks')) for a in details.values())
    by_q={};by_k={};by_im={}
    html=(ROOT/'index.html').read_text()
    marker='const initialProviderLinks='
    initial=json.JSONDecoder().raw_decode(html.split(marker,1)[1])[0] if marker in html else {}
    for b in bindings:
        q=qid(v(b,'item'));rule=WATCH_FORMATS.get(qid(v(b,'prop')));value=v(b,'value')
        if not re.fullmatch(r'Q\d+',q) or not rule or not re.fullmatch(rule[2],value):continue
        provider,base,_=rule
        by_q.setdefault(q,{})[base+value]={'provider':provider,'url':base+value,'source':'Wikidata','checked':now}
        for key,index in ((v(b,'kp'),by_k),(v(b,'imdb'),by_im)):
            if key:index.setdefault(key,set()).add(q)
    n=0
    # Never erase a known title page merely because a public index shrank.
    old_links={i:z.get('providerLinks') for i,z in details.items() if z.get('providerLinks')}
    for row in rows:
        i=row[0];meta=row[13] if len(row)>13 and isinstance(row[13],dict) else {};z=details.get(i,{})
        q=z.get('qid') or meta.get('qid') or (i[2:] if i.startswith('wdQ') else '')
        candidates=({q} if q else (by_k.get(i,set())|by_im.get(meta.get('imdb',''),set())))
        if len(candidates)!=1:
            if len(bindings)<30000 and (i in initial or z.get('providerLinks')):details.setdefault(i,{})['providerLinks']=[]
            continue
        links=by_q.get(next(iter(candidates)))
        if not links:
            if len(bindings)<30000 and (i in initial or z.get('providerLinks')):details.setdefault(i,{})['providerLinks']=[]
            continue
        # Do not construct movie links for series from a movie-only identifier.
        filtered=[a for a in links.values() if not (row[6] and a['provider']=='Okko')]
        if filtered:
            z=details.setdefault(i,{})
            z['providerLinks']=sorted(filtered,key=lambda a:(a['provider'],a['url']))
            n+=1
        elif i in initial or z.get('providerLinks'):details.setdefault(i,{})['providerLinks']=[]
    if previous and n<previous*.75:
        for i,links in old_links.items():
            if not details.get(i,{}).get('providerLinks'):details.setdefault(i,{})['providerLinks']=links
        print('Partial provider index; preserving previous known pages',flush=True)
    print('Official provider pages:',n,flush=True)
    return n

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--limit',type=int,default=600);parser.add_argument('--tv-limit',type=int,default=120);args=parser.parse_args()
    try:
        import free_sources
        free_sources.main()
    except Exception as e: print("Free viewing refresh retained:",e,flush=True)
    rows,d=read();now=dt.date.today().isoformat()
    try:priority=free_catalogue_rows(rows)
    except Exception as e:priority=set();print('Free catalogue priority unavailable:',type(e).__name__,flush=True)
    if watch_refresh(rows,d,now):write(d)
    deadline=time.monotonic()+540
    recent=[x for x in rows if str(x[2])>=str(dt.date.today().year-1)]
    # In-demand works with reliable identifiers first. Continue across the
    # entire catalogue over time, including titles with no picture yet.
    pictured=sorted([x for x in rows if x[9]],key=lambda r:float(r[8] or 0) if str(r[8] or 0).replace('.','',1).isdigit() else 0,reverse=True)
    priority_rows=[r for r in rows if r[0] in priority and (not d.get(r[0],{}).get('runtime') or not d.get(r[0],{}).get('cast') or not d.get(r[0],{}).get('summaryRu'))]
    order=rows[:34]+priority_rows+recent+pictured+rows[34:3564]+rows[3564:];seen=set()
    todo=[]
    for x in (order if args.limit>0 else []):
        i=x[0]
        if i not in seen and not d.get(i,{}).get('checked'):
            todo.append(x);seen.add(i)
        if len(todo)>=args.limit:break
    cutoff=(dt.date.today()-dt.timedelta(days=120)).isoformat()
    if len(todo)<args.limit:
        for x in sorted(rows,key=lambda a:d.get(a[0],{}).get('checked','')):
            i=x[0]
            if i not in seen and d.get(i,{}).get('checked','')<cutoff:
                todo.append(x);seen.add(i)
            if len(todo)>=args.limit:break
    for batch in chunks(todo,18):
        if time.monotonic()>deadline:break
        kp=[x for x in batch if x[0].isdigit()]
        tt=[x for x in batch if not x[0].isdigit() and not x[0].startswith(('wdQ','tm'))]
        k=query_kp(kp);t=query_titles(tt)
        ids={x[0]:x[0][2:] for x in batch if x[0].startswith('wdQ')};ids.update(k or {});ids.update(t or {})
        md=metadata(list(set(ids.values())))
        for x in batch:
            i=x[0];z=d.setdefault(i,{})
            if md is not None and i in ids:
                for key,value in md.get(ids[i],{}).items():
                    if value and (not z.get(key) or key in ('qid',)):z[key]=value
                z['qid']=ids[i];z['checked']=now
            elif (i not in ids and ((i.isdigit() and k is not None) or (not i.startswith(('wdQ','tm')) and not i.isdigit() and t is not None) or i.startswith('tm'))):
                z['checked']=now
        wiki_extract(batch,d);write(d)
        print('Metadata entries:',len(d),'processed:',len(batch),flush=True)
    # Retry a controlled set of missing extracts independently of SPARQL availability.
    retry=[x for x in order if not d.get(x[0],{}).get('summaryRu') and not d.get(x[0],{}).get('wikiChecked') and (d.get(x[0],{}).get('wiki') or (len(x)>13 and x[13].get('wiki')))]
    unique={x[0]:x for x in retry}
    if unique:wiki_extract(list(unique.values())[:240],d);write(d)
    maze_refresh(rows,d,args.tv_limit,now,priority)
    if not (ROOT/'catalogue-details.js').exists():write(d)
    print('Total enriched:',len(d),'Russian descriptions:',sum(bool(x.get('summaryRu')) for x in d.values()),'casts:',sum(bool(x.get('cast')) for x in d.values()),'additional posters:',sum(bool(x.get('poster')) for x in d.values()),flush=True)
if __name__=='__main__':
    try:main()
    finally:
        # Lightweight statistics for weekly reports; computed on GitHub, without AI.
        import subprocess
        try:subprocess.run(['python3',str(ROOT/'bulk_metadata.py'),'--seconds','270'],cwd=ROOT,check=True,timeout=290)
        except Exception as e:print('Bulk metadata pass retained:',e,flush=True)
        try:subprocess.run(['node',str(ROOT/'watch_audit.cjs')],cwd=ROOT,check=True,timeout=60)
        except Exception as e:print('Watch report retained:',e,flush=True)
