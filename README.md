# Reconciler Service

A standalone, extensible **entity reconciliation service** built with Python
and [FastAPI](https://fastapi.tiangolo.com/). It exposes two complementary
reconciliation mechanisms behind a single provider interface:

- **Federated reconciliation** — routes requests to existing W3C-compatible
  services (e.g. [Wikidata](https://wikidata.reconci.link/en/api)) over the
  standard protocol. One generic implementation fronts *any* conforming
  service.
- **Native reconciliation** — matches against local datasets or external data
  APIs (e.g. [TMDB](https://www.themoviedb.org/)) using pluggable data-source
  adapters and matching strategies.

It is independent of DeepSeek Harness and of any particular client, and
interoperates with [OpenRefine](https://openrefine.org) out of the box via the
[W3C Reconciliation Service API v0.2](https://www.w3.org/community/reports/reconciliation/CG-FINAL-specs-0.2-20230410/).

## Features

- **Standard API** — W3C Reconciliation Service API v0.2 (`/reconcile/{provider_id}`),
  validated against the official JSON schemas.
- **Agent-friendly REST API** — provider discovery, schema inspection, entity
  search, single & batch reconciliation, entity lookup, and data extension,
  all with OpenAPI docs at `/docs`.
- **Provider management** — config-driven registration/discovery of federated
  and native providers.
- **Ranked, evidence-bearing results** — candidates with scores, match
  decisions, matching features, canonical ids and provenance; ambiguous,
  unmatched and failed requests are distinguished.
- **Semantic reuse** — schema.org types, IMDb/TMDB/Wikidata identifiers, and
  preserved source provenance.
- **Async, cached, resilient** — async endpoints, batch processing, TTL/LRU
  caching, timeouts, rate-limit throttling, and graceful degradation.

## Quick start

```bash
uv venv .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
drecon --host 127.0.0.1 --port 8000
```

Then:

- Open http://127.0.0.1:8000/docs for the interactive API.
- Register `http://127.0.0.1:8000/reconcile/movies` in OpenRefine.
- Try the agent workflow: `python examples/agent_workflow.py`.

### Examples

```bash
# W3C manifest
curl -s http://127.0.0.1:8000/reconcile/movies

# W3C reconciliation (OpenRefine-style form post)
curl -s http://127.0.0.1:8000/reconcile/movies \
  --data-urlencode 'queries={"q1":{"query":"Inception","limit":3}}'

# REST reconcile (rich results)
curl -s -X POST http://127.0.0.1:8000/api/v1/providers/movies/reconcile \
  -H 'Content-Type: application/json' \
  -d '{"query":"The Dark Knight","limit":3}'
```

## Included providers

The bundled default configuration (`src/drecon/data/default_config.json`)
registers:

| Provider       | Mechanism | Source                                    |
|----------------|-----------|-------------------------------------------|
| `wikidata`     | federated | Wikidata reconciliation endpoint           |
| `movies`       | native    | bundled sample movie dataset (IMDb ids)    |
| `tmdb-movies`  | native    | TMDB API (set `TMDB_API_KEY`)             |

## Project layout

```
src/drecon/
  api/          W3C v0.2 + REST routers
  providers/    provider interface, federated + native providers, registry
  datasources/  data-source adapters (CSV, TMDB)
  matching/     matching strategies (fuzzy_name, movie)
  cache.py      in-memory TTL/LRU cache
  config.py     configuration schema + loading
  models.py     shared data model
  app.py        FastAPI application factory
  cli.py        command-line entry point
tests/          unit, integration, protocol + schema conformance tests
docs/           architecture, API, configuration, deployment, extension
examples/       agent workflow script
```

## Documentation

- [Architecture](docs/architecture.md)
- [API reference](docs/api.md)
- [Configuration](docs/configuration.md)
- [Deployment](docs/deployment.md)
- [Extension guide](docs/extension.md)

## Testing

```bash
uv pip install -e ".[dev]"
pytest                       # 75 tests
pytest --cov=drecon      # with coverage
```

Tests are hermetic (no network/keys needed) and include conformance checks
against the [official W3C v0.2 JSON schemas](https://reconciliation-api.github.io/specs/0.2/).

## License

MIT. This project reuses the W3C Reconciliation Service API specification and
schemas, which are published under the W3C Community Final Specification
Agreement.
