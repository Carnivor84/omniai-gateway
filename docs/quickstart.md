# Quickstart

Copy `.env.example` to `.env`, set a unique gateway key and configure authorized upstream API credentials. Never commit `.env`.

Run `docker compose up --build` and check `http://localhost:8080/health`.

Send a POST to `/v1/chat/completions` with `Authorization: Bearer YOUR_GATEWAY_KEY` and JSON containing `messages`, `model`, and `stream: false`. The gateway currently overrides the requested model with each configured provider's model and tries providers in order on transient failures. Requests may incur charges on multiple providers. Configure only trusted upstream URLs and providers authorized to receive your data.

This is a development prototype: no streaming, native Anthropic endpoint, usage accounting or production security audit yet. Docker binds to loopback by default.
