#!/usr/bin/env python3
"""Refresh free viewing metadata only, from rights-holder and licensed service pages.
No video streams are requested; source failure leaves the last successful listing intact.
"""
import json,re,html,unicodedata,urllib.request as R,urllib.parse as U,concurrent.futures as C,pathlib,datetime as dt,sys
ROOT=pathlib.Path(__file__).resolve().parent
OUT=ROOT/'free-watch.json'
HEAD={'User-Agent':'Mozilla/5.0 (Bonsoir Olga film directory; metadata only)'}
def get(url):
    with R.urlopen(R.Request(url,headers=HEAD),timeout=15) as f:return f.read().decode()
def fetch_many(urls,fn):
    def one(u):
        try:return fn(u)
        except Exception as e: print('Unavailable:',u,type(e).__name__,flush=True);return None
    with C.ThreadPoolExecutor(max_workers=5) as pool:return list(pool.map(one,urls))
def clean(s):return html.unescape(re.sub('<[^>]+>','',s)).strip()
def norm(s):return ''.join(c for c in unicodedata.normalize('NFKC',s).lower().replace('ё','е') if c.isalnum())
def key(t,y,tv=0):return norm(t)+'|'+str(y)+'|'+str(tv)
def row(t,y,tv,country,genres,poster='',rating='',id=''):
    return [id or 'free-'+str(y)+'-'+norm(t),t,str(y),genres or 'Кино','','',tv,country,rating,poster,'',t,None,{'source':'Официальная площадка'}]
def put(out,t,y,tv,source,links=(),players=(),newrow=None):
    k=key(t,y,tv);v=out.setdefault(k,{'title':t,'year':str(y),'tv':tv,'links':[],'players':[]})
    for x in links:
        if x not in v['links']:v['links'].append(x)
    for x in players:
        if not any(z[1]==x[1] for z in v['players']):v['players'].append(x)
    if newrow and not v.get('row'):v['row']=newrow
def rutube(seed=False):
    base='https://rutube.ru/api/video/person/25963146/?page='
    if seed:a=json.loads(pathlib.Path('/tmp/mosfilm-metadata.json').read_text())
    else:
        pages=fetch_many([base+str(i) for i in range(1,43)],lambda u:json.loads(get(u)))
        if not pages[0] or sum(x is not None for x in pages)<38:raise ValueError('incomplete RUTUBE index')
        a=[x for p in pages if p for x in p.get('results',[])]
    o={}
    for x in a:
        if not (x.get('author',{}).get('id')==25963146 and x.get('is_official') is True and x.get('is_licensed') is True and x.get('is_paid') is False and not any(x.get(i) for i in ('is_deleted','is_hidden','is_audio','is_livestream')) and x.get('duration',0)>=2700 and re.fullmatch('[a-f0-9]{32}',x.get('id',''))):continue
        s=x.get('title','')
        if re.search(r'трейлер|тизер|фрагмент|отрывок|тифлокоммент|\bсерия\b|\bчасть\b|\bсерии\b|#shorts|\bанонс\b|\bинтервью\b|\bэпизод\b|\bфильм\s+[1-9]\b',s,re.I):continue
        m=re.match(r'^(.+?)\s*\(([^)]*?\b(?:19|20)\d{2})\s*(?:г\.?\s*)?\)',s)
        if not m:continue
        t=m[1].strip(' .«»"'); y=re.search(r'(?:19|20)\d{2}$',m[2])[0]
        if not t or len(t)>120:continue
        quality='4K' if re.search(r'4[kк]',s,re.I) else 'Full HD' if re.search(r'full\s*hd',s,re.I) else ''
        genres=', '.join(g for p,g in [('драм','Драма'),('комеди','Комедия'),('мелодрам','Мелодрама'),('детектив','Детектив'),('приключ','Приключения'),('фантаст','Фантастика'),('историч','Исторический'),('воен','Военный'),('боевик','Боевик'),('документ','Документальный')] if p in s.lower())
        # For entries without a clear genre, attach to existing catalogue only.
        new=row(t,y,0,'СССР' if int(y)<1992 else 'Россия',genres,id='mosfilm-'+y+'-'+norm(t)) if genres else None
        put(o,t,y,0,'rutube',players=[['Смотреть фильм',x['id'],quality]],newrow=new)
    return o
