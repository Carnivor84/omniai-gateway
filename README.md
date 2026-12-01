# OmniAI Gateway

Experimental self-hosted AI gateway (1.0.0-rc.9).

## Features
- OpenAI-compatible chat and model listing.
- Native Anthropic Messages proxy to Anthropic-compatible upstreams.
- Streaming passthrough and ordered fallback before streaming begins.
- Model aliases and automatic selection within each protocol.
- API-key authentication and persistent SQLite request counters and global request quotas.
- React/TypeScript dashboard at /ui/ (Docker build); classic dashboard at /admin.

- Ordered, observed header-latency or configured cost-rank routing; process-local circuit breaker.
- Authenticated provider status at /admin/providers.

- Streaming usage accounting when upstream reports usage; estimated USD cost from configured token prices.

- Revocable client keys, hashed at rest, with per-key minute limits and admin-only management.

- Persistent enable/disable controls for preconfigured providers, available in the dashboard.

- Opt-in cross-protocol conversion for plain-text non-streaming requests.

- Local inference and external LiteLLM proxy configuration: [guide](docs/local-providers.md).

- Administrator-managed persistent provider configuration with environment-default reset.

- Native Responses API passthrough for explicitly enabled upstreams; private-only routing and per-key daily quotas.

- Per-key daily usage by model and expanded text-block and stop-sequence conversion.

## Quickstart
Copy .env.example to .env, configure a strong gateway key and authorized provider credentials, then run `docker compose up --build`. See [configuration](docs/quickstart.md).

## Limitations
No cross-protocol streaming; limited non-streaming function and image translation, exact billing reconciliation, or full Claude Code compatibility verification. Fallback may transmit requests to multiple providers and incur duplicate charges. No fallback after streaming begins. Use trusted providers only. Not production-ready.

## Release candidate
See [release checklist](docs/release-checklist.md). This is not a stable release.

## Development
Install requirements-dev.txt and run python -m pytest -q.

Apache-2.0.

Experimental cross-protocol SSE conversion supports text and incremental function arguments when allow_translation=true. Native streaming is unchanged. See docs/protocols.md for limitations.

RC8 adds per-key model policies, estimated daily budget gates, CSV export, manual retention, paginated accounting, round-robin routing and per-provider timeouts. Budget checks are not hard spending caps; concurrent and in-flight requests may exceed them.

Experimental PostgreSQL backend via GATEWAY_DATABASE_URL; SQLite remains default. Admin metrics and audit endpoints are available. See docs/enterprise.md.
