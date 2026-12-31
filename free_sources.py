#!/usr/bin/env python3
"""Refresh free viewing metadata only, from rights-holder and licensed service pages.
No video streams are requested; source failure leaves the last successful listing intact.
"""
import json,re,html,unicodedata,urllib.request as R,urllib.parse as U,concurrent.futures as C,pathlib,datetime as dt,sys
from html.parser import HTMLParser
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
    size=72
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
class WinkLinks(HTMLParser):
    """Extract links from the official catalogue; never construct slug URLs."""
    def __init__(self):
        super().__init__(convert_charrefs=True); self.current=None; self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':
            href=dict(attrs).get('href','')
            self.current=[href,[]] if re.fullmatch(r'(?:https://wink\.ru)?/(?:movies|series|seasons)/[a-z0-9-]+/?',href) else None
    def handle_data(self,data):
        if self.current:self.current[1].append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.current:
            self.links.append((U.urljoin('https://wink.ru',self.current[0]),' '.join(' '.join(self.current[1]).split())))
            self.current=None

def wink(previous,state):
    """Only free-labelled title/year cards in official movie collections.
    Match catalogue titles exactly and recheck rotating direct pages."""
    pages=fetch_many(['https://wink.ru/collections/besplatnye-filmy','https://wink.ru/collections/luchshie-zarubezhnye-filmy','https://wink.ru/collections/zarubezhnye-filmy'],get)
    if not any(pages):raise ValueError('Wink unavailable')
    found={}
    for page in pages:
        if not page:continue
        parser=WinkLinks();parser.feed(page)
        for url,label in parser.links:
            if '/movies/' not in url:continue
            m=re.fullmatch(r'(?:\d{1,2}[.,]\d\s+)?(.+?)\s+((?:19|20)\d{2})\s*,\s*\d+\s*мин\s+Бесплатно',label,re.I)
            if m and len(m[1])>=2:found[key(m[1],m[2],0)]=(m[1],m[2],url)
    if not found:raise ValueError('No explicit free labels recognized')
    old=dict(previous or {})
    ordered=list(found);cursor=int(state.get('wink_cursor',0))%len(ordered)
    selected=list(dict.fromkeys([k for k in ordered if k not in old][:24]+[ordered[(cursor+i)%len(ordered)] for i in range(min(25,len(ordered)))]))
    state['wink_cursor']=(cursor+25)%len(ordered)
    oldkeys=sorted(old);offset=int(state.get('wink_recheck',0))%max(1,len(oldkeys))
    for k in [oldkeys[(offset+i)%len(oldkeys)] for i in range(min(15,len(oldkeys)))]:
        entry=old[k]
        if k not in found and entry.get('links'):
            found[k]=(entry['title'],entry['year'],entry['links'][0][1])
        if k in found and k not in selected:selected.append(k)
    state['wink_recheck']=(offset+15)%max(1,len(oldkeys))
    for k,page in zip(selected,fetch_many([found[k][2] for k in selected],get)):
        if not page:continue
        t,y,url=found[k]
        # Verify the actual detail page, not just a generic free-trial advert.
        h=re.search(r'<h1\b[^>]*>(.*?)</h1>',page,re.I|re.S)
        if not h or norm(t) not in norm(clean(h[1])) or str(y) not in clean(h[1]):continue
        btns=[clean(v) for v in re.findall(r'<(?:button|a)\b[^>]*>(.*?)</(?:button|a)>',page,re.I|re.S)]
        if any(norm(v)=='смотретьбесплатно' for v in btns):
            entry={};put(entry,t,y,0,'wink',links=[['Wink',url,True,'Бесплатно по карточке Wink']])
            entry[k]['verified']=dt.date.today().isoformat()
            if old.get(k,{}).get('original'):entry[k]['original']=old[k]['original']
            if old.get(k,{}).get('row'):entry[k]['row']=old[k]['row']
            old[k]=entry[k]
        elif any(re.search(r'по подписке|купить|оформить подписку',v,re.I) for v in btns):
            old.pop(k,None)
    return old