def foreign_rutube(previous,state):
    """Search a small rotating set of current foreign cards; only explicitly licensed,
    official, free results with strict title/year/type/length matches pass."""
    src=(ROOT/'index.html').read_text()
    a=json.JSONDecoder().raw_decode(src[src.index('data=[')+5:])[0]
    b=json.JSONDecoder().raw_decode((ROOT/'catalogue-extra.js').read_text().split('=',1)[1].lstrip())[0]
    rows={key(x[1],x[2],x[6]):x for x in a+b if x[7] and not re.search(r'Россия|СССР',x[7]) and re.fullmatch(r'\d{4}',str(x[2])) and len(x[1])>=3}
    # Rotate through the full list deterministically, in popularity order.
    def rate(x):
        try:return float(x[8] or 0)
        except (ValueError,TypeError):return 0
    queue=sorted(rows.values(),key=lambda x:(-rate(x),-int(x[2]),x[0]))
    if not queue:return previous
    cursor=int(state.get('rutube_cursor',0))%len(queue)
    size=24
    selected=[queue[(cursor+i)%len(queue)] for i in range(min(size,len(queue)))]
    urls=['https://rutube.ru/api/search/video/?'+U.urlencode({'query':x[1]+' '+str(x[2])}) for x in selected]
    results=fetch_many(urls,lambda u:json.loads(get(u)))
    if not any(r is not None for r in results):raise ValueError('RUTUBE search unavailable')
    state['rutube_cursor']=(cursor+size)%len(queue)
    out=dict(previous)
    # Revalidate a bounded rotating sample of earlier discoveries; never infer a deletion
    # from timeout, region restriction, or rate limit.
    oldkeys=sorted(out); offset=int(state.get('rutube_recheck',0))%max(1,len(oldkeys))
    for k in [oldkeys[(offset+i)%len(oldkeys)] for i in range(min(6,len(oldkeys)))]:
        link=out[k].get('links',[[]])[0]
        if len(link)<2:continue
        vid=link[1].rstrip('/').rsplit('/',1)[-1]
        if not re.fullmatch('[a-f0-9]{32}',vid):continue
        try:z=json.loads(get('https://rutube.ru/api/video/'+vid+'/'))
        except Exception:continue
        if z.get('is_paid') is True or z.get('is_deleted') is True or z.get('is_hidden') is True or z.get('is_licensed') is False:out.pop(k,None)
    state['rutube_recheck']=(offset+6)%max(1,len(oldkeys))
    for x,p in zip(selected,results):
        if not p:continue
        id,t,y,_,_,_,tv=x[:7]
        k=key(t,y,tv)
        for v in p.get('results',[])[:20]:
            # Only the platform's explicit official and licence indicators; never ordinary user uploads.
            if v.get('is_official') is not True or v.get('is_paid') is not False:continue
            vid=v.get('id','')
            if not re.fullmatch('[a-f0-9]{32}',vid):continue
            title=v.get('title','')
            if str(y) not in title or re.search(r'трейлер|тизер|фрагмент|отрывок|обзор|реакция|анонс|интервью|промо|shorts|тифлокоммент',title,re.I):continue
            try:z=json.loads(get('https://rutube.ru/api/video/'+vid+'/'))
            except Exception:continue
            if not (z.get('id')==vid and z.get('is_official') is True and z.get('is_licensed') is True and z.get('is_paid') is False and not any(z.get(i) for i in ('is_deleted','is_hidden','is_audio','is_livestream'))):continue
            if v.get('author',{}).get('id')!=z.get('author',{}).get('id') or not z.get('author',{}).get('id'):continue
            title=z.get('title','')
            if re.search(r'трейлер|тизер|фрагмент|отрывок|обзор|реакция|анонс|интервью|промо|shorts|тифлокоммент',title,re.I):continue
            # Explicit production year, exact title, full film category; for serials only a first episode.
            m=re.match(r'^(.+?)\s*\(\s*((?:19|20)\d{2})\s*(?:г\.?)?\s*\)\s*(.*)$',title)
            if not m or norm(m[1])!=norm(t) or m[2]!=str(y):continue
            suffix=m[3].strip(' —–-:|')
            cat=z.get('category',{}).get('id')
            if tv:
                if cat!=5 or z.get('duration',0)<1200 or not re.fullmatch(r'(?:1\s*сезон[ ,·-]*)?1\s*серия(?:[ ,·-]*(?:HD|Full\s*HD))?',suffix,re.I):continue
                note='Бесплатная 1-я серия · остальные уточнить'
            else:
                if cat!=4 or z.get('duration',0)<3600 or (suffix and not re.fullmatch(r'(?:полный фильм|HD|Full\s*HD|4K|официальный дубляж)(?:[ ,·|-]+(?:полный фильм|HD|Full\s*HD|4K|официальный дубляж))*',suffix,re.I)):continue
                note='Лицензированная публикация RUTUBE · озвучку уточнить'
            entry={}
            put(entry,t,y,tv,'rutube_foreign',links=[['RUTUBE','https://rutube.ru/video/'+vid+'/',True,note]])
            entry[k]['cardId']=id
            entry[k]['verified']=dt.date.today().isoformat()
            out[k]=entry[k]
            break
    return out

