#!/usr/bin/env python3
"""Public catalogue enrichment. Wikidata (CC0), TVmaze (CC BY-SA).
No credentials, paid API, downloads of video, or external runtime dependencies.
"""
import argparse, datetime as dt, html, json, pathlib, re, unicodedata, urllib.request, urllib.parse, time
ROOT=pathlib.Path(__file__).resolve().parent
HEAD={'User-Agent':'BonsoirOlga/2.0 (public non-commercial film catalogue; julialuckysova-stack.github.io/bonsoir-olga/)','Accept':'application/sparql-results+json'}
PREFIX='''PREFIX wd: <http://www.wikidata.org/entity/> PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> PREFIX schema: <http://schema.org/> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>'''
def get(url, timeout=100, headers=HEAD):
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=timeout) as response:
                return json.load(response)
        except Exception as e:
            print(f'Fetch failed ({attempt+1}): {type(e).__name__}',flush=True)
            if attempt==0:time.sleep(3)
    raise RuntimeError('Source unavailable')
def wd_query(tv, start, end):
    typ='Q5398426' if tv else 'Q11424'
    date='(wdt:P577|wdt:P580)' if tv else 'wdt:P577'
    q=PREFIX+f'''
SELECT ?film (SAMPLE(?ru) AS ?title) (SAMPLE(?en) AS ?original) (MIN(?year0) AS ?year) (GROUP_CONCAT(DISTINCT ?g;separator=", ") AS ?genres) (GROUP_CONCAT(DISTINCT ?co;separator=", ") AS ?countries) (SAMPLE(?desc) AS ?summary) (SAMPLE(?imdb) AS ?imdbId) (SAMPLE(?maze) AS ?mazeId) (SAMPLE(?poster0) AS ?poster) (SAMPLE(?article0) AS ?article) WHERE {{
?film wdt:P31 wd:{typ}; {date} ?candidate; {date} ?date; rdfs:label ?ru. FILTER(LANG(?ru)="ru") FILTER(?candidate >= "{start}T00:00:00Z"^^xsd:dateTime && ?candidate < "{end}T00:00:00Z"^^xsd:dateTime) BIND(YEAR(?date) AS ?year0)
OPTIONAL {{?film rdfs:label ?en. FILTER(LANG(?en)="en")}}
OPTIONAL {{?film schema:description ?desc. FILTER(LANG(?desc)="ru")}}
OPTIONAL {{?film wdt:P136/rdfs:label ?g. FILTER(LANG(?g)="ru")}}
OPTIONAL {{?film wdt:P495/rdfs:label ?co. FILTER(LANG(?co)="ru")}}
OPTIONAL {{?film wdt:P345 ?imdb.}}
OPTIONAL {{?film wdt:P8600 ?maze.}}
OPTIONAL {{?film wdt:P3383 ?poster0.}}
OPTIONAL {{?article0 schema:about ?film; schema:isPartOf <https://ru.wikipedia.org/>.}}
}} GROUP BY ?film HAVING (MIN(?date) >= "{start}T00:00:00Z"^^xsd:dateTime && MIN(?date) < "{end}T00:00:00Z"^^xsd:dateTime)'''
    urls=['https://qlever.cs.uni-freiburg.de/api/wikidata?','https://query.wikidata.org/sparql?']
    for url in urls:
        try:return get(url+urllib.parse.urlencode(dict(query=q,format='json')))['results']['bindings']
        except Exception:continue
    return []
def val(x,k):return x.get(k,{}).get('value','')
def norm(t):
    return ''.join(c for c in unicodedata.normalize('NFKC',str(t)).casefold().replace('ё','е') if c.isalnum())
def keys(x):
    y=str(x[2]); tv=int(x[6])
    return {(norm(t),y,tv) for t in (x[1],x[11]) if t}
def ru_country(s):
    return ', '.join(dict.fromkeys({'Республика Корея':'Южная Корея','Корейская Народно-Демократическая Республика':'КНДР','Соединённые Штаты Америки':'США','Соединённое Королевство Великобритании и Северной Ирландии':'Великобритания','Федеративная Республика Германия':'Германия','ФРГ':'Германия'}.get(t.strip(),t.strip()) for t in s.split(', ') if t.strip()))
