# Release acceptance checklist

- [x] Pytest passed on the pre-release baseline (rerun on final commit).
- [x] Docker build, startup, health and authenticated API smoke checks passed on commit `2a30d1f`.
- [ ] Native OpenAI and Anthropic requests and streams tested with authorized upstreams.
- [ ] Claude Code and Codex compatibility tested with actual clients.
- [ ] Verify key revocation, quotas, provider controls and fallback.
- [ ] Review dependency vulnerabilities and deployment security.
- [ ] Resolve remaining scope: React UI, full provider editing, cross-protocol streaming and tools.
- [ ] Publish stable tag only after acceptance.

Deploy on loopback by default. For remote use configure TLS and network access controls. Provider URLs and credentials are trusted operator configuration. Fallback can disclose prompts to additional configured upstreams and incur charges. Never commit credentials.