def mos_links(s):
    return list(dict.fromkeys(re.findall(r'href="(/cinema/films/[a-z0-9-]+/)"',s)))
def mosfilm(previous=None,state=None):
    previous=previous or {}; state=state if state is not None else {}
    urls=['https://www.mosfilm.ru/cinema/','https://www.mosfilm.ru/cinema/films/','https://www.mosfilm.ru/cinema/films/stalker/']
    pages=fetch_many(urls,get)
    if not any(pages):raise ValueError('Mosfilm unavailable')
    paths=list(dict.fromkeys(['/cinema/films/stalker/']+[p for s in pages if s for p in mos_links(s)]))
    # Prioritize the featured classic films, then related film pages.
    known=list(dict.fromkeys(paths+state.get('mosfilm_queue',[])))[:1600]
    # Keep a rolling official-site frontier. Always recheck a handful of featured films.
    cursor=int(state.get('mosfilm_cursor',0))%max(1,len(known))
    paths=list(dict.fromkeys(paths[:8]+[known[(cursor+i)%len(known)] for i in range(min(34,len(known)))]))
    state['mosfilm_cursor']=(cursor+34)%max(1,len(known))
    results=fetch_many(['https://www.mosfilm.ru'+p for p in paths],get)
    if sum(s is not None for s in results)<len(paths)*.65:raise ValueError('incomplete studio pages')
    o=dict(previous)
    state["mosfilm_queue"]=list(dict.fromkeys(known+[p for page in results if page for p in mos_links(page)]))[:1600]
    for path,s in zip(paths,results):
        if not s:continue
        t=re.search(r'<h1[^>]*class="[^"]*lead-movie__title[^"]*"[^>]*>(.*?)</h1>',s,re.S)
        y=re.search(r'Дата выхода:</span>\s*<span[^>]*>\s*((?:19|20)\d{2})',s)
        if not (t and y):continue
        t=clean(t[1]); y=y[1]
        if re.search(r'сериал|серийн|\bчасть\b|\bсерия\b',t,re.I):continue
        # The studio's film player explicitly distinguishes full film from trailers/accessible variants.
        mods=re.findall(r'<div class="modal-video-player" id="modal-movie-\d+".*?(?=<div class="modal-video-player__video")',s,re.S)
        links=[]
        for mod in mods:
            if re.search(r'Трейлер|тизер',mod,re.I):continue
            for tag in re.findall(r'<div[^>]*data-tab-src="[^"]+"[^>]*>',mod):
                if 'data-filter-name=' in tag:continue
                m=re.search(r'https://vk\.com/video_ext\.php\?oid=(-\d+)(?:&amp;|&)id=(\d+)',tag)
                if m:
                    url='https://vkvideo.ru/video'+m[1]+'_'+m[2]
                    link=['VK Видео',url,True,'Официальный фильм Мосфильма']
                    if link not in links:links.append(link)
        if len(links)==1:
            o.pop(key(t,y,0),None)
            put(o,t,y,0,'vk',links=links,newrow=row(t,y,0,'СССР' if int(y)<1992 else 'Россия','Кино',id='mosfilm-'+y+'-'+norm(t)))
        # Multiple distinct links may be numbered parts; don't guess their order.
    return o
