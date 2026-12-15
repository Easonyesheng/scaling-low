"""Bounded, read-only retrieval from public publisher RSS/Atom feeds."""
import concurrent.futures
import datetime as dt
from email.utils import parsedate_to_datetime
from html import unescape
import json
import re
from urllib.parse import urlsplit
import urllib.request
import xml.etree.ElementTree as ET

FEEDS=(
    ('OpenAI', 'https://openai.com/news/rss.xml'),
    ('Anthropic', 'https://www.anthropic.com/news/announcements'),
    ('Google DeepMind', 'https://deepmind.google/blog/rss.xml'),
    ('NIST', 'https://www.nist.gov/news-events/news/rss.xml'),
)
RISK = re.compile(r'\b(?:artificial intelligence|ai|machine learning|model|llm|agent|data cent(?:er|re))s?\b',re.I)
TOPIC = re.compile(r'\b(?:reliab\w*|calibrat\w*|robust\w*|risk\w*|safet\w*|audit\w*|evaluat\w*|oversight|govern\w*|assurance|electricity|energy|infrastruct\w*|mitigat\w*|monitor\w*|failure\w*)\b',re.I)
BLOCK = re.compile(r'\b(?:exploit\w*|weapon\w*|bioweapon\w*|ransomware|malware|jailbreak\w*|phishing|lawsuit|alleg\w*|suicid\w*|stock price)\b',re.I)

EVENT = re.compile(r'\b(?:flagship model|risk (?:report|assessment)|regulat\w*|public comment|recall|outage|construction pause|halt\w*|suspend\w*|system card)\b',re.I)
MODEL_RELEASE = re.compile(r'\b(?:flagship model|new model release)\b', re.I)

def is_research(label):
    return label.lower().startswith('arxiv ')

def eligible(label,title,facts):
    snippet=title+' '+facts
    if BLOCK.search(snippet):
        return False
    return bool((RISK.search(snippet) and TOPIC.search(snippet)) or
                (not is_research(label) and MODEL_RELEASE.search(snippet)))

def parse_anthropic(data,label,today,canon):
    """Read dated, same-origin news cards from Anthropic's public announcements."""
    html=data.decode('utf-8')
    cards=re.findall(r'<li\b[^>]*\bdata-listing-row="[^"]+"[^>]*>(.*?)</li>',html,re.S)
    if not cards:
        raise ValueError('anthropic_card_markup_missing')
    rows=[]
    for card in cards:
        link=re.search(r'<a\b[^>]*\bhref="(/news/[a-z0-9-]+)"',card)
        title=re.search(r'<h3\b[^>]*>(.*?)</h3>',card,re.S)
        excerpt=re.search(r'<p\b[^>]*>(.*?)</p>',card,re.S)
        stamp=re.search(r'<time\b[^>]*>(.*?)</time>',card,re.S)
        if not (link and title and excerpt and stamp):
            continue
        try:
            published=dt.datetime.strptime(clean(stamp[1]),'%b %d, %Y').date()
        except ValueError:
            continue
        headline,facts=clean(title[1]),clean(excerpt[1])
        u=canon('https://www.anthropic.com'+link[1])
        if u and 0<=(today-published).days<=4 and eligible(label,headline,facts):
            rows.append({'source':label,'url':u,'date':published.isoformat(),
                         'title':headline[:240],'excerpt':facts[:760]})
    return rows

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def clean(s):
    return ' '.join(unescape(re.sub(r'<[^>]{0,900}>',' ',s or '')).split())

def name(tag):
    return tag.rsplit('}',1)[-1].lower()

def day(text):
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError:
        try: return parsedate_to_datetime(text).date()
        except (ValueError,TypeError,OverflowError): return None

def parse(xml,label,today,canon):
    if re.search(br'<!\s*(?:doctype|entity)',xml,re.I):
        raise ValueError('unsafe_feed_format')
    tree=ET.fromstring(xml)
    if name(tree.tag) not in {'rss','feed','rdf'}:
        raise ValueError('not_a_feed')
    rows=[]
    for el in tree.iter():
        if name(el.tag) not in ('item','entry'):
            continue
        title=''; facts=''; link=''; dates=[]
        for field in el:
            key=name(field.tag); value=''.join(field.itertext()).strip()
            if key=='title': title=clean(value)
            if key in ('summary','description','content','encoded') and not facts: facts=clean(value)
            if key=='link' and field.get('rel','alternate')=='alternate': link=field.get('href') or value
            if key in ('pubdate','published','date','issued','updated'): dates.append((key,day(value)))
        published=next((v for k,v in dates if k!='updated' and v),None)
        if not published or not 0<=(today-published).days<=4 or not title:
            continue
        if link.startswith('http://arxiv.org/'):
            link='https://'+link.removeprefix('http://')
        clean_url=canon(link)
        if clean_url and not clean_url.startswith('https://x.com/') and eligible(label,title,facts):
            rows.append({'source':label,'url':clean_url,'date':published.isoformat(),
                         'title':title[:240],'excerpt':facts[:760]})
    return rows

