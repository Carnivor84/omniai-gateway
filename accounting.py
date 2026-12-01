import json
from decimal import Decimal, InvalidOperation
import storage

def record(usage, provider, principal=None):
    def count(metric,value):
        storage.increment(metric,value)
        if principal is not None:
            storage.user_increment(principal,provider['model'],metric,value)
    if not isinstance(usage,dict):
        return
    for name in ("prompt_tokens","completion_tokens","input_tokens","output_tokens"):
        n=usage.get(name)
        if type(n) is int and n>=0:
            count(name,n)
    for field, names in (("input_usd_per_million",("input_tokens","prompt_tokens")),("output_usd_per_million",("output_tokens","completion_tokens"))):
        n=next((usage[k] for k in names if type(usage.get(k)) is int and usage[k]>=0),0)
        try:
            price=Decimal(str(provider.get(field,0)))
            if price.is_finite() and 0<=price<=100000:
                count("estimated_cost_usd_nanos",int(price*n*1000))
        except (InvalidOperation,ValueError,OverflowError):
            pass

class SSEUsage:
    def __init__(self):
        self.buffer=b""
        self.usage={}
    def feed(self,chunk):
        self.buffer+=chunk
        while b"\n" in self.buffer:
            line,self.buffer=self.buffer.split(b"\n",1)
            if not line.startswith(b"data:"):
                continue
            try:
                event=json.loads(line[5:])
                if isinstance(event,dict):
                    for obj in (event,event.get("message",{}),event.get("response",{})):
                        if isinstance(obj,dict) and isinstance(obj.get("usage"),dict):
                            self.usage.update({k:v for k,v in obj["usage"].items() if v is not None})
            except (ValueError,UnicodeError):
                pass
        if len(self.buffer)>1048576:
            self.buffer=b""

def record_units(provider,principal,metric,units,price_field):
    if type(units) is not int or units<0:
        return
    storage.increment(metric,units)
    storage.user_increment(principal,provider["model"],metric,units)
    if price_field not in provider:
        storage.increment("unpriced_requests")
        storage.user_increment(principal,provider["model"],"unpriced_requests")
        return
    cost=int(Decimal(str(provider[price_field]))*units*1000000000)
    storage.increment("estimated_cost_usd_nanos",cost)
    storage.user_increment(principal,provider["model"],"estimated_cost_usd_nanos",cost)
