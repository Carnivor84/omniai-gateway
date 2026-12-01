import os
import sqlite3
import time
from contextlib import contextmanager

@contextmanager
def database():
    dsn=os.getenv("GATEWAY_DATABASE_URL")
    if dsn:
        import psycopg
        db=PostgresAdapter(psycopg.connect(dsn))
    else:
        db = sqlite3.connect(os.environ.get("GATEWAY_DB", "gateway.sqlite3"), timeout=10)
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, value BIGINT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS quota (period TEXT PRIMARY KEY, value BIGINT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS api_keys (digest TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE IF NOT EXISTS disabled_providers (id TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS user_usage (principal TEXT, day TEXT, model TEXT, metric TEXT, value BIGINT NOT NULL, PRIMARY KEY(principal,day,model,metric))")
            db.execute("CREATE TABLE IF NOT EXISTS budget_holds (id TEXT PRIMARY KEY, principal TEXT NOT NULL, day TEXT NOT NULL, amount BIGINT NOT NULL)")
            yield db
    finally:
        db.close()

def increment(name, amount=1):
    with database() as db:
        db.execute("INSERT INTO counters VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=counters.value+excluded.value",(name,amount))

def snapshot():
    with database() as db:
        return dict(db.execute("SELECT name,value FROM counters"))

def admit(principal="admin"):
    minute_limit = int(os.environ.get("GATEWAY_RPM","0"))
    day_limit = int(os.environ.get("GATEWAY_DAILY_REQUESTS","0"))
    now = int(time.time())
    periods = [("m:"+str(now//60),minute_limit),("d:"+str(now//86400),day_limit)]
    if principal != "admin":
        periods += [("u:"+principal+":"+str(now//60),int(os.getenv("GATEWAY_USER_RPM","0")))]
    if principal != "admin":
        periods += [("ud:"+principal+":"+str(now//86400),int(os.getenv("GATEWAY_USER_DAILY_REQUESTS","0")))]
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        for period, limit in periods:
            row = db.execute("SELECT value FROM quota WHERE period=?",(period,)).fetchone()
            if limit > 0 and row and row[0] >= limit:
                return False
        for period, _ in periods:
            db.execute("INSERT INTO quota VALUES (?,1) ON CONFLICT(period) DO UPDATE SET value=quota.value+1",(period,))
        db.execute("DELETE FROM quota WHERE period LIKE 'm:%' AND period != ?",("m:"+str(now//60),))
        db.execute("DELETE FROM quota WHERE period LIKE 'd:%' AND period != ?",("d:"+str(now//86400),))
        db.execute("DELETE FROM quota WHERE period LIKE 'u:%' AND period NOT LIKE ?",("%:"+str(now//60),))
        db.execute("DELETE FROM quota WHERE period LIKE 'ud:%' AND period NOT LIKE ?",("%:"+str(now//86400),))
        return True

def add_key(digest):
    with database() as db:
        db.execute("INSERT INTO api_keys VALUES (?)",(digest,))

def valid_key(digest):
    with database() as db:
        return db.execute("SELECT 1 FROM api_keys WHERE digest=?",(digest,)).fetchone() is not None

def list_keys():
    with database() as db:
        return [{"id":row[0]} for row in db.execute("SELECT digest FROM api_keys")]

def revoke_key(digest):
    with database() as db:
        db.execute("DELETE FROM api_keys WHERE digest=?",(digest,))

def disabled_providers():
    with database() as db:
        return {row[0] for row in db.execute("SELECT id FROM disabled_providers")}

def set_provider_enabled(pid, enabled):
    with database() as db:
        if enabled:
            db.execute("DELETE FROM disabled_providers WHERE id=?",(pid,))
        else:
            db.execute("INSERT OR IGNORE INTO disabled_providers VALUES (?)",(pid,))

def get_setting(name):
    with database() as db:
        row=db.execute("SELECT value FROM settings WHERE name=?",(name,)).fetchone()
        return row[0] if row else None

def set_setting(name,value):
    with database() as db:
        if value is None:
            db.execute("DELETE FROM settings WHERE name=?",(name,))
        else:
            db.execute("INSERT INTO settings VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(name,value))

def user_increment(principal,model,metric,value=1):
    day=time.strftime("%Y-%m-%d",time.gmtime())
    with database() as db:
        db.execute("INSERT INTO user_usage VALUES (?,?,?,?,?) ON CONFLICT(principal,day,model,metric) DO UPDATE SET value=user_usage.value+excluded.value",(principal,day,model,metric,value))

def user_usage(principal=None):
    with database() as db:
        sql="SELECT principal,day,model,metric,value FROM user_usage"
        rows=db.execute(sql+" WHERE principal=? ORDER BY day DESC",(principal,)) if principal is not None else db.execute(sql+" ORDER BY day DESC")
        return [dict(zip(("principal","day","model","metric","value"),row)) for row in rows]


def usage_page(principal=None,limit=100,offset=0):
    with database() as db:
        sql="SELECT principal,day,model,metric,value FROM user_usage"
        args=[]
        if principal is not None:
            sql+=" WHERE principal=?"
            args.append(principal)
        rows=db.execute(sql+" ORDER BY day DESC,principal,model,metric LIMIT ? OFFSET ?",(*args,limit,offset))
        return [dict(zip(("principal","day","model","metric","value"),row)) for row in rows]

def purge_usage(days):
    from datetime import date,timedelta,timezone,datetime
    cutoff=(datetime.now(timezone.utc).date()-timedelta(days=days)).isoformat()
    with database() as db:
        return db.execute("DELETE FROM user_usage WHERE day<?",(cutoff,)).rowcount

def daily_cost(principal):
    with database() as db:
        return db.execute("SELECT COALESCE(SUM(value),0) FROM user_usage WHERE principal=? AND day=? AND metric='estimated_cost_usd_nanos'",(principal,time.strftime("%Y-%m-%d",time.gmtime()))).fetchone()[0]

class PostgresAdapter:
    def __init__(self,conn):
        self.conn=conn
    def __enter__(self):
        return self
    def __exit__(self,kind,value,tb):
        if kind:
            self.conn.rollback()
        else:
            self.conn.commit()
    def close(self):
        self.conn.close()
    def execute(self,sql,args=()):
        if sql=="BEGIN IMMEDIATE":
            return self.conn.execute("SELECT pg_advisory_xact_lock(827341)")
        if sql.startswith("INSERT OR IGNORE"):
            sql=sql.replace("INSERT OR IGNORE","INSERT")+" ON CONFLICT DO NOTHING"
        return self.conn.execute(sql.replace("?","%s"),args)

def audit(actor,event,target=""):
    with database() as db:
        db.execute("CREATE TABLE IF NOT EXISTS audit_events (ts BIGINT, actor TEXT, event TEXT, target TEXT)")
        db.execute("INSERT INTO audit_events VALUES (?,?,?,?)",(int(time.time()),actor,event,target))

def audit_page(limit=100):
    with database() as db:
        db.execute("CREATE TABLE IF NOT EXISTS audit_events (ts BIGINT, actor TEXT, event TEXT, target TEXT)")
        return [dict(zip(("ts","actor","event","target"),row)) for row in db.execute("SELECT ts,actor,event,target FROM audit_events ORDER BY ts DESC LIMIT ?",(limit,))]

def reserve_budget(principal,amount,limit):
    import uuid
    if type(amount) is not int or type(limit) is not int or not 0<=amount<=limit<=2**63-1:
        return None
    day=time.strftime("%Y-%m-%d",time.gmtime())
    hold=uuid.uuid4().hex
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        spent=db.execute("SELECT COALESCE(SUM(value),0) FROM user_usage WHERE principal=? AND day=? AND metric='estimated_cost_usd_nanos'",(principal,day)).fetchone()[0]
        pending=db.execute("SELECT COALESCE(SUM(amount),0) FROM budget_holds WHERE principal=? AND day=?",(principal,day)).fetchone()[0]
        if spent+pending+amount>limit:
            return None
        db.execute("INSERT INTO budget_holds VALUES (?,?,?,?)",(hold,principal,day,amount))
    return hold

def release_budget(hold):
    with database() as db:
        db.execute("DELETE FROM budget_holds WHERE id=?",(hold,))

def settle_budget(hold,model,actual):
    if type(actual) is not int or not 0<=actual<=2**63-1:
        raise ValueError("Invalid actual cost")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT principal,day FROM budget_holds WHERE id=?",(hold,)).fetchone()
        if row is None:
            return False
        db.execute("INSERT INTO user_usage VALUES (?,?,?,?,?) ON CONFLICT(principal,day,model,metric) DO UPDATE SET value=user_usage.value+excluded.value",(row[0],row[1],model,"estimated_cost_usd_nanos",actual))
        db.execute("INSERT INTO counters VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=counters.value+excluded.value",("estimated_cost_usd_nanos",actual))
        db.execute("DELETE FROM budget_holds WHERE id=?",(hold,))
        return True
