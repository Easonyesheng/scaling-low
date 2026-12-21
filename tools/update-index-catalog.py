"""Regenerate only the linked public chart catalog in index.html."""
import argparse
import collections
import csv
import html
import io
import re
from pathlib import Path
from urllib.request import urlopen

readme_url='https://raw.githubusercontent.com/macrogrants/singularity-index/main/README.md'
csv_url='https://singularity-index.org/chart-review.csv'
root=Path(__file__).resolve().parents[1]
categories={
 'AI use and adoption':'AI 使用与普及','AI evaluations':'AI 能力评估',
 'Computing and energy':'算力与能源','Software development':'软件开发',
 'Research and publishing':'科研与出版','Jobs and pay':'就业与薪酬',
 'Education':'教育','Health':'医疗健康','Law and public services':'法律与公共服务',
 'Economy and markets':'经济与市场','Media and culture':'媒体与文化',
 'Web traffic and searches':'网络流量与搜索','Weekend activity':'周末活动',
}
row_pattern=re.compile(r'^\| \[(.*)\]\(metrics/[A-Za-z0-9_-]+\.md\) \| \[([^\]]*)\]\(https://singularity-index\.org/\?chart=([A-Za-z0-9_-]+)\) \|$')


def read(path,url):
    if path:
        return Path(path).read_text(encoding='utf-8-sig')
    with urlopen(url, timeout=20) as f:
        raw=f.read(1_000_001)
    if len(raw)>1_000_000:
        raise ValueError('oversized catalog source')
    return raw.decode('utf-8-sig')


def generate(readme,review):
    data=collections.defaultdict(list)
    topic=None
    for line in readme.splitlines():
        if line.startswith('## '):
            topic=line[3:].strip()
        row=row_pattern.match(line)
        if row:
            if topic not in categories:
                raise ValueError(f'unmapped topic: {topic}')
            data[topic].append(row.groups())
    chart_ids=[item[2] for rows in data.values() for item in rows]
    distinct=set(chart_ids)
    review_rows=list(csv.DictReader(io.StringIO(review)))
    gallery={r['ID'] for r in review_rows if r['In gallery']=='1'}
    if len(chart_ids)!=len(distinct) or distinct!=gallery or len(gallery)<100:
        raise ValueError(f'catalog and review are out of sync: {len(gallery)} vs {len(distinct)}')
    n=len(distinct)
    titles = [
      '<details class="signals-catalog" id="index-catalog">',
      f'<summary><span class="en">Browse all {n} Singularity Index charts</span><span class="zh" lang="zh-Hans">浏览 Singularity Index 全部 {n} 张图</span></summary>',
      '<p class="signals-intro"><span class="en">The directory links to the original interactive charts. Search by the original English chart title or either language’s topic names.</span><span class="zh" lang="zh-Hans">目录直达原站交互图。可搜英文原图名，或用中英文主题名筛选。</span> <a href="https://github.com/macrogrants/singularity-index">Catalog source ↗</a></p>',
      '<div class="signals-catalog-search" hidden><label for="index-catalog-search"><span class="en">Find a chart</span><span class="zh" lang="zh-Hans">查找图表</span></label><input id="index-catalog-search" type="search" autocomplete="off" maxlength="160"><span id="index-catalog-count" aria-live="polite"></span></div>',
      '<div class="signals-catalog-grid">',
    ]
    for en,rows in data.items():
        zh=categories[en]
        titles.append(f'<section class="signals-catalog-group" data-group="{html.escape(en+" "+zh,quote=True)}"><h3><span class="en">{html.escape(en)}</span><span class="zh" lang="zh-Hans">{html.escape(zh)}</span></h3><ul>')
        for name,period,slug in rows:
            titles.append(f'<li><a href="https://singularity-index.org/?chart={slug}">{html.escape(name)}</a></li>')
        titles.append('</ul></section>')
    titles += ['</div>','</details>']
    print(f'{n} links in {len(data)} categories; {len(review_rows)-n} additional reviewed metrics are not charts.')
    return '\n'.join(titles)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--readme')
    parser.add_argument('--review')
    args=parser.parse_args()
    catalog=generate(read(args.readme,readme_url),read(args.review,csv_url))
    index=root/'index.html'
    old=index.read_text(encoding='utf-8')
    start='<!-- signals-catalog:start -->\n'
    end='\n<!-- signals-catalog:end -->'
    if old.count(start)!=1 or old.count(end)!=1:
        raise ValueError('catalog delimiters missing or duplicated')
    before,rest=old.split(start)
    _,after=rest.split(end)
    index.write_text(before+start+catalog+end+after,encoding='utf-8')
