# Enterprise deployment (experimental)

Set POSTGRES_PASSWORD (URL-safe), GRAFANA_PASSWORD and GATEWAY_API_KEY in .env. Create deploy/metrics-token locally with restricted permissions and initially leave it empty. Start gateway, postgres and redis using docker compose -f compose.enterprise.yaml up -d --build gateway. In the admin UI generate a key, assign role metrics, and save the raw key in deploy/metrics-token. Never commit this file. Start the remaining services using docker compose -f compose.enterprise.yaml up -d. Prometheus uses the scoped metrics key. Grafana provisions a datasource and dashboard automatically. Ports bind to localhost.

Redis provides optional shared cache and routing counters; the stack limits Redis memory to 256 MB with noeviction to avoid evicting routing and generation keys. Redis outages may degrade routing to local state. Configuration invalidation requires Redis availability. Multi-instance correctness is not validated.

For offline SQLite migration, stop writers, back up both databases, install requirements, set GATEWAY_DATABASE_URL to an empty PostgreSQL database and run python migrate_sqlite.py /path/to/gateway.sqlite3. Review counts, then repeat with --apply. Destination must be empty. Dry run may initialize schema. Do not expose databases publicly. No migration or integration tests have been executed.