def parse_arxiv_list(data,label,today,canon):
    # Use the public announcement date (the same date basis as the RSS).
    html=data.decode('utf-8')
    header=re.search(r'<h3>Showing new listings for ([^<]{1,48})</h3>',html)
    if not header:
        raise ValueError('arxiv_list_heading_missing')
    # arXiv uses an English month name.
    published=dt.datetime.strptime(header[1],'%A, %d %B %Y').date()
    if not 0<=(today-published).days<=4:
        return []
    first=re.search(r'<h3>New submissions \(showing [^<]{1,70}\)</h3>(.*?)(?=<h3>|</dl>)',html,re.S)
    if not first:
        return []
    rows=[]
    for material in re.finditer(r'<dt>(.*?)</dt>\s*<dd>(.*?)</dd>',first[1],re.S):
        raw=re.search(r'href\s*=\s*["\'](/abs/\d{4}\.\d{5})["\']',material[1])
        title=re.search(r'<div class=["\']list-title mathjax["\']>\s*<span[^>]*>Title:</span>(.*?)</div>',material[2],re.S)
        abstract=re.search(r'<p class=["\']mathjax["\']>(.*?)</p>',material[2],re.S)
        if not (raw and title and abstract):
            continue
        url=canon('https://arxiv.org'+raw[1])
        headline,facts=clean(title[1]),clean(abstract[1])
        snippet=headline+' '+facts
        if url and RISK.search(snippet) and TOPIC.search(snippet) and not BLOCK.search(snippet):
            rows.append({'source':label,'url':url,'date':published.isoformat(),
                         'title':headline[:240],'excerpt':facts[:760]})
    return rows


def collect(today,canon,feeds=FEEDS):
    def get(item, listing=False):
        label,url=item
        html_source=listing or label=='Anthropic'
        parser=parse_arxiv_list if listing else parse_anthropic if label=='Anthropic' else parse
        req=urllib.request.Request(url,headers={'Accept':('text/html' if html_source else 'application/rss+xml, application/atom+xml, text/xml, application/xml'),
                                                 'Accept-Encoding':'identity','User-Agent':'ScalingLowFeedReader/1.0'})
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        try:
            with opener.open(req,timeout=10) as res:
                data=res.read(2_000_001)
            if len(data)>2_000_000: return False,[]
            return True,parser(data,label,today,canon)
        except (OSError,ValueError,ET.ParseError): return False,[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(feeds)) as pool:
        results=list(pool.map(get,feeds))
    unique={}
    for ok,items in results:
        for a in items:
            unique.setdefault(a['url'],a)
    return sum(ok for ok,_ in results),list(unique.values())

def load_editorial_watch(path, today, canon):
    """A versioned, reviewed queue; never admit arbitrary social links from feeds."""
    if not path.exists():
        return []
    if path.stat().st_size > 16000:
        raise ValueError('editorial_watch_too_large')
    items=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(items,list) or len(items)>12:
        raise ValueError('editorial_watch_schema')
    rows=[]
    for item in items:
        try:
            u=canon(item['url'])
            support=urlsplit(item.get('coverage',''))
            published=dt.date.fromisoformat(item['date'])
            title,facts=item['title'],item['excerpt']
            kind=item['type']
            if (kind=='public_claim' and u and u.startswith('https://x.com/')
                and support.scheme=='https' and support.hostname in
                {'tech.ifeng.com','finance.sina.com.cn','www.toolai.io'}):
                publisher='Author post on X'
            elif kind=='official_release' and u and u.startswith('https://api-docs.deepseek.com/updates#'):
                publisher='DeepSeek'
            else:
                raise ValueError('editorial_watch_source')
            if (not isinstance(title,str) or not 1<=len(title)<=240
                or not isinstance(facts,str) or not 1<=len(facts)<=760):
                raise ValueError('editorial_watch_entry')
        except (KeyError,TypeError,AttributeError) as err:
            raise ValueError('editorial_watch_entry') from err
        if 0<=(today-published).days<=4:
            rows.append({'source':publisher,'url':u,'date':published.isoformat(),
                         'title':title,'excerpt':facts,'editorial_watch':kind})
    return rows


def select(query,rows):
    keys={x for x in re.findall(r'[a-z][a-z0-9-]{3,}',query.lower())
          if x not in {'find','recent','news','latest','from','with','about','published','risk'}}
    def score(item):
        words=set(re.findall(r'[a-z][a-z0-9-]{3,}',(item['title']+' '+item['excerpt']).lower()))
        return (len(words&keys),item['date'],item['url'])
    events=[item for item in rows if not is_research(item['source'])]
    if events:
        def event_score(item):
            return (bool(item.get('editorial_watch')), bool(EVENT.search(item['title']+' '+item['excerpt'])), item['date'], score(item)[0])
        # Keep the search query relevant within the event lane, not across lanes.
        # The novelty check runs before selection; do not bury events under preprints.
        return sorted(events,key=event_score,reverse=True)[:10]
    return []
