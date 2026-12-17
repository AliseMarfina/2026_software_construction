#!/usr/bin/env python3
"""Local overload and OFF failure checks; no traffic to the public OFF service."""
import concurrent.futures as cf
import json, math, os, socket, subprocess, threading, time, uuid
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse, quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2] if Path(__file__).parent.name == 'quality' else Path(os.environ['PROJECT_ROOT'])
OUT = ROOT / 'tests/quality/results'
BASE = 'http://127.0.0.1:18082'
MODE = 'ok'
CALLS = 0
LOCK = threading.Lock()
class Stub(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        global CALLS
        with LOCK: CALLS += 1
        mode = MODE
        query = parse_qs(urlparse(self.path).query).get('q', [''])[0]
        if mode == 'slow': time.sleep(1)
        status = 503 if mode == 'error' else 200
        hits = [{'code': 'quality-' + query + '-' + str(i), 'product_name': query + ' ' + str(i),
                 'nutriments': {'energy-kcal_100g': 100, 'proteins_100g': 10, 'fat_100g': 4, 'carbohydrates_100g': 6}} for i in range(5)]
        raw = json.dumps({'hits': hits}).encode()
        try:
            self.send_response(status); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError): pass

def api(path, body=None, token=None, timeout=5):
    headers = {'Content-Type': 'application/json'}
    if token: headers['Authorization'] = 'Bearer ' + token
    req = Request(BASE + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    start = time.monotonic()
    try:
        try: response = urlopen(req, timeout=timeout)
        except HTTPError as e: response = e
        with response: status, raw = response.code, response.read()
        return {'status': status, 'timeout': False, 'ms': (time.monotonic()-start)*1000,
                'body': json.loads(raw) if raw else None}
    except (TimeoutError, OSError) as e:
        return {'status': 0, 'timeout': isinstance(e, (TimeoutError, socket.timeout)) or 'timed out' in str(e),
                'ms': (time.monotonic()-start)*1000, 'error': str(e)}

def check(result, status=200):
    assert result['status'] == status, result
    return result['body']

def metrics(rows):
    lat = sorted(r['ms'] for r in rows)
    n = len(rows); errors = sum(r['status'] != 200 for r in rows)
    return {'requests': n, 'errors': errors, 'error_rate_percent': round(errors*100/n,2) if n else None,
            'timeouts': sum(r['timeout'] for r in rows),
            'timeout_rate_percent': round(sum(r['timeout'] for r in rows)*100/n,2) if n else None,
            'p95_ms': round(lat[math.ceil(n*.95)-1],2) if n else None,
            'p99_ms': round(lat[math.ceil(n*.99)-1],2) if n else None,
            'max_ms': round(max(lat),2) if n else None,
            'statuses': dict(Counter(str(r['status']) for r in rows))}

def main():
    global MODE
    OUT.mkdir(parents=True, exist_ok=True)
    for port in (18082,18090,55435):
        with socket.socket() as s:
            assert s.connect_ex(('127.0.0.1', port)) != 0, f'Port {port} occupied'
    compose_file = OUT / 'compose.generated.json'
    compose_file.write_text(json.dumps({'services': {'db': {'image': 'postgres:17',
        'environment': {'POSTGRES_DB': 'quality', 'POSTGRES_USER': 'postgres','POSTGRES_PASSWORD': 'quality-local-only'},
        'ports':['127.0.0.1:55435:5432'], 'tmpfs':['/var/lib/postgresql/data'],
        'volumes':[str(ROOT/'database/schema.sql')+':/docker-entrypoint-initdb.d/01.sql:ro'],
        'healthcheck':{'test':['CMD-SHELL','pg_isready -U postgres -d quality'],'interval':'2s','timeout':'2s','retries':30}}}}))
    compose = ['docker','compose','-p','kpo-quality','-f',str(compose_file)]
    server = ThreadingHTTPServer(('127.0.0.1',18090), Stub)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    backend = None
    result = {'started_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
              'commit': subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
              'environment':'local; backend and generator on same machine; isolated PostgreSQL tmpfs',
              'off':'local stub; timeout 300ms; rate limit raised to 10000/min to isolate failure behavior',
              'checks':[],'overload':[]}
    log_path = OUT/'backend.log'
    try:
        subprocess.run(['bash','mvnw','-q','-Dmaven.test.skip=true','package'],cwd=ROOT/'backend',check=True)
        subprocess.run(compose+['up','-d','--wait'],check=True)
        with log_path.open('w') as log:
            env = dict(os.environ, DB_URL='jdbc:postgresql://127.0.0.1:55435/quality',DB_PASSWORD='quality-local-only',SERVER_PORT='18082',
                       APP_OFF_BASE_URL='http://127.0.0.1:18090',APP_OFF_TIMEOUT='300ms',APP_OFF_MAX_SEARCHES_PER_MINUTE='10000')
            backend = subprocess.Popen(['java','-jar',str(ROOT/'backend/target/backend-0.0.1-SNAPSHOT.jar')],env=env,stdout=log,stderr=subprocess.STDOUT)
            for _ in range(120):
                if backend.poll() is not None: raise RuntimeError(log_path.read_text()[-3000:])
                if api('/api/diary/day?date=2026-01-01')['status']==401: break
                time.sleep(1)
            else: raise RuntimeError('Backend not ready')
            credentials={'email':uuid.uuid4().hex+'@example.test','password':'Quality-test-password'}
            check(api('/api/auth/register',credentials),201)
            token=check(api('/api/auth/login',credentials))['accessToken']
            search=lambda q: api('/api/products/search?q='+quote(q),token=token)
            warm=check(search('qualitywarm')); assert len(warm)==5
            before=CALLS; MODE='error'
            with cf.ThreadPoolExecutor(max_workers=10) as pool: rows=list(pool.map(lambda _:search('qualitywarm'),range(100)))
            assert all(r['status']==200 and len(r['body'])==5 for r in rows)
            assert CALLS==before
            result['checks'].append({'name':'persisted_products_under_load','metrics':metrics(rows),'external_calls':CALLS-before,'passed':True})
            check(api('/api/products/custom',{'name':'qualitypartial','kcalPer100g':100,'proteinPer100g':10,'fatPer100g':4,'carbsPer100g':6},token),201)
            partial=search('qualitypartial'); assert len(check(partial))==1
            empty=search('qualitymissing'); check(empty,503)
            MODE='slow'
            slow=search('qualityslow'); check(slow,503)
            assert slow['ms']<2000, slow
            MODE='ok'
            recovered=search('qualityrecovered'); assert len(check(recovered))==5
            for name,r in [('partial_local_fallback',partial),('empty_local_503',empty),('upstream_timeout_503',slow),('upstream_recovery',recovered)]:
                result['checks'].append({'name':name,'status':r['status'],'duration_ms':round(r['ms'],2),'passed':True})
            text=log_path.read_text()
            assert 'Open Food Facts недоступен' in text
            result['checks'].append({'name':'failure_logged','passed':True,'warning_count':text.count('Open Food Facts недоступен')})
            check(api('/api/diary/day?date=2026-01-01',token=token))
            result['checks'].append({'name':'diary_available_after_upstream_failure','passed':True})
            # Open-loop arrivals; bounded generator. Each iteration is one real login request.
            for rate in (5,20,60,200,600):
                duration=10; capacity=128; gate=threading.BoundedSemaphore(capacity); futures=[]; dropped=0
                def send():
                    try: return api('/api/auth/login',credentials,timeout=2)
                    finally: gate.release()
                started=time.monotonic()
                with cf.ThreadPoolExecutor(max_workers=capacity) as pool:
                    for i in range(rate*duration):
                        target=started+i/rate; time.sleep(max(0,target-time.monotonic()))
                        if gate.acquire(blocking=False): futures.append(pool.submit(send))
                        else: dropped+=1
                    rows=[f.result() for f in futures]
                stage={'arrival_rate_rps':rate,'scheduled_iterations':rate*duration,'dropped_iterations':dropped,
                       'duration_seconds':round(time.monotonic()-started,2),'client_timeout_seconds':2,'max_in_flight':capacity,**metrics(rows)}
                result['overload'].append(stage); print(json.dumps(stage),flush=True)
                (OUT/'latest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
                time.sleep(10) # let timed-out server work finish before next stage
            result['status']='passed'
    finally:
        if backend is not None:
            backend.terminate()
            try: backend.wait(timeout=15)
            except subprocess.TimeoutExpired: backend.kill(); backend.wait()
        server.shutdown(); server.server_close()
        subprocess.run(compose+['down'],check=False)
        result['finished_at']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
        (OUT/'latest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