def wink_series(previous,state):
    """Discover first-season links only when episode one is explicitly free."""
    urls=['https://wink.ru/collections/besplatnye-serialy','https://wink.ru/collections/zarubezhnye-serialy']
    pages=fetch_many(urls,get)
    found={}
    for page in pages:
        if not page:continue
        parser=WinkLinks();parser.feed(page)
        for url,label in parser.links:
            if '/series/' not in url and not re.search(r'/seasons/[^/]+-sezon-1-',url):continue
            m=re.fullmatch(r'(?:\d{1,2}[.,]\d\s+)?(.+?)\s*((?:19|20)\d{2})(?:\s+Бесплатно)?',label,re.I)
            if m and len(m[1].strip())>=3:found[key(m[1].strip(),m[2],1)]=(m[1].strip(),m[2],url)
    old=dict(previous or {})
    oldkeys=sorted(old);offset=int(state.get('wink_series_recheck',0))%max(1,len(oldkeys))
    todo={}
    for k in [oldkeys[(offset+i)%len(oldkeys)] for i in range(min(12,len(oldkeys)))]:
        entry=old[k]
        if entry.get('links'):todo[k]=(entry['title'],entry['year'],entry['links'][0][1])
    state['wink_series_recheck']=(offset+12)%max(1,len(oldkeys))
    keys=list(found);cursor=int(state.get('wink_series_cursor',0))%max(1,len(keys))
    for k in [keys[(cursor+i)%len(keys)] for i in range(min(20,len(keys)))]:
        if k not in old:todo[k]=found[k]
    state['wink_series_cursor']=(cursor+20)%max(1,len(keys))
    if not todo:raise ValueError('No series links recognized')
    for (k,(t,y,url)),page in zip(todo.items(),fetch_many([v[2] for v in todo.values()],get)):
        if not page:continue
        h=re.search(r'<h1\b[^>]*>(.*?)</h1>',page,re.I|re.S)
        if not h or norm(t) not in norm(clean(h[1])) or str(y) not in clean(h[1]):continue
        text=norm(html.unescape(re.sub(r'<[^>]+>',' ',page)))
        explicit=norm(t)+'сезон1серия1бесплатно'
        if explicit in text:
            entry={};put(entry,t,y,1,'wink_series',links=[['Wink',url,True,'1-я серия отмечена бесплатной · остальные уточнить']])
            entry[k]['verified']=dt.date.today().isoformat()
            for field in ('row','original'):
                if old.get(k,{}).get(field):entry[k][field]=old[k][field]
            old[k]=entry[k]
        elif norm(t)+'сезон1серия1' in text:
            # First episode is listed but no longer explicitly marked free.
            old.pop(k,None)
    return old

def main():
    old=json.loads(OUT.read_text()) if OUT.exists() else {}
    sources=old.get('sources',{})
    archive=old.get('archive',{})
    state=old.get('scan_state',{})
    status=old.get('status',{})
    today=dt.date.today().isoformat()
    # Removed providers must not reappear after a refresh. Preserve saved title IDs.
    for entry in sources.pop('tvigle',{}).values():
        if entry.get('row'):
            r=entry['row'];r[9]='' if 'tvigle.ru' in str(r[9]).lower() else r[9];r[13]={**(r[13] or {}),'source':'Ранее добавлено в каталог'};archive[r[0]]=r
    status.pop('tvigle',None)
    for group in sources.values():
        for k,v in group.items():
            if v.get('row'):archive[v['row'][0]]=v['row']
    for name,fn in [('rutube',lambda:rutube('--seed' in sys.argv)),('vk',lambda:mosfilm(sources.get('vk',{}),state)),('wink',lambda:wink(sources.get('wink',{}),state)),('wink_series',lambda:wink_series(sources.get('wink_series',{}),state)),('rutube_foreign',lambda:foreign_rutube(sources.get('rutube_foreign',{}),state))]:
        try:
            a=fn()
            if name not in ('rutube_foreign','wink','wink_series') and len(a)<max(1,len(sources.get(name,{}))*.65):raise ValueError('incomplete source')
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
