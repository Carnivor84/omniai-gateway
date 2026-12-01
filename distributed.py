import os
import json
import logging
import hashlib

def client():
    url=os.getenv("GATEWAY_REDIS_URL")
    if not url:
        return None
    import redis
    return redis.Redis.from_url(url,socket_timeout=1,socket_connect_timeout=1,decode_responses=True)

def get(key):
    try:
        r=client()
        if r:
            with r:
                raw=r.get("omniai:cache:"+key)
                return json.loads(raw) if raw else None
    except Exception:
        logging.getLogger("omniai").warning("redis_cache_read_failed")
    return None

def put(key,value,ttl):
    try:
        r=client()
        if r:
            with r:
                r.set("omniai:cache:"+key,json.dumps(value),ex=ttl)
    except Exception:
        logging.getLogger("omniai").warning("redis_cache_write_failed")

def generation():
    try:
        r=client()
        if r:
            with r:
                return r.get("omniai:cache_generation") or "0"
    except Exception:
        return None
    return "local"

def invalidate():
    r=client()
    if r:
        with r:
            r.incr("omniai:cache_generation")

def rotate(group):
    try:
        r=client()
        if r:
            with r:
                key="omniai:rotation:"+hashlib.sha256(json.dumps(group).encode()).hexdigest()
                with r.pipeline(transaction=True) as pipe:
                    pipe.incr(key)
                    pipe.expire(key,86400)
                    return pipe.execute()[0]-1
    except Exception:
        pass
    return None

def circuit_open(identity):
    try:
        r=client()
        if r:
            with r:
                return bool(r.exists("omniai:open:"+identity))
    except Exception:
        pass
    return False

def failure(identity):
    try:
        r=client()
        if r:
            with r:
                key="omniai:fail:"+identity
                with r.pipeline(transaction=True) as pipe:
                    pipe.incr(key)
                    pipe.expire(key,30)
                    count=pipe.execute()[0]
                if count>=3:
                    r.set("omniai:open:"+identity,"1",ex=30)
    except Exception:
        pass

def success(identity):
    try:
        r=client()
        if r:
            with r:
                r.delete("omniai:fail:"+identity,"omniai:open:"+identity)
    except Exception:
        pass
