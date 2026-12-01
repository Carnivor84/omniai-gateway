# Quickstart

Copy .env.example to .env and set a strong gateway key. Configure trusted upstreams with authorized credentials. Never commit secrets.

GATEWAY_PROVIDERS is an ordered JSON array. Each entry has base_url (including /v1), model, key_env, optional alias and protocol (openai or anthropic; default openai). Requests select an exact model or alias, or use auto. Fallback stays within the requested protocol.

Run docker compose up --build. Health: http://localhost:8080/health. Dashboard: http://localhost:8080/admin.

OpenAI clients use /v1/chat/completions and Bearer authentication. Anthropic clients use /v1/messages and x-api-key or Bearer authentication. Both support streaming passthrough. Native Anthropic upstreams require protocol=anthropic.

Cross-protocol translation is opt-in. Set allow_translation to true on a provider to allow plain-text non-streaming requests from the other protocol. Tools, images and unsupported fields are not translated. Statistics persist in a Docker volume. GATEWAY_RPM and GATEWAY_DAILY_REQUESTS set global fixed-window limits (0 disables each). Non-streaming token usage is counted when reported by upstreams. Fallback can incur extra costs. Docker binds to loopback by default.

Set GATEWAY_ROUTING to ordered, latency or cost. Cost uses a manually configured numeric cost_rank (lower is preferred), not actual billing. Latency uses observed response-header latency. Three consecutive transient failures open a process-local circuit for 30 seconds. Provider status is available at /admin/providers with gateway authentication.

Optional provider fields input_usd_per_million and output_usd_per_million configure estimated USD cost. Streaming usage is counted only if the upstream sends usage events; cached tokens, tool fees and other billing adjustments are not included. The dashboard displays estimates and observed provider status.

Administrators can edit provider configuration at /admin or through GET, PUT and DELETE /admin/config/providers. PUT replaces the full list and persists it in SQLite; DELETE restores environment defaults. Credentials remain environment variables. Only trusted administrators should have access: provider configuration can direct requests and credentials to arbitrary reachable upstreams.

Set responses=true on an OpenAI-compatible provider that implements POST /v1/responses. The gateway forwards native Responses payloads and streams; it does not translate Chat Completions into Responses or implement response retrieval. Codex compatibility remains unverified.

Set private=true only on operator-verified trusted upstreams. Send X-Gateway-Privacy: private to restrict a request to these providers, or set GATEWAY_PRIVATE_ONLY=1 to enforce this globally. No fallback to unmarked providers is allowed under this policy. This is a routing label, not a guarantee of upstream confidentiality. GATEWAY_USER_DAILY_REQUESTS sets a per-client-key UTC daily limit (0 disables).
