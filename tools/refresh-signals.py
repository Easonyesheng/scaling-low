"""Refresh Scaling Low's measured series from Census and BLS. No model or API key."""
import csv
import datetime as dt
import io
import json
import math
import re
import sys
import urllib.request
from pathlib import Path

CENSUS = 'https://www.census.gov/construction/c30/xlsx/privsatime.xlsx'
BLS = 'https://api.bls.gov/publicAPI/v2/timeseries/data/'
START = 2014
OUTPUT = Path(__file__).resolve().parents[1] / 'signals.json'
SERIES = {
    'productivity': ('PRS85006093', 'OPHNFB'),
    'hiring': ('JTS000000000000000HIR', 'JTSHIR'),
}


def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(request, timeout=20) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError('oversized provider response')
    return data


def census_values():
    from openpyxl import load_workbook
    book = load_workbook(io.BytesIO(fetch(CENSUS)), read_only=True, data_only=True)
    sheet = book['Private SA']
    rows = sheet.values
    title, unit = next(rows)[0], next(rows)[0]
    if 'Seasonally Adjusted Annual Rate' not in title or 'Millions of dollars' not in unit:
        raise ValueError('Census units changed')
    next(rows)
    titles = next(rows)
    col = titles.index('Data center')
    result = {}
    for row in rows:
        if not isinstance(row[col], (int, float)):
            continue
        raw = row[0]
        if isinstance(raw, dt.datetime):
            month = raw
        else:
            if not isinstance(raw, str) or not re.fullmatch(r'[A-Z][a-z]{2}-[0-9]{2}[pr]?', raw):
                continue
            month = dt.datetime.strptime(raw[:6], '%b-%y')
        if month.year >= START:
            period = month.strftime('%Y-%m')
            if period in result:
                raise ValueError(f'duplicate Census period: {period}')
            result[period] = round(row[col] / 1000, 3)
    book.close()
    return result


def bls_values(key, last_year):
    code, fred = SERIES[key]
    result = {}
    # Year windows are under the unauthenticated BLS request limit.
    try:
        for start in range(START, last_year+1, 8):
            stop = min(start+7, last_year)
            payload = json.loads(fetch(f'{BLS}{code}?startyear={start}&endyear={stop}'))
            items = payload['Results']['series']
            if payload['status'] != 'REQUEST_SUCCEEDED' or len(items)!=1 or items[0]['seriesID']!=code:
                raise ValueError(f'BLS did not return {code}')
            for row in items[0]['data']:
                p = row['period']
                if key=='productivity' and re.fullmatch(r'Q0[1-4]',p):
                    mm = (int(p[-1])-1)*3+1
                elif key=='hiring' and re.fullmatch(r'M(0[1-9]|1[0-2])',p):
                    mm = int(p[-2:])
                else:
                    continue
                if row['value'] in {'-', '—', ''}:
                    continue
                label = f'{row["year"]}-{mm:02}'
                if label in result:
                    raise ValueError(f'duplicate BLS period: {label}')
                result[label] = float(row['value'])
        if len(result) < (40 if key=='productivity' else 120):
            raise ValueError(f'incomplete BLS data for {code}')
        return result
    except (OSError,ValueError,KeyError,IndexError) as error:
        print(f'{key}: BLS unavailable ({error}); trying FRED for the same series',file=sys.stderr)
        url = f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={fred}&cosd={START}-01-01'
        result = {}
        for row in csv.DictReader(io.StringIO(fetch(url).decode('utf-8-sig'))):
            d = row.get('observation_date', row.get('DATE',''))
            if row[fred] not in ('.','') and re.fullmatch(r'20[0-9]{2}-[0-9]{2}-01',d):
                result[d[:7]] = float(row[fred])
        return result


def main():
    check = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    end = check.strftime('%Y-%m')
    sources = {'construction': CENSUS, **{k:f'{BLS}{v[0]}' for k,v in SERIES.items()}}
    facts = {'construction':census_values(), **{k:bls_values(k,check.year) for k in SERIES}}
    prior = json.loads(OUTPUT.read_text(encoding='utf-8'))['series'] if OUTPUT.exists() else {}
    for key, series in facts.items():
        if len(series)<(40 if key=='productivity' else 120):
            raise ValueError(f'too few observations: {key}')
        if min(series)[:4]!='2014' or max(series)>end or any(not math.isfinite(v) or v<=0 for v in series.values()):
            raise ValueError(f'invalid provider data: {key}')
        if prior.get(key) and max(series)<prior[key][-1][0]:
            raise ValueError(f'upstream looks stale for {key}; kept current snapshot')
    result = {'schemaVersion':1,'asOf':check.isoformat(),'sources':sources,
              'series':{k:sorted(v.items()) for k,v in facts.items()}}
    tmp = OUTPUT.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    tmp.replace(OUTPUT)
    print({k:(len(v),min(v),max(v),v[max(v)]) for k,v in facts.items()})


if __name__=='__main__':
    main()
