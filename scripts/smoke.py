#!/usr/bin/env python3
"""Exercise real APIs; optionally verify Prometheus, Loki and Grafana."""
import argparse
import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from uuid import uuid4

def http(url, method='GET', body=None, headers=None, expected=200):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method,
        headers={'Content-Type': 'application/json', **(headers or {})})
    try:
        response = urllib.request.urlopen(req, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        payload = response.read().decode()
        assert response.status == expected, (url, response.status, payload[:200])
        try: result = json.loads(payload)
        except json.JSONDecodeError: result = payload
        return result, dict(response.headers)

def eventually(fn, timeout=180):
    deadline = time.monotonic()+timeout
    last = None
    while time.monotonic() < deadline:
        try:
            return fn()
        except (AssertionError, OSError, urllib.error.URLError, KeyError) as error:
            last = error
            time.sleep(3)
    raise RuntimeError(f'Timeout: {last}')

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--users', default='http://localhost:8001')
    p.add_argument('--nfts', default='http://localhost:8002')
    p.add_argument('--observability', action='store_true')
    p.add_argument('--output', default='evidence/smoke.json')
    a = p.parse_args()
    for url in (a.users, a.nfts):
        eventually(lambda: http(url+'/health'))
    rid = str(uuid4())
    headers = {'X-Request-ID': rid}
    user, h = http(a.users+'/api/v1/users','POST',
        {'email':f'{uuid4()}@example.org','display_name':'NFT Demo'},headers,201)
    assert h.get('X-Request-ID', h.get('x-request-id')) == rid
    http(a.users+'/api/v1/users','POST',
        {'email':user['email'],'display_name':'NFT Demo'},expected=409)
    nft, h = http(a.nfts+'/api/v1/nfts','POST',
        {'owner_id':user['id'],'title':'Observability demo',
         'metadata_uri':'https://example.org/nft.json'},headers,201)
    assert h.get('X-Request-ID', h.get('x-request-id')) == rid
    assert http(a.nfts+'/api/v1/nfts/'+nft['id'])[0] == nft
    http(a.nfts+'/api/v1/nfts','POST',
        {'owner_id':str(uuid4()),'title':'Unknown owner',
         'metadata_uri':'https://example.org/nft.json'},expected=422)
    http(a.users+'/api/v1/users/bad',expected=422)
    http(a.nfts+'/api/v1/nfts/'+str(uuid4()),expected=404)
    for url in (a.users,a.nfts):
        metrics, _ = http(url+'/metrics')
        assert 'nft_http_request_duration_seconds_bucket' in metrics
        assert 'nft_db_operation_duration_seconds_count' in metrics
        assert user['id'] not in metrics and nft['id'] not in metrics
    result = {'api':'passed','request_id':rid,'user_id':user['id'],
              'nft_id':nft['id'],'statuses':[201,409,422,404],
              'metrics':'passed','observability':'not_requested'}
    if a.observability:
        def targets():
            value = http('http://localhost:9090/api/v1/targets')[0]
            active = value['data']['activeTargets']
            jobs = {t['labels']['job']:t['health'] for t in active}
            assert all(jobs.get(j)=='up' for j in ('users','nfts','users-db','nfts-db'))
            return jobs
        result['prometheus_targets'] = eventually(targets)
        for query in ('pg_up','nft_outbox_pending'):
            def metric_query():
                values = http('http://localhost:9090/api/v1/query?'+
                    urllib.parse.urlencode({'query':query}))[0]['data']['result']
                assert values
                if query=='pg_up':
                    assert len(values)==2 and all(v['value'][1]=='1' for v in values)
                return values
            result[query] = eventually(metric_query)
        def logs(service, correlation=False):
            query = '{job="nft-store",service="'+service+'"}'
            if correlation:
                query += ' | json | request_id="'+rid+'"'
            data = http('http://localhost:3100/loki/api/v1/query_range?'+
                urllib.parse.urlencode({'query':query,'limit':20}))[0]
            assert data['data']['result'], (service,'no matching logs')
            return sum(len(x['values']) for x in data['data']['result'])
        result['loki_logs'] = {s:eventually(lambda s=s:logs(s,s in ('users','nfts')))
            for s in ('users','nfts','users-db','nfts-db')}
        eventually(lambda:http('http://localhost:3000/api/health'))
        password = os.getenv('GRAFANA_ADMIN_PASSWORD','nft_lab_admin')
        auth = base64.b64encode(('admin:'+password).encode()).decode()
        dashboard = http('http://localhost:3000/api/dashboards/uid/nft-store',
                         headers={'Authorization':'Basic '+auth})[0]
        assert len(dashboard['dashboard']['panels'])==10
        result['grafana_panels']=10
        result['observability']='passed'
    target = Path(a.output)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
