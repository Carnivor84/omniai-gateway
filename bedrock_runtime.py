"""AWS Bedrock Converse integration, using the AWS credential provider chain.

AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY, AWS_PROFILE, IAM roles and session
credentials are handled by boto3/botocore. No credentials are logged.
"""
import asyncio
import boto3
from botocore.config import Config
from provider_adapters import bedrock_request, bedrock_response


def converse(model, region, body, timeout=60):
    if body.get("stream"):
        raise ValueError("Bedrock streaming is not supported")
    client = boto3.client(
        "bedrock-runtime",
        region_name=region,
        config=Config(connect_timeout=min(10, timeout), read_timeout=timeout, retries={"max_attempts": 1}),
    )
    payload = bedrock_request(body)
    result = client.converse(modelId=model, **payload)
    return bedrock_response(result, model)


async def aconverse(model, region, body, timeout=60):
    return await asyncio.to_thread(converse, model, region, body, timeout)
