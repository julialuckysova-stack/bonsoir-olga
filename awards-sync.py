"""CC0 award data from Wikidata; preserve the last good daily snapshot."""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path
CATEGORIES = {
'Q102427':['oscar','Лучший фильм'], 'Q105304':['oscar','Лучший международный фильм'], 'Q106800':['oscar','Лучший анимационный фильм'],
'Q1011509':['globe','Лучший драматический фильм'], 'Q670282':['globe','Лучший фильм — комедия или мюзикл'], 'Q1255198':['globe','Лучший драматический сериал'], 'Q596294':['globe','Лучший комедийный сериал'],
'Q989438':['emmy','Лучший драматический сериал'], 'Q2110156':['emmy','Лучший комедийный сериал'],
'Q139184':['bafta','Лучший фильм'], 'Q645595':['cesar','Лучший фильм'],
'Q179808':['cannes','Золотая пальмовая ветвь'], 'Q209459':['venice','Золотой лев'], 'Q154590':['berlin','Золотой медведь'],
'Q922299':['critics','Лучший фильм'], 'Q3002949':['critics','Лучший драматический сериал'],
'Q3774974':['sundance','Гран-при жюри — драма США'], 'Q969394':['sundance','Гран-при жюри — мировая драма']}
EVENTS={'Q19020':'oscar','Q16913666':'oscar','Q1011547':'globe','Q1044427':'emmy','Q732997':'bafta','Q42369':'cannes','Q49024':'venice','Q130871':'berlin','Q7585305':'critics','Q189887':'sundance'}
# The César series has separate annual instances; resolve exact entity from its label or known article.
# QLever is a public mirror of the same CC0 Wikidata dataset. Use it if
# Wikidata Query Service is overloaded, without hammering a rate-limited service.
PREFIXES = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX ps: <http://www.wikidata.org/prop/statement/>
PREFIX psv: <http://www.wikidata.org/prop/statement/value/>
PREFIX pq: <http://www.wikidata.org/prop/qualifier/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX schema: <http://schema.org/>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""
ENDPOINTS = ('https://query.wikidata.org/sparql?', 'https://qlever.cs.uni-freiburg.de/api/wikidata?')
blocked = set()
prefer_mirror = False
def query(q):
 global prefer_mirror
 errors=[]
 order = (1,0) if prefer_mirror else (0,1)
 for idx in order:
  if idx in blocked: continue
  try:
   u=ENDPOINTS[idx]+urllib.parse.urlencode({'query':PREFIXES+q,'format':'json'})
   req=urllib.request.Request(u,headers={'User-Agent':'BonsoirOlga/1.0 (personal noncommercial cinema catalogue; daily refresh)','Accept':'application/sparql-results+json'})
   with urllib.request.urlopen(req,timeout=45) as r: rows=json.load(r)['results']['bindings']
   if not isinstance(rows,list): raise ValueError('invalid result')
   prefer_mirror = idx == 1
   return rows
  except Exception as e:
   errors.append(str(e))
   if getattr(e,'code',None)==429: blocked.add(idx)
   if idx==0: prefer_mirror=True
 raise RuntimeError('Wikidata and public mirror unavailable: '+'; '.join(errors))
def val(b,k): return b.get(k,{}).get('value','')
def qid(s): return s.rsplit('/',1)[-1]
def yr(s):
 m=re.match(r'^([0-9]{4})-',s)
 return int(m[1]) if m else None
def records(path):
 raw=path.read_text().strip()
 return json.loads(raw[raw.index('['):raw.rindex(']')+1])
