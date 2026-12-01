"""Offline migration into an empty PostgreSQL database."""
import argparse
import os
import sqlite3
import storage

TABLES={"counters":2,"quota":2,"api_keys":1,"disabled_providers":1,"settings":2,"user_usage":5,"audit_events":4}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    if not os.getenv("GATEWAY_DATABASE_URL"):
        parser.error("GATEWAY_DATABASE_URL required")
    from pathlib import Path
    with sqlite3.connect(Path(args.source).resolve().as_uri()+"?mode=ro",uri=True) as src:
        src.execute("BEGIN")
        existing={r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        with storage.database() as dst:
            dst.execute("CREATE TABLE IF NOT EXISTS audit_events (ts BIGINT, actor TEXT, event TEXT, target TEXT)")
            for table in TABLES:
                if dst.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]:
                    raise RuntimeError("Destination must be empty: "+table)
            for table,n in TABLES.items():
                if table not in existing:
                    continue
                count=0
                for row in src.execute("SELECT * FROM "+table):
                    if args.apply:
                        dst.execute("INSERT INTO "+table+" VALUES ("+",".join(["?"]*n)+")",row)
                    count+=1
                print(table,count)
            if not args.apply:
                print("Dry run: no data copied. Use --apply during downtime.")

if __name__=="__main__":
    main()
