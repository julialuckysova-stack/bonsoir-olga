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
def sparql(q):
    try:return request('https://qlever.cs.uni-freiburg.de/api/wikidata?'+U.urlencode({'query':PREFIX+q,'format':'json'}))['results']['bindings']
    except Exception as e:
        print('Wikidata source temporarily unavailable:',type(e).__name__,flush=True);return None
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
        d=details[x[0]];url=d.get('wiki') or meta.get('wiki')
        if not url or not url.startswith('https://ru.wikipedia.org/wiki/'):continue
        d['wiki']=url
        title=U.unquote(url.split('/wiki/',1)[1]).replace('_',' ')
        if title:wanted.setdefault(title,[]).append(x[0])
    for batch in chunks(list(wanted),20):
        params={'action':'query','format':'json','formatversion':'2','prop':'extracts','exintro':'1','explaintext':'1','exlimit':'max','exsentences':'4','titles':'|'.join(batch),'redirects':'1','maxlag':'5'}
        try:
            q=request('https://ru.wikipedia.org/w/api.php?'+U.urlencode(params),30).get('query',{})
            redirects={a['from']:a['to'] for a in q.get('normalized',[])+q.get('redirects',[])}
            pages={p['title']:p for p in q.get('pages',[])}
            for title in batch:
                t=title
                for _ in range(3):t=redirects.get(t,t)
                p=pages.get(t,{})
                s=re.sub(r'\s+',' ',p.get('extract','')).strip()
                if len(s)>70:
                    if len(s)>850:s=s[:847].rsplit(' ',1)[0]+'…'
                    for i in wanted[title]:
                        details[i]['summaryRu']=s;details[i]['summarySource']='Википедия · CC BY-SA'
                for i in wanted[title]:details[i]['wikiChecked']=True
        except Exception as e:print('Wikipedia batch skipped:',type(e).__name__,flush=True)
        time.sleep(.8)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--limit',type=int,default=500);args=parser.parse_args()
    rows,d=read();now=dt.date.today().isoformat()
    recent=[x for x in rows[3564:] if x[2]>=str(dt.date.today().year-1)]
    # Initial favourites, recent works, then steady coverage from the catalogue.
    order=rows[:34]+recent+rows[34:3564]+rows[3564:];seen=set()
    todo=[]
    for x in order:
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
    for batch in chunks(todo,100):
        kp=[x for x in batch if x[0].isdigit()]
        tt=[x for x in batch if not x[0].isdigit() and not x[0].startswith(('wdQ','tm'))]
        k=query_kp(kp);t=query_titles(tt)
        if k is None or t is None:continue
        ids={x[0]:x[0][2:] for x in batch if x[0].startswith('wdQ')};ids.update(k);ids.update(t)
        md=metadata(list(set(ids.values())))
        if md is None:continue
        for x in batch:
            i=x[0];z=d.setdefault(i,{});z.update(md.get(ids.get(i),{}));z['checked']=now
            if i in ids:z['qid']=ids[i]
        wiki_extract(batch,d);write(d)
        print('Metadata entries:',len(d),'processed:',len(batch),flush=True)
    # Retry a small number of unreturned Wikipedia extracts on later runs.
    retry=[x for x in rows if x[0] in d and d[x[0]].get('wiki') and not d[x[0]].get('wikiChecked')][:100]
    if retry:wiki_extract(retry,d);write(d)
    if not (ROOT/'catalogue-details.js').exists():write(d)
    print('Total enriched:',len(d),'Russian descriptions:',sum(bool(x.get('summaryRu')) for x in d.values()),flush=True)
if __name__=='__main__':main()