def category_rows():
 # Use a compact indexed statement query; join to the very large local catalogue.
 folder=Path(__file__).parent
 titles={}
 for x in records(folder/'catalogue-extra.js'):
  m=x[13] if len(x)>13 and isinstance(x[13],dict) else {}
  k=m.get('qid') or (x[0][2:] if str(x[0]).startswith('wdQ') else '')
  if k: titles[k]=(x[1],x[11] or x[1],x[2],m.get('imdb',''))
 # Some original titles have no Wikidata ID; the browser matches by IMDb or title/year.
 out={}
 for group in [list(CATEGORIES)[:9],list(CATEGORIES)[9:]]:
  values=' '.join('wd:'+x for x in group)
  q='''SELECT ?film ?award ?kind WHERE { VALUES ?award { '''+values+''' }
  { ?film wdt:P166 ?award BIND("winner" AS ?kind) }
  UNION { ?film wdt:P1411 ?award BIND("nominee" AS ?kind) } }'''
  rows=query(q)
  if not rows: raise ValueError('empty award response')
  for b in rows:
   film=qid(val(b,'film')); award=qid(val(b,'award')); kind=val(b,'kind')
   if film not in titles: continue
   title,en,release,imdb=titles[film]
   key=(film,award,kind)
   out[key]={'qid':film,'imdb':imdb,'award':award,'kind':kind,'year':None,'release':int(release) if str(release).isdigit() else None,'title':title,'original':en}
 # Winners supersede nominations of the same work in the same category.
 return [a for k,a in out.items() if a['kind']=='winner' or (a['qid'],a['award'],'winner') not in out]
def add_award_years(rows, bindings=None):
 if bindings is None:
  q='''SELECT ?film ?award ?when WHERE {
 VALUES ?award { '''+' '.join('wd:'+x for x in CATEGORIES)+''' }
 ?film wdt:P166 ?award; p:P166 ?s. ?s ps:P166 ?award; pq:P585 ?when.
 }'''
  bindings=query(q)
 years={}
 for b in bindings:
  year=yr(val(b,'when'))
  if year:years.setdefault((qid(val(b,'film')),qid(val(b,'award'))),set()).add(year)
 result=[]
 for r in rows:
  ys=years.get((r['qid'],r['award'])) if r['kind']=='winner' else None
  if ys: result.extend(dict(r,year=y) for y in sorted(ys,reverse=True))
  else: result.append(r)
 return list({(r['qid'] or r['title'],r['award'],r['kind'],r['year']):r for r in result}.values())
def event_rows():
 q='''SELECT DISTINCT ?event ?series ?start ?end ?en ?ru WHERE {
 { VALUES ?series { '''+' '.join('wd:'+x for x in EVENTS)+''' } }
 UNION { ?article schema:about ?series; schema:isPartOf <https://en.wikipedia.org/>; schema:name "César Awards". }
 { ?event wdt:P31 ?series } UNION { ?event wdt:P179 ?series }
 { ?event p:P580/psv:P580 ?v } UNION { ?event p:P585/psv:P585 ?v }
 ?v wikibase:timeValue ?start; wikibase:timePrecision ?precision. FILTER(?precision>=11)
 FILTER(?start >= "2026-01-01T00:00:00Z"^^xsd:dateTime)
 OPTIONAL {?event wdt:P582 ?end}
 OPTIONAL {?event rdfs:label ?en FILTER(LANG(?en)="en")}
 OPTIONAL {?event rdfs:label ?ru FILTER(LANG(?ru)="ru")}
 }'''
 out={}
 for b in query(q):
  date=val(b,'start')[:10]; title=val(b,'ru') or val(b,'en'); key=qid(val(b,'event'))
  if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date) or not title: continue
  out[key]={'qid':key,'group':EVENTS.get(qid(val(b,'series')),'cesar'),'date':date,'end':val(b,'end')[:10],'title':title}
 return sorted(out.values(),key=lambda x:x['date'])