GENRES=[
('Драма',r'драм|мыльная опера|теленовелла|drama'),('Комедия',r'комеди|ситком|юмор|сатир|comedy'),('Мелодрама',r'романтич|мелодрам|любов|romance'),
('Детектив',r'детектив|загадк|тайна|расследован|mystery'),('Триллер',r'триллер|саспенс|thriller'),('Боевик',r'боевик|экшен|боевых искусств|action'),
('Криминал',r'криминал|полицей|гангстер|crime'),('Приключения',r'приключен|adventure'),('Фантастика',r'научно-фантаст|кинофантаст|science-fiction|фантастический'),
('Фэнтези',r'фэнтези|fantasy'),('Исторический',r'историч|history'),('Документальный',r'документ|documentary'),('Биография',r'биограф'),('Военный',r'воен|war'),
('Ужасы',r'ужас|слэшер|зомби|horror'),('Семейный',r'семейн|детск|family|children'),('Мультфильмы',r'анимацион|мульт|animation'),('Аниме',r'аниме|anime'),
('Спорт',r'спорт|sport'),('Мюзикл',r'мюзикл|musical'),('Музыкальный',r'музыкальн|music'),('Вестерн',r'вестерн|western'),('Мистика',r'мистик|сверхъестествен|supernatural'),('Короткометражный',r'короткометраж'),('Эротика',r'эротик|порнограф')]
def genres(s,tv):
    found=[g for g,p in GENRES if re.search(p,s,re.I)]
    if not found: return 'Жанр не указан'
    if tv:found=['Мультсериалы' if g=='Мультфильмы' else g for g in found]
    return ', '.join(found)
def as_text(s):return html.unescape(re.sub(r'<[^>]+>',' ',s or '')).strip()
def convert(x,tv,maze,year_now):
    title=val(x,'title').strip(); orig=val(x,'original').strip(); c=ru_country(val(x,'countries'))
    y=val(x,'year')
    if not title or not y.isdigit() or int(y)>year_now or int(y)<1900 or not c or re.search(r'Россия|СССР|Российская империя',c):return None
    if not re.search(r'[А-Яа-яЁё]',title) and not orig: return None
    qid=val(x,'film').rsplit('/',1)[-1]
    if not re.fullmatch(r'Q\d+',qid):return None
    g=genres(val(x,'genres'),tv)
    if 'Эротика' in g or 'Короткометражный' in g:return None
    # Stable identity, source links explicitly separate from watch links.
    meta={'source':'Wikidata','qid':qid,'imdb':val(x,'imdbId')}
    desc=val(x,'summary')
    if desc:meta['descriptionKind']='Краткие сведения'
    image=''
    aurl=val(x,'article')
    if aurl.startswith('https://ru.wikipedia.org/wiki/'):meta['wiki']=aurl
    p=val(x,'poster')
    if 'commons.wikimedia.org/wiki/Special:FilePath/' in p:
        p=p.replace('http://','https://',1)
        image=p+'?width=320';meta['posterCredit']=p.replace('/Special:FilePath/','/File:')
    mid=val(x,'mazeId')
    t=maze.get(mid)
    if tv and mid:
        meta['mazeId']=mid
        meta['maze']='https://www.tvmaze.com/shows/'+mid
    if t:
        if t.get('image',{}):image=t['image'].get('medium','') or image
        if t.get('rating',{}).get('average'):meta['mazeRating']=t['rating']['average']
        if t.get('summary'):meta['summaryEn']=as_text(t['summary'])[:450]
        if t.get('url'):meta['maze']=t['url']
        if g=='Жанр не указан' and t.get('genres'):g=genres(', '.join(t['genres']),True)
    return ['wd'+qid,title,y,g,desc,'',int(tv),c,'',image,'',orig,None,meta]
def load_bindings(f):return json.load(open(f))['results']['bindings']
def read_base():
    s=(ROOT/'index.html').read_text();return json.JSONDecoder().raw_decode(s[s.index('data=[')+5:])[0]
def read_extra():
    p=ROOT/'catalogue-extra.js'
    if not p.exists():return []
    return json.JSONDecoder().raw_decode(p.read_text().split('=',1)[1].lstrip())[0]
