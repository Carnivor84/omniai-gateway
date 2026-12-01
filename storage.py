import os
import sqlite3
import time
from contextlib import contextmanager

@contextmanager
def database():
    db = sqlite3.connect(os.environ.get("GATEWAY_DB", "gateway.sqlite3"), timeout=10)
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS quota (period TEXT PRIMARY KEY, value INTEGER NOT NULL)")
            yield db
    finally:
        db.close()

def increment(name, amount=1):
    with database() as db:
        db.execute("INSERT INTO counters VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=value+excluded.value",(name,amount))

def snapshot():
    with database() as db:
        return dict(db.execute("SELECT name,value FROM counters"))

def admit():
    minute_limit = int(os.environ.get("GATEWAY_RPM","0"))
    day_limit = int(os.environ.get("GATEWAY_DAILY_REQUESTS","0"))
    now = int(time.time())
    periods = [("m:"+str(now//60),minute_limit),("d:"+str(now//86400),day_limit)]
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        for period, limit in periods:
            row = db.execute("SELECT value FROM quota WHERE period=?",(period,)).fetchone()
            if limit > 0 and row and row[0] >= limit:
                return False
        for period, _ in periods:
            db.execute("INSERT INTO quota VALUES (?,1) ON CONFLICT(period) DO UPDATE SET value=value+1",(period,))
        db.execute("DELETE FROM quota WHERE period NOT IN (?,?)",tuple(p[0] for p in periods))
        return True
