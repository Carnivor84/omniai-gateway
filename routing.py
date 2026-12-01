import os
import hashlib
import json
import distributed
import time
from dataclasses import dataclass

@dataclass
class State:
    failures: int = 0
    open_until: float = 0
    latency: float = 0
    successes: int = 0
    probe_status: int | None = None

states = {}
rotation = 0

def identity(p):
    return (p.get("protocol","openai"),p["base_url"],p["model"],p["key_env"])

def state(p):
    return states.setdefault(identity(p),State())

def shared_id(p):
    return hashlib.sha256(json.dumps(identity(p)).encode()).hexdigest()

def failure(p):
    distributed.failure(shared_id(p))
    s=state(p)
    s.failures+=1
    if s.failures>=3:
        s.open_until=time.monotonic()+30

def success(p, elapsed):
    distributed.success(shared_id(p))
    s=state(p)
    s.failures=0
    s.open_until=0
    s.latency=elapsed if not s.successes else .8*s.latency+.2*elapsed
    s.successes+=1

def order(providers):
    available=[p for p in providers if state(p).open_until<=time.monotonic() and not distributed.circuit_open(shared_id(p))]
    mode=os.getenv("GATEWAY_ROUTING","ordered")
    if mode=="latency":
        return sorted(available,key=lambda p:state(p).latency if state(p).successes else 0)
    if mode=="cost":
        return sorted(available,key=lambda p:float(p.get("cost_rank",float("inf"))))
    if mode=='round_robin' and available:
        global rotation
        shared=distributed.rotate([shared_id(p) for p in available])
        i=(rotation if shared is None else shared)%len(available)
        rotation+=1
        return available[i:]+available[:i]
    return available

def report(providers):
    return [{"model":p["model"],"protocol":p.get("protocol","openai"),"failures":state(p).failures,"circuit_open":state(p).open_until>time.monotonic(),"header_latency_ms":round(state(p).latency*1000),"probe_status":state(p).probe_status,"successes":state(p).successes} for p in providers]
