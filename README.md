# OmniAI Gateway

Experimental self-hosted AI gateway (0.3.0-dev).

## Features
- OpenAI-compatible chat and model listing.
- Native Anthropic Messages proxy to Anthropic-compatible upstreams.
- Streaming passthrough and ordered fallback before streaming begins.
- Model aliases and automatic selection within each protocol.
- API-key authentication and persistent SQLite request counters and global request quotas.
- Minimal browser dashboard at /admin.

## Quickstart
Copy .env.example to .env, configure a strong gateway key and authorized provider credentials, then run `docker compose up --build`. See [configuration](docs/quickstart.md).

## Limitations
No cross-protocol translation, streaming token accounting, pricing engine, per-user rate limiting, or full Claude Code compatibility verification. Fallback may transmit requests to multiple providers and incur duplicate charges. No fallback after streaming begins. Use trusted providers only. Not production-ready.

## Development
Install requirements-dev.txt and run python -m pytest -q.

Apache-2.0.
