"""Measure the isolated fixture only. Run from the repo root, with the app already up."""
import concurrent.futures as cf
import hashlib
import http.client
import json
import statistics
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

phase = sys.argv[1]
out = Path(sys.argv[2]) / phase
out.mkdir(parents=True, exist_ok=False)


def sql(query):
    return subprocess.check_output(
        ['docker', 'exec', '-i', 'dh-cursor-local', 'psql', '-XqAt',
         '-U', 'postgres', '-d', 'book_bench', '-v', 'ON_ERROR_STOP=1'],
        input=query, text=True).strip()


def stats():
    return json.loads(sql("""SELECT coalesce(json_object_agg(queryid::text,
        json_build_array(query,calls,total_exec_time,shared_blks_hit,shared_blks_read)),'{}')
        FROM pg_stat_statements WHERE query LIKE 'select %from books b1_0 where %'"""))


def snapshot():
    return json.loads(sql("""SELECT json_build_object('version',version(),
        'table',pg_table_size('books'),'indexes',(SELECT json_object_agg(indexrelname,
        pg_relation_size(indexrelid)) FROM pg_stat_user_indexes WHERE relname='books'),
        'active',count(*) filter(where not is_deleted),'rows',count(*)) FROM books"""))


local = threading.local()


def get(path):
    if not hasattr(local, 'conn'):
        local.conn = http.client.HTTPConnection('127.0.0.1', 18762, timeout=10)
    c = local.conn
    start = time.perf_counter()
    c.request('GET', '/api/books?' + path,
              headers={'Deokhugam-Request-User-ID': '00000000-0000-0000-0000-000000000001'})
    res = c.getresponse()
    body = res.read()
    ms = (time.perf_counter()-start)*1000
    assert res.status == 200
    return ms, hashlib.sha256(body).hexdigest(), json.loads(body)

env = snapshot()
assert env['active'] == 90000 and env['rows'] == 100000
assert ('idx_books_live_reviews' in env['indexes']) == (phase != 'A')
(out/'environment.json').write_text(json.dumps(env, indent=2))
stamp = '2025-01-01T13:53:21Z'
for _ in range(20):
    get('orderBy=reviewCount&limit=50')

for cursor, workers in [(490, 1), (250, 1), (10, 1), (250, 4)]:
    name = f'{cursor}-{workers}.json'
    path = urllib.parse.urlencode(dict(limit=50, orderBy='reviewCount', direction='DESC',
                                      cursor=cursor, after=stamp))
    base = f"(review_count<{cursor} OR (review_count={cursor} AND created_at<'{stamp}'))"
    bound = f"review_count<={cursor} AND (review_count<>{cursor} OR created_at<'{stamp}')"
    order = ' ORDER BY review_count DESC,created_at DESC,id DESC'
    prefix = ' FROM books WHERE NOT is_deleted AND '
    reference = sql('SELECT id'+prefix+base+order+' LIMIT 50').splitlines()
    _, digest, page = get(path)
    assert [r['id'] for r in page['content']] == reference and page['totalElements'] == 90000
    if phase != 'A':
        assert digest == json.loads((out.parent/'A'/name).read_text())['digest']
    query = 'SELECT *'+prefix+(bound if phase == 'C' else base)+order+' LIMIT 51'
    plan = json.loads(sql('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '+query))[0]
    rounds = []
    with cf.ThreadPoolExecutor(workers) as pool:
        list(pool.map(get, [path]*max(10, workers*4)))
        for _ in range(2):
            before = stats()
            t = time.perf_counter()
            samples = list(pool.map(get, [path]*(50*workers)))
            seconds = time.perf_counter()-t
            after = stats()
            assert all(h == digest for _, h, _ in samples)
            diff = {}
            for k, (q, *vals) in after.items():
                delta = [x-y for x, y in zip(vals, before.get(k, ['', 0, 0, 0, 0])[1:])]
                if delta[0]:
                    assert delta[0] == len(samples)
                    key = 'count' if q.startswith('select count') else 'page'
                    assert key not in diff
                    diff[key] = dict(query=q, calls=delta[0], ms=delta[1],
                                     hit=delta[2], read=delta[3])
            assert set(diff) == {'count', 'page'}
            rounds.append(dict(ms=[x[0] for x in samples], seconds=seconds, db=diff))
    (out/name).write_text(json.dumps(dict(path=path, digest=digest, query=query,
                                         plan=plan, rounds=rounds), indent=2))
    print(phase, name, 'p95', statistics.quantiles(
        [x for r in rounds for x in r['ms']], n=100, method='inclusive')[94], flush=True)
