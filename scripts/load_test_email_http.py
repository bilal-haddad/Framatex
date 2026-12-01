"""Charge HTTP réelle de la rédaction email, sur Uvicorn et PostgreSQL jetables.

SMTP reste obligatoirement en simulation. Mesure les routes sans appeler une
fonction métier JavaScript ni envoyer de courrier réel.
"""
from __future__ import annotations
import argparse
import json
import os
import statistics
import sys
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from qa_platform_review import QA, platform_server  # noqa: E402

H={'X-Framatex-Request':'1'}


def percentile(values,p):
    ordered=sorted(values);return ordered[min(len(ordered)-1,max(0,int((len(ordered)-1)*p)))]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    os.environ.update(FRAMATEX_EMAIL_MODE='simulation',FRAMATEX_EMAIL_AUTOMATION_ENABLED='0',
                      FRAMATEX_EMAIL_WORKER_ENABLED='1',FRAMATEX_EMAIL_BATCH_SIZE='50')
    qa=QA();report={'smtp':'simulation only','runs':[]}
    with platform_server(qa) as server:
        runtime=json.loads((Path(server.tmp)/'runtime.json').read_text());process=psutil.Process(runtime['pid'])
        with httpx.Client(base_url=server.base,headers=H,timeout=60,trust_env=False,
                          limits=httpx.Limits(max_connections=120,max_keepalive_connections=120)) as client:
            login=client.post('/api/auth/login',json={'email':'recette@framatex.test','password':server.password})
            login.raise_for_status();process.cpu_percent(None)
            for users in (10,25,50,100):
                latencies=[];codes=[];start=time.perf_counter();rss_before=process.memory_info().rss
                def one(index):
                    payload={'to':[f'http-load-{users}-{index}@example.test'],'cc':[],'bcc':[],
                        'client_ids':[],'user_ids':[],'subject':f'Charge HTTP {users}-{index}',
                        'body':'Message fictif de charge HTTP.','signature':'','launch_id':None,'client_id':None,
                        'attachment_version_ids':[],'send':True}
                    begun=time.perf_counter()
                    try:
                        response=client.post('/api/email/messages',headers={'Idempotency-Key':f'http-load:{users}:{index}:{uuid.uuid4()}'},json=payload)
                        code=response.status_code
                    except httpx.HTTPError:
                        code=0
                    return 1000*(time.perf_counter()-begun),code
                with ThreadPoolExecutor(max_workers=users) as pool:
                    for latency,code in pool.map(one,range(users)):latencies.append(latency);codes.append(code)
                elapsed=time.perf_counter()-start;rss_after=process.memory_info().rss;cpu=process.cpu_percent(None)
                report['runs'].append({'users':users,'requests':users,'seconds':round(elapsed,4),
                    'throughput_rps':round(users/elapsed,2),'average_ms':round(statistics.mean(latencies),2),
                    'median_ms':round(statistics.median(latencies),2),'p95_ms':round(percentile(latencies,.95),2),
                    'p99_ms':round(percentile(latencies,.99),2),'errors':sum(code!=201 for code in codes),
                    'status_codes':dict(Counter(str(code) for code in codes)),
                    'cpu_percent_sample':cpu,'rss_before_mib':round(rss_before/1048576,2),
                    'rss_after_mib':round(rss_after/1048576,2)})
            # Le worker peut traiter en parallèle ; aucune ligne ne doit rester sans état.
            deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                live=client.get('/api/email/config').json()['counts']
                if not any(live.get(state,0) for state in ('pending','processing','retry','scheduled')):break
                time.sleep(.25)
            config=client.get('/api/email/config').json();report['final_counts']=config['counts']
            report['unfinished_messages']=sum(config['counts'].get(state,0) for state in ('pending','processing','retry','scheduled'))
            from app.core import engine
            from sqlalchemy import text
            with engine.connect() as connection:
                report['postgres_connections']=connection.execute(text(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()" )).scalar_one()
        report['server_cpu_count']=psutil.cpu_count();report['server_rss_mib']=round(process.memory_info().rss/1048576,2)
    report['generated_at']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime());args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if all(run['errors']==0 for run in report['runs']) else 1


if __name__=='__main__':raise SystemExit(main())
