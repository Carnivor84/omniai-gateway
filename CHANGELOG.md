# Changelog

## 1.0.0-rc.12
- Gemini and Vertex AI adapters; Vertex uses externally supplied OAuth tokens.
- AWS Bedrock Converse via boto3 credential chain, non-streaming OpenAI chat routing and offline tests.
- Automated Docker image build, container startup, health and authentication smoke checks.
- Known limitations: no live cloud validation, no Bedrock streaming, no automatic Vertex token refresh; client compatibility and security review remain incomplete.

## 1.0.0-rc.9
- Optional PostgreSQL and Redis, scoped roles, audit, provider config import/export, Prometheus and provisioned Grafana dashboard, offline SQLite migration utility.


## 1.0.0-rc.7
- Experimental bidirectional SSE text and function argument conversion.
## 1.0.0-rc.6
- Non-streaming function and image conversion.

## 1.0.0-rc.5
- Per-key usage by UTC day and model, usage API, text-block and stop-sequence conversion.
## 1.0.0-rc.4
- React dashboard and multi-stage Docker build.
## 1.0.0-rc.3
- Native Responses passthrough, private routing and daily client quotas.
## 1.0.0-rc.2
- Persistent provider configuration.
## 1.0.0-rc.1
- Security headers and Docker healthcheck.
## 0.9.0-dev and earlier
- Native protocol proxy, fallback, accounting, client keys and local provider configuration.

All release candidates require validation before stable release.
