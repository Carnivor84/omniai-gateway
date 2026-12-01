# Local inference and LiteLLM

OmniAI can use an existing LiteLLM proxy, Ollama, llama.cpp server or vLLM as an OpenAI-compatible upstream. No LiteLLM Python dependency is required.

Example GATEWAY_PROVIDERS entries (choose the actual model identifiers exposed by your servers):

```json
[
  {"base_url":"http://host.docker.internal:4000/v1","model":"my-litellm-alias","key_env":"LITELLM_API_KEY","alias":"litellm"},
  {"base_url":"http://host.docker.internal:11434/v1","model":"my-ollama-model","key_env":"LOCAL_API_KEY","alias":"local"}
]
```

Set LITELLM_API_KEY to the authorized proxy credential. Leave LOCAL_API_KEY empty only for a trusted local server that does not require authentication. Docker Desktop provides host.docker.internal; on Linux configure host-gateway explicitly or use a shared Docker network and service name. The upstream must listen on an interface reachable from the container.

Use the gateway at http://localhost:8080/v1 with a gateway client key. Model auto can fall back to any eligible configured provider; for confidential requests use an explicit alias with only trusted local upstreams. Do not expose unauthenticated inference servers publicly.

These are configuration examples, not certified end-to-end integrations.
