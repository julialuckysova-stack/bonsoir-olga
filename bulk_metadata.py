#!/usr/bin/env python3
"""Bounded, resumable metadata-only enrichment; all sources use public APIs.
No guesses, paid keys, translations, or downloads of films. Preserve known data.
"""
import argparse, collections, datetime as dt, html, json, re, time, urllib.parse as U, urllib.request as R, urllib.error as E
import enrich_catalogue as base
ROOT=base.ROOT
HEAD={'User-Agent':'BonsoirOlga/3.0 (noncommercial film catalogue; https://julialuckysova-stack.github.io/bonsoir-olga/)','Accept':'application/json'}
stop_hosts=set(); deadline=0

def api(host,path,params):
    if host in stop_hosts or time.monotonic()>=deadline:return None
    try:
        req=R.Request('https://'+host+path+'?'+U.urlencode(params),headers=HEAD)
        with R.urlopen(req,timeout=min(15,max(1,deadline-time.monotonic()))) as f: out=json.load(f)
        if isinstance(out,dict) and out.get('error'):
            if out['error'].get('code') in ('maxlag','ratelimited','readonly'):stop_hosts.add(host)
            return None
        return out
    except (OSError,ValueError) as e:
        if getattr(e,'code',None) in (429,503):stop_hosts.add(host)
        print('Metadata source deferred:',host,getattr(e,'code',type(e).__name__),flush=True);return None
    finally:time.sleep(.65)

def entities(ids,props):
    ids=list(dict.fromkeys(i for i in ids if re.fullmatch(r'Q\d+',i or '')))
    results={}
    for batch in base.chunks(ids,45):
        q=api('www.wikidata.org','/w/api.php',{'action':'wbgetentities','ids':'|'.join(batch),'props':props,'languages':'ru|en','languagefallback':'1','sitefilter':'ruwiki|enwiki','format':'json','maxlag':5})
        if not isinstance(q,dict):continue
        results.update({i:e for i,e in q.get('entities',{}).items() if e.get('id')==i and 'missing' not in e})
    return results

def claims(e,prop):
    a=[s for s in e.get('claims',{}).get(prop,[]) if s.get('rank')!='deprecated' and s.get('mainsnak',{}).get('snaktype')=='value']
    preferred=[s for s in a if s.get('rank')=='preferred']
    return preferred or a

def val(s):return s.get('mainsnak',{}).get('datavalue',{}).get('value')
def qids(e,p,limit):
    def order(s):
        try:return int(s.get('qualifiers',{}).get('P1545',[{}])[0].get('datavalue',{}).get('value'))
        except (ValueError,TypeError):return 99999
    return list(dict.fromkeys(v['id'] for s in sorted(claims(e,p),key=order) if isinstance(v:=val(s),dict) and re.fullmatch(r'Q\d+',v.get('id',''))))[:limit]
def filename(e,p):
    for s in claims(e,p):
        v=val(s)
        if isinstance(v,str) and re.search(r'\.(?:png|jpe?g|webp|gif|svg|tif?f)$',v,re.I):return v
    return ''
def label(e):
    d=e.get('labels',{});return (d.get('ru') or d.get('en') or {}).get('value','')
def wikilink(lang,title):return 'https://'+lang+'.wikipedia.org/wiki/'+U.quote(title.replace(' ','_'),safe='')
def fill(z,k,v):
    if v and not z.get(k):z[k]=v;return 1
    return 0

def qid(row,z):
    m=row[13] if len(row)>13 and isinstance(row[13],dict) else {}
    q=row[0][2:] if row[0].startswith('wdQ') else z.get('qid') or m.get('qid') or ''
    return q if re.fullmatch(r'Q\d+',q) else ''
def meta(row):return row[13] if len(row)>13 and isinstance(row[13],dict) else {}
def ru(row,z):return bool(z.get('summaryRu') or row[4] and not meta(row).get('descriptionKind'))
def en(row,z):return bool(z.get('summaryEn') or meta(row).get('summaryEn'))
def striptext(t):return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',t or ''))).strip()
def clip(t,n=850):return t if len(t)<=n else t[:n-1].rsplit(' ',1)[0]+'…'