from html.parser import HTMLParser
import unicodedata
CRITICS_URL="https://en.wikipedia.org/wiki/Critics%27_Choice_Movie_Award_for_Best_Picture"
class CriticsTable(HTMLParser):
 def __init__(self):
  super().__init__(convert_charrefs=True); self.tables=0; self.enabled=False; self.row=None; self.cell=None; self.year=None; self.result=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='table':
   if not self.tables: self.enabled='wikitable' in a.get('class','');self.year=None
   self.tables+=1
  if not self.enabled or self.tables!=1:return
  if tag=='tr':self.row=[]
  if tag in ('td','th') and self.row is not None:self.cell={'tag':tag,'text':'','links':[],'highlight':'faeb86' in (a.get('style','')+a.get('bgcolor','')).lower()}
  if tag=='a' and self.cell is not None:
   href=a.get('href','')
   if '/wiki/' in href and not href.startswith('#'):self.cell['links'].append((href,a.get('title','')))
 def handle_data(self,data):
  if self.cell is not None:self.cell['text']+=data
 def handle_endtag(self,tag):
  if tag in ('td','th') and self.cell is not None and self.row is not None:
   self.row.append(self.cell);self.cell=None
  if tag=='tr' and self.row:
   th=[x for x in self.row if x['tag']=='th'];td=[x for x in self.row if x['tag']=='td']
   if th:
    m=re.match(r'\s*(19\d{2}|20\d{2})\b',th[0]['text'])
    if m:self.year=int(m[1])
   if self.year and len(td)>=2 and td[0]['links'] and td[0]['highlight']:
    title=td[0]['text'].strip();href,article=td[0]['links'][0]
    if title and len(title)<150:
     self.result.append((self.year,title,urllib.parse.urljoin(CRITICS_URL,href)))
   self.row=None;self.cell=None
  if tag=='table':
   self.tables=max(0,self.tables-1)
   if not self.tables:self.enabled=False
def critics_rows(html_text=None):
 if html_text is None:
  req=urllib.request.Request(CRITICS_URL,headers={'User-Agent':'BonsoirOlga/1.0 (personal film catalogue)'})
  with urllib.request.urlopen(req,timeout=30) as r: html_text=r.read().decode('utf-8')
 p=CriticsTable();p.feed(html_text)
 rows=[]
 for y,t,url in p.result:
  if y>datetime.now(timezone.utc).year:continue
  rows.append({'qid':'','imdb':'','award':'Q922299','kind':'winner','year':None,'release':y,'title':t,'original':t,'wiki':url,'source':'Wikipedia · CC BY-SA'})
 if len(rows)<20:raise ValueError('Critics table changed')
 return rows

def main():
 path=Path(__file__).with_name('awards.json'); old={}
 if path.exists(): old=json.loads(path.read_text())
 now=datetime.now(timezone.utc).isoformat()
 try:
  rows=category_rows()
  try:
   critics=critics_rows(); rows=[r for r in rows if not (r['award']=='Q922299' and r['kind']=='winner')]+critics
  except Exception as e: print('Critics archive preserved:',e,file=sys.stderr); rows += [r for r in old.get('rows',[]) if r.get('source')=='Wikipedia · CC BY-SA']
  if len(rows)<30: raise ValueError('too few award records')
  # A partial service response must not wipe a large existing group.
  for key in CATEGORIES:
   prev=[r for r in old.get('rows',[]) if r['award']==key]
   cur=[r for r in rows if r['award']==key]
   if prev and len(cur)<len(prev)*.7: rows=[r for r in rows if r['award']!=key]+prev
  try: rows=add_award_years(rows)
  except Exception as e: print('Award years unavailable:',e,file=sys.stderr)
  rows.sort(key=lambda x:(-(x['year'] or x['release'] or 0),x['title'],x['award'],x['kind']))
  old.update(rows=rows,updated=now)
 except Exception as e:
  print('Awards refresh preserved:',e,file=sys.stderr)
  if not old.get('rows'): raise
 # Persist award refresh even if the ceremony endpoint is slow.
 old.update(source='Wikidata · CC0; Wikipedia · CC BY-SA (Critics Choice)',categories=CATEGORIES)
 tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(old,ensure_ascii=False,separators=(',',':'))); tmp.replace(path)
 try:
  events=event_rows()
  if events: old.update(events=events,eventsUpdated=now)
 except Exception as e: print('Calendar preserved:',e,file=sys.stderr)
 old.update(source='Wikidata · CC0; Wikipedia · CC BY-SA (Critics Choice)',categories=CATEGORIES)
 tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(old,ensure_ascii=False,separators=(',',':'))); tmp.replace(path)
 print(len(old['rows']),'award records;',len(old.get('events',[])),'events')
if __name__=='__main__': main()
