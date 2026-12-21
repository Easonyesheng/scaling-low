"""Import public numeric chart facts only; never run upstream scripts or copy their prose/assets."""
import argparse,csv,io,json,math,re
from html import unescape
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
AREAS={
 'AI use and adoption':'adoption','AI evaluations':'capability',
 'Computing and energy':'compute','Software development':'software',
 'Research and publishing':'science','Jobs and pay':'work','Education':'education',
 'Health':'health','Law and public services':'institutions',
 'Economy and markets':'economy','Media and culture':'culture','Web traffic and searches':'attention',
}
DATE=re.compile(r'(?:18|19|20)\d\d-(?:0[1-9]|1[0-2])')
ROW=re.compile(r'^\| \[(.*)\]\(metrics/[A-Za-z0-9_-]+\.md\) \| \[([^\]]*)\]\(https://singularity-index\.org/\?chart=([A-Za-z0-9_-]+)\) \|$')
FEATURED=['pdf74','ophnfb','null_hire','master_51','review_115','master_119','master_66','review_70','master_128','gh_global','traffic_wikipedia','master_64']
LEVELS={'construction':'pdf74','productivity':'ophnfb','hiring':'null_hire'}
PUBLICATIONS={
 'millennium_solved':'claims','spf_rgdp10':'survey','spf_prod10':'survey',
 'master_68':'estimate','review_70':'estimate','master_358':'estimate',
 'series_49':'compiled','review_3':'estimate','review_6':'compiled',
}
STATUS={'estimate','proxy','partial','forecast','snapshot','reported','revised','preliminary','projection'}


def clean_url(value):
    if not isinstance(value,str):return None
    u=urlsplit(value)
    return value if u.scheme=='https' and u.hostname and not u.username and not u.password else None


def compile_catalog(html,readme,review,translations,independent):
    jd=json.JSONDecoder()
    db=jd.raw_decode(html.split('const db=',1)[1])[0]
    other=jd.raw_decode(html[re.search(r'\bfinishGallery\(\s*(\{)',html).start(1):])[0]
    complete={v['k']:v|other.get(v['k'],{}) for v in db['catalog']}
    entries={}
    topic=None
    for line in readme.splitlines():
        if line.startswith('## '):topic=AREAS.get(line[3:].strip())
        x=ROW.match(line)
        if x:
            if not topic or x[3] in entries: raise ValueError('catalog rows not unique')
            entries[x[3]]=(topic,unescape(x[1]),x[2])
    upstream={r['ID'] for r in csv.DictReader(io.StringIO(review)) if r['In gallery']=='1'}
    if set(entries)!=upstream or upstream!=set(complete) or upstream!=set(translations):
        raise ValueError('source chart IDs or bilingual index disagree')
    issued=db['checked'][:10]
    facts={}
    for chart,(group,en,frequency) in entries.items():
        v=complete[chart]
        periods,levels=v['data']
        if not periods and v.get('feed') in db['series']:
            feed={p:n for p,n in db['series'][v['feed']].items() if v['plotStart']<=p<=v['plotEnd']}
            periods,levels=zip(*sorted(feed.items()))
        if len(periods)!=len(levels) or len(periods)!=len(set(periods)) or len(periods)<2:raise ValueError(chart)
        if not all(DATE.fullmatch(p) and math.isfinite(n) for p,n in zip(periods,levels)):raise ValueError(chart)
        data=dict(zip(periods,levels)); flag={}
        sp=v.get('supplement') or {}
        if DATE.fullmatch(sp.get('period','')) and isinstance(sp.get('value'),(int,float)) and sp.get('kind') in STATUS:
            data[sp['period']]=sp['value']
            flag[sp['period']]=sp['kind']
        for p in (v.get('partial') or []):
            if p in data:flag[p]='partial'
        for p in (v.get('approximateDates') or []):
            if p in data and p not in flag:flag[p]='estimate'
        if chart=='steam' and v.get('yearToDate'):
            x=v['yearToDate']; p=str(x['year'])+'-01'; data[p]=x['count'];flag[p]='partial'
        if chart in LEVELS.values():
            k=next(k for k,val in LEVELS.items() if val==chart)
            for p,n in independent[k]:data[p]=n;flag.pop(p,None)
            if chart=='pdf74':flag[max(p for p,_ in independent[k])]='preliminary'
        fmt=v.get('review',{}).get('view') or 'line'
        intervals={}
        for p,x in (v.get('review',{}).get('intervals') or {}).items():
            if p in data and all(isinstance(x.get(k),(int,float)) for k in ('low','high')):
                intervals[p]=[x['low'],x['high']]
        src=clean_url(v.get('url'))
        if not src: raise ValueError('unusable original source: '+chart)
        points=[[p,n,flag[p]] if p in flag else [p,n] for p,n in sorted(data.items())]
        row={"id":chart,"group":group,"title":[en,translations[chart]],"unit":v['unit'],"frequency":v['f'],"periodLabel":frequency,
             "publisher":v['src'],"source":src,"points":points}
        direct=clean_url(v.get('ref'))
        if direct and direct!=src:row['reference']=direct
        if chart in LEVELS.values():row['directFrom']='2014-01'
        if v.get('eval') and 'epoch.ai' in src:
            row['credit']='https://epoch.ai/benchmarks/use-this-data#licensing'
        if v.get('approx') or chart in PUBLICATIONS:
            row['character']=PUBLICATIONS.get(chart,'estimate')
        if breaks:=sorted(set((v.get('breaks') or [])+([v['breakBefore']] if v.get('breakBefore') else []))):
            row['breaks']=[p for p in breaks if isinstance(p,str) and DATE.fullmatch(p)]
        if intervals:row['intervals']=intervals
        if fmt=='step' or v.get('record') or v.get('milestones'):row['style']='step'
        if v.get('logScale') and all(n>0 for n in data.values()):row['log']=True
        facts[chart]=row
    rest=sorted((k for k in facts if k not in FEATURED),key=lambda k:(facts[k]['group'],facts[k]['title'][0].casefold()))
    return {"schema":1,"publishedThrough":issued,"charts":[facts[k] for k in FEATURED+rest]}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--html',required=True)
    parser.add_argument('--readme',required=True)
    parser.add_argument('--review',required=True)
    a=parser.parse_args()
    read=lambda p:Path(p).read_text(encoding='utf-8-sig')
    localized=dict(line.split('|',1) for line in read(ROOT/'tools/observatory-titles.zh').splitlines() if line)
    result=compile_catalog(read(a.html),read(a.readme),read(a.review),localized,json.loads(read(ROOT/'signals.json'))['series'])
    p=ROOT/'atlas-data/observatory.json'
    p.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n',encoding='utf-8')
    print(len(result['charts']),sum(len(v['points']) for v in result['charts']),p.stat().st_size)