def entity_pass(rows,d,limit,today):
    cutoff=(dt.date.today()-dt.timedelta(days=120)).isoformat()
    targets=[r for r in rows if qid(r,d.get(r[0],{})) and d.get(r[0],{}).get('bulkChecked','')<cutoff and (not d.get(r[0],{}).get('cast') or not d.get(r[0],{}).get('runtime') or not (r[9] or d.get(r[0],{}).get('poster')) or not ru(r,d.get(r[0],{})))]
    # Small batches keep person-label lookup and checkpointing bounded.
    checked=0; cached={}
    for batch in base.chunks(targets[:limit],24):
        if time.monotonic()>=deadline:break
        items=entities([qid(r,d.get(r[0],{})) for r in batch],'claims|sitelinks')
        if not items:break
        people={p for e in items.values() for prop,n in [('P161',8),('P57',3)] for p in qids(e,prop,n)}
        cached.update(entities(people-cached.keys(),'labels'))
        for r in batch:
            z=d.setdefault(r[0],{}); q=qid(r,z);e=items.get(q)
            if not e:continue
            fill(z,'qid',q)
            for lang,key in [('ru','wiki'),('en','wikiEn')]:
                t=e.get('sitelinks',{}).get(lang+'wiki',{}).get('title');fill(z,key,wikilink(lang,t) if t else '')
            for prop,k,n in [('P161','cast',8),('P57','director',3)]:
                ps=qids(e,prop,n); names=list(dict.fromkeys(label(cached.get(p,{})) for p in ps if label(cached.get(p,{}))))
                if names and len(names)>len(z.get(k,[])):z[k]=names
            # For series, use TVmaze episode runtime, not an ambiguous total duration.
            if not r[6] and not z.get('runtime'):
                for st in claims(e,'P2047'):
                    try:
                        v=val(st);u=v['unit'].rsplit('/',1)[-1];m=round(float(v['amount'])*{'Q7727':1,'Q25235':60,'Q11574':1/60}[u]);
                        if 1<=m<=600:fill(z,'runtime',m);break
                    except (KeyError,TypeError,ValueError):continue
            image=filename(e,'P3383')
            if image and not r[9] and not z.get('poster'):
                name=U.quote(image.replace(' ','_'),safe='');z['poster']='https://commons.wikimedia.org/wiki/Special:FilePath/'+name+'?width=320';z['posterCredit']='https://commons.wikimedia.org/wiki/File:'+name
            # A failed label lookup should be retried, not marked complete for 120 days.
            if all(p in cached for p in qids(e,'P161',8)+qids(e,'P57',3)) or time.monotonic()<deadline and not people:z['bulkChecked']=today
            checked+=1
        base.write(d);print('Wikidata exact-ID enrichment:',checked,flush=True)
    return checked

def wiki_pass(rows,d,lang,limit,today):
    key='wiki' if lang=='ru' else 'wikiEn'; field='summaryRu' if lang=='ru' else 'summaryEn';mark='bulkWiki'+lang.title(); cutoff=(dt.date.today()-dt.timedelta(days=90)).isoformat();wanted={}
    for r in rows:
        z=d.get(r[0],{});url=z.get(key) or (meta(r).get('wiki') if lang=='ru' else '')
        if not url or not url.startswith('https://'+lang+'.wikipedia.org/wiki/') or z.get(mark,'')>=cutoff or ru(r,z) or lang=='en' and en(r,z):continue
        title=U.unquote(url.split('/wiki/',1)[1]).replace('_',' ')
        if title:wanted.setdefault(title,[]).append(r)
        if len(wanted)>=limit:break
    n=0
    for batch in base.chunks(list(wanted),15):
        if time.monotonic()>=deadline:break
        obj=api(lang+'.wikipedia.org','/w/api.php',{'action':'query','format':'json','formatversion':2,'prop':'extracts|pageprops','ppprop':'wikibase_item|disambiguation','exintro':1,'explaintext':1,'exlimit':'max','exsentences':4,'titles':'|'.join(batch),'redirects':1,'maxlag':5})
        if not obj:break
        q=obj.get('query',{}); redirects={x['from']:x['to'] for x in q.get('normalized',[])+q.get('redirects',[])};pages={p['title']:p for p in q.get('pages',[])}
        for t in batch:
            name=t
            for _ in range(5):name=redirects.get(name,name)
            p=pages.get(name,{});pp=p.get('pageprops',{});text=striptext(p.get('extract',''))
            if not p or p.get('missing') or 'disambiguation' in pp:continue
            for r in wanted[t]:
                z=d.setdefault(r[0],{}); expected=qid(r,z)
                if expected and pp.get('wikibase_item')!=expected:continue
                if len(text)>=100 and not (ru(r,z) if lang=='ru' else en(r,z)):
                    z[field]=clip(text);z['wiki' if lang=='ru' else 'wikiEn']=wikilink(lang,p['title']);z['summarySource' if lang=='ru' else 'summaryEnSource']='Википедия · CC BY-SA';n+=1
                z[mark]=today
        base.write(d)
    print('Wikipedia',lang,'new descriptions:',n,flush=True);return n

