# Quickstart

Copy .env.example to .env and set a strong gateway key. Configure trusted upstreams with authorized credentials. Never commit secrets.

GATEWAY_PROVIDERS is an ordered JSON array. Each entry has base_url (including /v1), model, key_env, optional alias and protocol (openai or anthropic; default openai). Requests select an exact model or alias, or use auto. Fallback stays within the requested protocol.

Run docker compose up --build. Health: http://localhost:8080/health. Dashboard: http://localhost:8080/admin.

OpenAI clients use /v1/chat/completions and Bearer authentication. Anthropic clients use /v1/messages and x-api-key or Bearer authentication. Both support streaming passthrough. Native Anthropic upstreams require protocol=anthropic.

The gateway does not translate between protocols. Statistics reset on restart. Fallback can incur extra costs. Docker binds to loopback by default.
