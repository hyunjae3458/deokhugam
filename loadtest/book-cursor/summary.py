"""Render comparable metrics from three phases, without a database."""
import json
import statistics
import sys
from pathlib import Path

root = Path(sys.argv[1])
print('|커서|동시 요청|구성|건수|HTTP 평균|p95|p99|RPS|목록 SQL 평균|집계 SQL 평균|필터 제외 행|')
print('|---:|---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|')
for case in ['490-1', '250-1', '10-1', '250-4']:
    cursor, workers = case.split('-')
    hashes = set()
    for phase in 'ABC':
        result = json.loads((root/phase/(case+'.json')).read_text())
        hashes.add(result['digest'])
        rounds = result['rounds']
        ms = [v for r in rounds for v in r['ms']]
        pct = statistics.quantiles(ms, n=100, method='inclusive')
        rps = len(ms)/sum(r['seconds'] for r in rounds)
        page, count = (sum(r['db'][k]['ms'] for r in rounds)/len(ms)
                       for k in ['page', 'count'])
        node = result['plan']['Plan']
        while 'Plans' in node:
            node = node['Plans'][0]
        removed = node.get('Rows Removed by Filter', 0)
        print(f'|{cursor}|{workers}|{phase}|{len(ms)}|{statistics.mean(ms):.2f}|'
              f'{pct[94]:.2f}|{pct[98]:.2f}|{rps:.2f}|{page:.2f}|{count:.2f}|{removed:,}|')
    assert len(hashes) == 1
