# Architecture

Reconciler Service is a standalone, modular entity-reconciliation service.
It is intentionally independent of DeepSeek Harness and of any particular
client application: it only speaks standard HTTP/JSON protocols.

## Goals and constraints

- **Interoperability** — expose the [W3C Reconciliation Service API
  v0.2](https://www.w3.org/community/reports/reconciliation/CG-FINAL-specs-0.2-20230410/)
  so existing clients (notably [OpenRefine](https://openrefine.org)) work
  unchanged.
- **Extensibility** — new providers, data sources and matching strategies can
  be added without touching the core service.
- **Lightweight** — in-memory by default, no external infrastructure
  (database/queue) required to run.
- **Reuse over reinvention** — built on FastAPI, Pydantic, httpx, rapidfuzz
  and the W3C protocol/schemas rather than bespoke machinery.

## Layered structure

```
┌─────────────────────────────────────────────────────────────┐
│  HTTP API layer (drecon/api)                            │
│  • W3C v0.2 endpoints  (/reconcile/{provider_id})           │
│  • Extended REST API  (/api/v1/...)   • OpenAPI docs        │
└───────────────────────────────┬─────────────────────────────┘
                                │  provider-agnostic
┌───────────────────────────────▼─────────────────────────────┐
│  Provider interface (drecon/providers/base.py)          │
│  unified operations: manifest/types/properties/reconcile/   │
│  lookup/search/extend/preview                               │
└───────────────┬───────────────────────────────┬─────────────┘
                │                               │
   ┌────────────▼────────────┐    ┌─────────────▼────────────────┐
   │  Federated provider     │    │  Native provider             │
   │  (W3C relay to external │    │  orchestrates:               │
   │   services, e.g. Wikidata)│   │  • data-source adapters      │
   └─────────────────────────┘    │  • matching strategies       │
                                  └───────────────┬──────────────┘
                                    ┌─────────────┴──────────────┐
                                    │  Data sources               │
                                    │  (CSV, TMDB, ...)           │
                                    │  Matching strategies        │
                                    │  (fuzzy_name, movie, ...)   │
                                    └────────────────────────────┘

Shared infrastructure: config, provider registry, TTL cache, data model.
```

The key invariant is that **the API layer only knows the `ReconciliationProvider`
interface**. Whether a request is satisfied by forwarding to Wikidata or by
matching a local CSV is invisible above the provider boundary.

## The two mechanisms

### Federated reconciliation

`FederatedProvider` is a *generic* client for any existing W3C-compatible
service. It:

1. fetches the remote manifest to learn `identifierSpace`, `schemaSpace`,
   `defaultTypes` and `batchSize`;
2. forwards reconciliation batches, suggest queries, previews and data
   extension requests to the remote endpoint;
3. maps the remote responses back into the shared internal data model.

Because the protocol is standardised, one implementation fronts *every*
conforming service (Wikidata, GND, Getty, ...) — there is no per-service code.

### Native reconciliation

`NativeProvider` matches queries against a data source using a matching
strategy:

1. **Candidate retrieval** — a `DataSource` adapter returns candidate
   entities (e.g. TMDB's search endpoint, or a fuzzy scan of a local CSV).
2. **Scoring** — a `MatchingStrategy` scores each candidate against the query
   (fuzzy name similarity, type agreement, property constraints) and produces
   ranked `Match` results with features and a boolean match decision.
3. **Enrichment** — the provider attaches provenance and the canonical URI.

Both mechanisms produce the same `Match`/`Candidate`/`Entity` objects, so the
API surface and client experience are identical.

## Data model

The internal model (`drecon/models.py`) mirrors the W3C concepts and adds
a few agent-facing fields:

| Model        | Purpose                                                    |
|--------------|------------------------------------------------------------|
| `Type`       | category of entities (`id`, `name`, optional `broader`)    |
| `Property`   | attribute type (`id`, `name`)                              |
| `Entity`     | a record: `id`, `name`, `description`, `type`, `properties`|
| `Candidate`  | W3C result: `id`, `name`, `score`, `match`, `features`     |
| `Match`      | rich result: `Candidate` + full `Entity`, `matched_fields`,|
|              | `source`, `source_uri`, `provenance`                       |
| `Manifest`   | W3C service manifest                                       |

Property values are strings, booleans, integers, floats or `EntityRef`
(references to other entities), matching the W3C value model. Scores are
normalised to `[0, 1]`.

## Extension points

| Extend this            | Implement / register                                   |
|------------------------|--------------------------------------------------------|
| New external service   | add a `federated` provider to the config (no code)     |
| New local/API data     | subclass `DataSource`, register in the factory         |
| New matching behaviour | subclass `MatchingStrategy`, `@register("name")` it    |
| New protocol version   | add a router + a `ReconciliationProvider` method       |

See [Extension guide](extension.md) for worked examples.

## Libraries and standards

- **FastAPI / Starlette / Pydantic** — HTTP, validation, OpenAPI.
- **httpx** — async HTTP for federated relays and the TMDB adapter.
- **rapidfuzz** — fast fuzzy string matching (token set/partial ratios).
- **W3C Reconciliation Service API v0.2** — protocol and published JSON
  schemas (bundled under `tests/schemas/` for conformance testing).
- **schema.org / IMDb / TMDB identifiers** — reused for semantic
  interoperability and provenance rather than inventing new ones.

## Design decisions and trade-offs

- **In-memory TTL cache** (with an LRU bound) rather than Redis: keeps the
  service dependency-free while still avoiding duplicate upstream calls.
  The cache is injected per-provider, so a Redis/file backend can be swapped
  in behind the same interface.
- **Async everywhere** (`async` endpoints + `httpx` + async adapters) so
  concurrent requests don't block on upstream I/O. Batch processing is
  supported via the W3C batch and the REST batch endpoints; a durable
  background-job queue is deliberately deferred to avoid premature complexity.
- **CSV source is in-memory** and intended for small-to-medium datasets; for
  large local datasets, subclass `DataSource` and add an index (SQLite/FTS) —
  the provider layer is unaffected.
- **Respect for external services**: timeouts, configurable auth headers,
  TMDB rate-limit throttling, and graceful degradation when a federated
  service is unreachable (it reports `502` only when actually queried).
