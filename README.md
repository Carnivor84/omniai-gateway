# OmniAI Gateway

A self-hosted experimental multi-provider AI gateway with ordered fallback for OpenAI-compatible chat endpoints.

## Status

Early development prototype (0.1.0-dev). Supports authenticated, non-streaming chat requests and fallback on transient upstream errors. Native Anthropic Messages API, streaming, dashboard and model-aware routing are planned, not implemented.

## Quickstart

1. Copy `.env.example` to `.env` and set your own gateway secret and authorized upstream credentials.
2. Run `docker compose up --build`.
3. Check `http://localhost:8080/health`.

See [the quickstart](docs/quickstart.md) for request details and limitations.

## Development

Install `requirements-dev.txt` and run `python -m pytest -q`.

## Security

Do not commit credentials. Use only trusted upstream endpoints. Fallback can transmit the same request to multiple providers and incur additional charges. Not production-ready.

## License

Apache-2.0.