def maze_index(rows,d,limit,today):
    cutoff=(dt.date.today()-dt.timedelta(days=90)).isoformat(); by_page=collections.defaultdict(list)
    for r in rows:
        mid=base.maze_id(r);z=d.get(r[0],{})
        if mid and z.get('mazeBulkChecked','')<cutoff and (not z.get('runtime') or not (r[9] or z.get('poster')) or not en(r,z)):by_page[int(mid)//250].append(r)
    n=0
    for page,rs in sorted(by_page.items(),key=lambda x:-len(x[1]))[:limit]:
        if time.monotonic()>=deadline:break
        results=api('api.tvmaze.com','/shows',{'page':page})
        if not isinstance(results,list):continue
        shows={str(s.get('id')):s for s in results}
        for r in rs:
            x=shows.get(base.maze_id(r));
            if not x:continue
            z=d.setdefault(r[0],{});u=x.get('url') or '';pic=(x.get('image') or {}).get('medium') or '';summary=striptext(x.get('summary'));runtime=x.get('averageRuntime') or x.get('runtime')
            if u.startswith('https://www.tvmaze.com/shows/'):fill(z,'maze',u)
            if pic.startswith('https://static.tvmaze.com/') and not r[9] and fill(z,'poster',pic):z['posterCredit']=u
            if len(summary)>=70 and not en(r,z):z['summaryEn']=clip(summary);z['summaryEnSource']='TVmaze · CC BY-SA'
            if isinstance(runtime,int) and 1<=runtime<=600:fill(z,'runtime',runtime)
            if x.get('type'):fill(z,'mazeType',x['type'])
            z['mazeBulkChecked']=today;n+=1
        base.write(d)
    print('TVmaze index matched:',n,flush=True);return n

def main():
    global deadline
    ap=argparse.ArgumentParser();ap.add_argument('--seconds',type=int,default=300);ap.add_argument('--qid-limit',type=int,default=480);ap.add_argument('--wiki-limit',type=int,default=600);ap.add_argument('--maze-pages',type=int,default=24);args=ap.parse_args();start=time.monotonic();today=dt.date.today().isoformat();rows,d=base.read()
    try:priority=base.free_catalogue_rows(rows)
    except Exception:priority=set()
    rows=sorted({r[0]:r for r in rows}.values(),key=lambda r:(r[0] not in priority, bool(re.search(r'Россия|СССР',r[7])), not bool(r[9]), -int(r[2]) if str(r[2]).isdigit() else 0))
    # Independent budgets stop a slow source from starving the other sources.
    deadline=start+args.seconds*.25;maze_index(rows,d,args.maze_pages,today)
    deadline=start+args.seconds*.55;wiki_pass(rows,d,'ru',args.wiki_limit,today)
    deadline=start+args.seconds*.85;entity_pass(rows,d,args.qid_limit,today)
    deadline=start+args.seconds;wiki_pass(rows,d,'en',max(20,args.wiki_limit//3),today)
    base.write(d)
if __name__=='__main__':main()
