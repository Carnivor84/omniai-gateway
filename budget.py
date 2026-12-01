from decimal import Decimal, ROUND_CEILING

def nanos(price,units):
    p=Decimal(str(price))
    if not p.is_finite() or p<0 or type(units) is not int or units<0:
        raise ValueError("Invalid pricing")
    result=int((p*units*1000000000).to_integral_value(rounding=ROUND_CEILING))
    if result>2**63-1:
        raise ValueError("Cost overflow")
    return result

def estimate(provider,capability,body):
    if capability=="images":
        field,units="image_usd_per_unit",body.get("n",1)
    elif capability=="audio_speech":
        field,units="speech_usd_per_character",len(body["input"])
    elif capability=="audio_transcription":
        field,units="transcription_usd_per_request",1
    elif capability=="rerank":
        field,units="rerank_usd_per_request",1
    else:
        raise ValueError("No reliable cost bound")
    if type(units) is not int or units<=0 or field not in provider:
        raise ValueError("Missing pricing or invalid units")
    return nanos(provider[field],units)
