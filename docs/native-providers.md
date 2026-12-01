# Native providers (RC11)

## Azure OpenAI deployment API

Set base_url to the HTTPS resource origin, model to the deployment name, protocol to openai, key_env to the environment variable holding the Azure key, and azure_api_version to the API version supported by the deployment. The gateway constructs /openai/deployments/{deployment}/chat/completions?api-version=... and uses api-key authentication. This adapter currently supports chat only, not Azure specialized endpoints or Responses. Azure v1 OpenAI-compatible endpoints can instead use the ordinary OpenAI configuration when compatible.

## Gemini

Set protocol to gemini, allow_translation to true, base_url to https://generativelanguage.googleapis.com/v1beta, model to the bare model identifier, and key_env to the API key variable. Non-streaming OpenAI chat requests with supported inline media are translated. No remote media fetching or transcoding is performed.

Neither integration has been validated against a live provider. Discovery and health probes are not yet adapter-specific.