def output(extra):
    p=ROOT/'catalogue-extra.js'; tmp=p.with_suffix('.tmp')
    tmp.write_text('window.OLGA_CATALOG = '+json.dumps(extra,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
    tmp.replace(p)
def keyset(rows):
    ks=set();ids=set();imdbs=set();mazes=set()
    for x in rows:
        ks.update(keys(x));ids.add(x[0])
        if len(x)>13 and isinstance(x[13],dict):
            if x[13].get('imdb'):imdbs.add(x[13]['imdb'])
            if x[13].get('mazeId'):mazes.add(x[13]['mazeId'])
    return ks,ids,imdbs,mazes
def add_unique(rows, new, n=None):
    ks,ids,imdbs,mazes=keyset(rows);out=[]
    for x in new:
        meta=x[13]; k=keys(x)
        if x[0] in ids or k&ks or (meta.get('imdb') and meta['imdb'] in imdbs) or (meta.get('mazeId') and meta['mazeId'] in mazes):continue
        out.append(x);ks.update(k);ids.add(x[0])
        if meta.get('imdb'):imdbs.add(meta['imdb'])
        if meta.get('mazeId'):mazes.add(meta['mazeId'])
        if n is not None and len(out)>=n:break
    return out
def quality(x):
    m=x[13]
    return (3*bool(x[9])+3*bool(m.get('summaryEn'))+2*bool(m.get('wiki'))+2*bool(x[4])+2*bool(x[11])+2*bool(m.get('imdb'))+3*(x[3]!='Жанр не указан')+int(x[2])//10-194)
def from_maze(t,year_now):
    p=t.get('premiered') or ''; title=(t.get('name') or '').strip()
    if not title or not re.match(r'^\d{4}-',p) or int(p[:4])>year_now or not t.get('id'):return None
    if t.get('type') not in ('Scripted','Animation','Documentary'):return None
    country=((t.get('network') or t.get('webChannel') or {}).get('country') or {}).get('name')
    if not country or country in ('Russia','Russian Federation'):return None
    c={'United States':'США','United Kingdom':'Великобритания','France':'Франция','Canada':'Канада','Germany':'Германия','Japan':'Япония','South Korea':'Южная Корея','Spain':'Испания','Italy':'Италия','Australia':'Австралия','Turkey':'Турция','China':'Китай','India':'Индия'}.get(country,country)
    g=genres(', '.join(t.get('genres') or [])+(' Documentary' if t.get('type')=='Documentary' else ''),True)
    meta={'source':'TVmaze','mazeId':str(t['id']),'maze':t.get('url'),'imdb':(t.get('externals') or {}).get('imdb') or '', 'summaryEn':as_text(t.get('summary'))[:450], 'mazeRating':(t.get('rating') or {}).get('average')}
    return ['tm'+str(t['id']),title,p[:4],g,'','',1,c,'',(t.get('image') or {}).get('medium') or '', '',title,None,meta]
def refresh_tv(year_now):
    # Recent premieres from public schedule endpoints; only new shows, not episodes of older shows.
    today=dt.date.today();out=[]
    for n in range(3):
        date=(today-dt.timedelta(days=n)).isoformat()
        for url in ('https://api.tvmaze.com/schedule/web?date='+date,'https://api.tvmaze.com/schedule?country=US&date='+date,'https://api.tvmaze.com/schedule?country=GB&date='+date):
            try:
                episodes=get(url,timeout=20,headers={'User-Agent':HEAD['User-Agent']})
                for ep in episodes:
                    if ep.get('season')!=1 or ep.get('number') not in (1,2):continue
                    t=ep.get('show') or ep.get('_embedded',{}).get('show')
                    if t:
                        x=from_maze(t,year_now)
                        if x:out.append(x)
            except Exception:continue
            time.sleep(.6)
    return out
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',action='store_true');parser.add_argument('--films');parser.add_argument('--series');parser.add_argument('--tv-dir')
    args=parser.parse_args();base=read_base();year_now=dt.date.today().year
    if args.seed:
        maze={}
        if args.tv_dir:
            for f in pathlib.Path(args.tv_dir).glob('*.json'):
                for x in json.load(open(f)):maze[str(x['id'])]=x
        series=[r for x in load_bindings(args.series) if (r:=convert(x,True,maze,year_now))]
        films=[r for x in load_bindings(args.films) if (r:=convert(x,False,maze,year_now))]
        series.sort(key=quality,reverse=True);films.sort(key=quality,reverse=True)
        s=add_unique(base,series)
        f=add_unique(base+s,films,max(0,25000-len(base)-len(s)))
        extra=f+s
        if len(base)+len(extra)<25000:
            more=[r for x in maze.values() if (r:=from_maze(x,year_now))]
            extra+=add_unique(base+extra,more,25000-len(base)-len(extra))
        assert len(base)+len(extra)==25000,(len(base),len(extra))
        output(extra); print('Seed:',len(base)+len(extra), 'new films:', len(f),'new series:',len(s),flush=True)
    else:
        extra=read_extra(); rows=base+extra
        latest=[]
        today=dt.date.today();start=(today-dt.timedelta(days=45)).isoformat();end=(today+dt.timedelta(days=1)).isoformat()
        for tv in (False,True):
            latest.extend(r for x in wd_query(tv,start,end) if (r:=convert(x,tv,{},year_now)))
        latest.extend(refresh_tv(year_now))
        latest.sort(key=lambda x:(int(x[2]),quality(x)))
        appended=add_unique(rows,latest)
        if appended:output(extra+appended)
        print(f'Catalogue: {len(rows)+len(appended)}; new: {len(appended)}',flush=True)
if __name__=='__main__':main()
