# OmniAI Gateway

Self-hosted, experimental multi-provider AI API gateway. **Version 1.0.0-rc.12 — experimental, not production-ready.**

## What works

- OpenAI-compatible `/v1/chat/completions`, `/v1/models`, and native Responses passthrough for enabled upstreams.
- Anthropic Messages `/v1/messages` routing and opt-in OpenAI/Anthropic cross-protocol translation, including experimental SSE conversion.
- Gemini API adapter with text and inline media conversion, text responses and SSE output.
- Google Vertex AI Gemini endpoint routing (`protocol: vertex`) using a supplied OAuth bearer token. Token acquisition and automatic refresh are **not** included.
- API keys, model aliases, routing/fallback, per-provider timeouts, request quotas, usage accounting and estimated budgets.
- SQLite by default; optional PostgreSQL and Redis integrations; admin endpoints and dashboard.

## Quickstart

1. Copy `.env.example` to `.env`, set a strong `GATEWAY_API_KEY` and your provider credentials.
2. Start with `docker compose up --build -d`.
3. Check `http://127.0.0.1:8080/health`; configure providers via the authenticated admin API.
4. See [quickstart](docs/quickstart.md), [native providers](docs/native-providers.md), [protocols](docs/protocols.md), and [local providers](docs/local-providers.md).

Docker Compose binds to localhost by default; do not expose the admin interface publicly without an appropriate authentication, TLS, and network security setup.

## Provider configuration example

```json
[
  {
    "base_url": "https://generativelanguage.googleapis.com/v1beta",
    "model": "gemini-2.5-flash",
    "key_env": "GEMINI_API_KEY",
    "protocol": "gemini",
    "allow_translation": true
  }
]
```

Set `GEMINI_API_KEY` in `.env`. For Vertex AI, use `protocol: "vertex"`, a full Google Cloud publisher endpoint base URL ending in `/publishers/google`, and `key_env` pointing to an environment variable containing a valid Google OAuth access token. The token expires and must currently be refreshed externally.

For Bedrock, configure `protocol: "bedrock"`, `aws_region` (for example `eu-west-1`), `allow_translation: true`, the Bedrock model ID, an HTTPS regional Bedrock Runtime `base_url`, and a nonempty `key_env` field. Actual authentication uses the boto3 credential chain (environment variables, AWS profile, or IAM role), not a bearer API key. The configured base URL is validated but Bedrock requests are sent through boto3 using the configured region.

## Important limitations

- **AWS Bedrock Converse is wired to the OpenAI chat router** for non-streaming requests using boto3 and its AWS credential chain. Bedrock streaming, tool calling and live AWS account verification remain unsupported/unverified.
- No verified end-to-end deployment against a real Vertex AI project or Bedrock account.
- Some tool calling, audio/video/PDF translation, streaming combinations and response formats are unsupported; check [protocols](docs/protocols.md).
- Budgets are estimates, **not** hard caps; concurrent requests can exceed them. Fallback may incur multiple upstream charges. No fallback after streaming starts.
- Claude Code compatibility is not fully verified. Test your intended client and provider before relying on it.
- No production security or reliability guarantee.

## Development and release checks

Install `requirements-dev.txt` and run `python -m pytest -q`. GitHub Actions runs the test suite. See [release checklist](docs/release-checklist.md). Passing unit tests does not verify live provider integrations.

## License

[Apache License 2.0](LICENSE).
