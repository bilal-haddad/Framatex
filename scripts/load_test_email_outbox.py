"""Recette de charge de l'outbox email, sans aucune connexion SMTP réelle.

La base doit être explicitement dédiée aux tests (nom contenant test/recette).
"""
from __future__ import annotations
import argparse
import json
import os
import smtplib
import statistics
import time
import uuid
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, func, select

from app.core import SessionLocal, engine, utcnow
from app.email_models import EmailDeliveryAttempt, OutgoingEmail
from app.email_service import create_message
from app.email_worker import claim_batch, process_one, run_once


def guard():
    name = engine.url.database or ""
    if not any(token in name.lower() for token in ("test", "recette")):
        raise SystemExit("Refus : la base doit contenir 'test' ou 'recette' dans son nom.")


def clear():
    with SessionLocal() as db:
        db.execute(delete(EmailDeliveryAttempt)); db.execute(delete(OutgoingEmail)); db.commit()


def insert(count, prefix, mode="simulation"):
    start = time.perf_counter()
    with SessionLocal() as db:
        for index in range(count):
            create_message(db, idempotency_key=f"load:{prefix}:{index}", to=[f"load-{index}@example.test"],
                cc=[], bcc=[], subject=f"Charge {prefix} {index}", text_body="Message fictif de recette.",
                status="pending", mode=mode)
        db.commit()
    return time.perf_counter() - start


def drain(workers):
    start = time.perf_counter(); total = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            counts = list(pool.map(run_once, [f"load-{workers}-{i}" for i in range(workers)]))
            total += sum(counts)
            if not any(counts): break
    return total, time.perf_counter() - start


class FakeSMTP:
    delay = 0.0
    failure = None
    def __init__(self, *_args, **_kwargs): pass
    def __enter__(self): return self
    def __exit__(self, *_args): return False
    def ehlo(self): return (250, b"ok")
    def starttls(self, context=None): return (220, b"ready")
    def login(self, *_args): return (235, b"ok")
    def send_message(self, *_args, **_kwargs):
        time.sleep(self.delay)
        if self.failure: raise smtplib.SMTPResponseException(self.failure, b"simulated")
        return {}


def fake_smtp_case(code=None, delay=0.0):
    clear(); prefix=uuid.uuid4().hex; insert(1,prefix,mode="real")
    os.environ.update(FRAMATEX_EMAIL_MODE="real", FRAMATEX_SMTP_HOST="fake.local", FRAMATEX_SMTP_PORT="587",
        FRAMATEX_SMTP_USER="fake@example.test", FRAMATEX_SMTP_PASSWORD="fake-local-only",
        FRAMATEX_EMAIL_FROM_ADDRESS="fake@example.test")
    FakeSMTP.delay=delay;FakeSMTP.failure=code
    original=smtplib.SMTP;smtplib.SMTP=FakeSMTP
    try:
        ids=claim_batch("fake-smtp");start=time.perf_counter();process_one(ids[0],"fake-smtp");elapsed=time.perf_counter()-start
        with SessionLocal() as db: status=db.get(OutgoingEmail,ids[0]).status
        return {"status":status,"seconds":round(elapsed,4),"network":"simulated"}
    finally:
        smtplib.SMTP=original;FakeSMTP.failure=None;FakeSMTP.delay=0;os.environ["FRAMATEX_EMAIL_MODE"]="simulation"


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--output",type=Path);args=parser.parse_args();guard()
    os.environ.update(FRAMATEX_EMAIL_MODE="simulation",FRAMATEX_EMAIL_WORKER_ENABLED="1",
                      FRAMATEX_EMAIL_BATCH_SIZE="50",FRAMATEX_EMAIL_MESSAGES_PER_MINUTE="10000",
                      FRAMATEX_EMAIL_DAILY_RECIPIENT_LIMIT="100000")
    report={"generated_at":utcnow().isoformat(),"database":engine.url.database,"smtp":"simulated only",
            "producers":[],"queue_matrix":[]}
    for producers in (10,25,50,100):
        clear();start=time.perf_counter()
        with ThreadPoolExecutor(max_workers=producers) as pool:
            durations=list(pool.map(lambda i:insert(1,f"producer-{producers}-{i}"),range(producers)))
        report["producers"].append({"concurrent":producers,"seconds":round(time.perf_counter()-start,4),
            "p50_insert_ms":round(statistics.median(durations)*1000,2)})
    clear();
    with SessionLocal() as db:
        for index in range(100):
            for _ in range(2):
                create_message(db,idempotency_key=f"event-100:{index}",to=[f"event-{index}@example.test"],cc=[],bcc=[],
                               subject="Événement idempotent",text_body="Test",status="pending")
        db.commit(); report["idempotency_100_events"]={"rows":db.scalar(select(func.count(OutgoingEmail.id)))}
    for size in (100,500,1000):
      for workers in (1,2,4):
        clear();enqueue=insert(size,f"queue-{size}-{workers}");processed,seconds=drain(workers)
        report["queue_matrix"].append({"size":size,"workers":workers,"enqueue_seconds":round(enqueue,4),
            "drain_seconds":round(seconds,4),"processed":processed,"throughput_per_second":round(processed/max(seconds,.0001),1)})
    report["slow_smtp"]=fake_smtp_case(delay=.05)
    report["temporary_failure"]=fake_smtp_case(code=451)
    clear();insert(1,"lease-expired")
    ids=claim_batch("crashed-worker")
    with SessionLocal() as db:
        row=db.get(OutgoingEmail,ids[0]);row.lease_expires_at=utcnow()-timedelta(seconds=1);db.commit()
    claim_batch("replacement-worker")
    with SessionLocal() as db: report["worker_restart"]={"expired_status":db.get(OutgoingEmail,ids[0]).status}
    clear();os.environ["FRAMATEX_EMAIL_DAILY_RECIPIENT_LIMIT"]="50"
    with SessionLocal() as db:
        for group,size in enumerate((20,20,10)):
            row=create_message(db,idempotency_key=f"quota:{group}",to=[f"quota-{group}-{i}@example.test" for i in range(size)],
                cc=[],bcc=[],subject="Quota",text_body="Test",status="pending",mode="real")
            row.status="accepted_smtp";row.accepted_at=utcnow()
        pending=create_message(db,idempotency_key="quota:pending",to=["later@example.test"],cc=[],bcc=[],
            subject="Après quota",text_body="Test",status="pending",mode="real");db.commit();pending_id=pending.id
    report["quota"]={"claimed_after_50_recipients":len(claim_batch("quota-worker")),"pending_id":pending_id}
    os.environ["FRAMATEX_EMAIL_DAILY_RECIPIENT_LIMIT"]="100000"
    text=json.dumps(report,ensure_ascii=False,indent=2);print(text)
    if args.output: args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(text,encoding="utf-8")


if __name__=="__main__": main()