def tvigle(previous=None):
    base='https://www.tvigle.ru'
    sources=[('/collection/free-movies/',0),('/collection/free-series/',1),('/collection/zarubezhnye/',0),('/collection/tureckie-serialy-na-russkom-yazyke/',1),('/collection/frantsuzskie/',0),('/collection/filmy-pro-liubov/',0),('/collection/kultovie-filmy/',0),('/collection/top-luchshikh-filmov/',0)]
    sources += [('/catalog/filmy/'+p+'/',0) for p in ('dramy','melodramy','komedii','detektivy','trillery','istoricheskie','artkhaus','biografiia','boeviki','kriminal','fantastika','prikliucheniia','semeinye-detskie','sport','voennye-i-politicheskie','dokumentalnye','fentezi','uzhasy-mistika')]
    sources += [('/catalog/serialy/'+p+'/',1) for p in ('detektivy','dramy','melodramy','komedii','doramy','istoricheskie','trillery','boeviki','kriminal-serial','fentezi-serial','prikliucheniia','fantastika-serial','uzhasymistika-serial')]
    pages=fetch_many([base+p for p,v in sources],get)
    if not pages[0] or not pages[1]:raise ValueError('missing free collection')
    o={}; removed=set()
    def products(a):
        if isinstance(a,dict):
            if all(k in a for k in ('name','slug','is_paid','release_year_start','countries','genres')):yield a
            else:
                for v in a.values():yield from products(v)
        elif isinstance(a,list):
            for v in a:yield from products(v)
    for (p,tv),page in zip(sources,pages):
        if not page:continue
        m=re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',page,re.S)
        if not m:continue
        j=json.loads(m[1]).get('props',{}).get('pageProps',{}).get('fallback',{})
        # Only product listings in the main category/collection; do not infer availability from ads.
        for k,v in j.items():
            if 'slider' in k.lower() or k in ('category','menu'):continue
            for a in products(v):
                if not re.fullmatch(r'[a-z0-9-]+',a['slug']):continue
                t=a['name'];y=a['release_year_start'];country=', '.join(a['countries'] or [])
                if a.get('is_paid') is True:removed.add((key(t,y,tv),base+'/video/'+a['slug']+'/'));continue
                if a.get('is_paid') is not False:continue
                if not isinstance(y,int) or not country or not 1900<=y<=2030 or re.search(r'\bсезон\s*\d|\bсерия\s*\d|трейлер',t,re.I):continue
                if all(c in ('Россия','СССР') for c in a['countries']):continue
                genre=', '.join(a['genres'] or [])
                poster=a.get('poster') or ''
                if not poster.startswith('https://photo.tvigle.ru/'):poster=''
                new=row(t,y,tv,country,genre,poster,a.get('imdb_rating') or '',id='tvigle-'+str(a['id']))
                put(o,t,y,tv,'tvigle',links=[['Tvigle',base+'/video/'+a['slug']+'/',True,'Бесплатные серии · остальные уточнить' if tv else 'Бесплатный фильм · по каталогу Tvigle']],newrow=new)
    if len(o)<15:raise ValueError('too few free titles')
    # Keep earlier observations from rotating lists, except a newly explicit paid flag.
    combined=dict(previous or {})
    for k,u in removed:
        if k in combined and any(v[1]==u for v in combined[k].get('links',[])):combined.pop(k,None)
    combined.update(o)
    return combined
def main():
    old=json.loads(OUT.read_text()) if OUT.exists() else {}
    sources=old.get('sources',{})
    archive=old.get('archive',{})
    state=old.get('scan_state',{})
    status=old.get('status',{})
    today=dt.date.today().isoformat()
    for group in sources.values():
        for k,v in group.items():
            if v.get('row'):archive[v['row'][0]]=v['row']
    for name,fn in [('rutube',lambda:rutube('--seed' in sys.argv)),('vk',lambda:mosfilm(sources.get('vk',{}),state)),('tvigle',lambda:tvigle(sources.get('tvigle',{}))),('rutube_foreign',lambda:foreign_rutube(sources.get('rutube_foreign',{}),state))]:
        try:
            a=fn()
            if name!='rutube_foreign' and len(a)<max(1,len(sources.get(name,{}))*.65):raise ValueError('incomplete source')
            sources[name]=a
            status[name]={'last_success':today,'state':'ok','titles':len(a)}
            print(name,len(a),'titles',flush=True)
        except Exception as e:
            status[name]={**status.get(name,{}),'state':'retained','last_attempt':today,'error':str(e)[:160]}
            print(name,'retained:',e,flush=True)
    if sources:
        active={v['row'][0] for group in sources.values() for v in group.values() if v.get('row')}
        o={'sources':sources,'archive':{k:v for k,v in archive.items() if k not in active},'updated':today if any(v.get('last_success')==today for v in status.values()) else old.get('updated',''),'status':status,'scan_state':state}
        tmp=OUT.with_suffix('.tmp');tmp.write_text(json.dumps(o,ensure_ascii=False,separators=(',',':')));tmp.replace(OUT)
if __name__=='__main__':main()
