# API Reference

The service exposes two HTTP surfaces, both fully documented with OpenAPI at
`/docs` (Swagger UI) and `/openapi.json`.

- **W3C Reconciliation Service API v0.2** — for OpenRefine and other
  conforming clients, at `/reconcile/{provider_id}`.
- **Extended REST API** — JSON-first, agent-friendly, at `/api/v1`.

All endpoints enable CORS (mandatory for W3C v0.2).

## W3C Reconciliation Service API v0.2

Each provider is a standalone reconciliation endpoint at
`/reconcile/{provider_id}`. Point OpenRefine at
`http://HOST:8000/reconcile/{provider_id}` as a *Standard Service*.

### Service manifest

`GET /reconcile/{provider_id}`

Returns the service manifest (`versions`, `name`, `identifierSpace`,
`schemaSpace`, `defaultTypes`, `suggest`, `preview`, `extend`, `batchSize`,
…). Relative URLs are resolved against the request host.

```json
{
  "versions": ["0.2"],
  "name": "Movies (sample dataset)",
  "identifierSpace": "https://www.imdb.com/title/",
  "schemaSpace": "https://schema.org/Movie",
  "defaultTypes": [{"id": "https://schema.org/Movie", "name": "Movie"}]
}
```

### Reconciliation queries

`POST /reconcile/{provider_id}`

Accepts a batch of queries indexed by string id, either as OpenRefine's
`application/x-www-form-urlencoded` form (`queries=<json>`), as a JSON object
with a `queries` key, or as a raw JSON batch.

```bash
curl -s 'http://127.0.0.1:8000/reconcile/movies' \
  --data-urlencode 'queries={"q1":{"query":"Inception","limit":3}}'
```

```json
{
  "q1": {
    "result": [
      {
        "id": "tt1375666",
        "name": "Inception",
        "score": 1.0,
        "match": true,
        "type": [{"id": "https://schema.org/Movie", "name": "Movie"}],
        "features": [{"id": "title_similarity", "value": 1.0}]
      }
    ]
  }
}
```

A query may include `query`, `type`, `limit`, `properties`
(`[{"pid": "year", "v": 2010}]`) and `type_strict`. Batches larger than the
provider's `batchSize` receive `413`.

### Suggest services

- `GET|POST /reconcile/{provider_id}/suggest/entity?prefix=...&type=...&limit=...`
- `GET|POST /reconcile/{provider_id}/suggest/property?prefix=...`
- `GET|POST /reconcile/{provider_id}/suggest/type?prefix=...`

All return `{"result": [...]}`.

### Preview service

`GET /reconcile/{provider_id}/preview?id=<entity_id>` → HTML fragment.

### Data extension service

- `POST /reconcile/{provider_id}/extend/propose` — property proposal
  (`{"ids": [...], "type": ...}`).
- `POST /reconcile/{provider_id}` with an `extend` form field / JSON key
  (`{"ids": [...], "properties": [{"id": "year"}]}`) → `{"meta": [...], "rows": {...}}`.

## Extended REST API

### Service & discovery

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/`                      | Service info and provider index |
| `GET`  | `/api/v1/providers`      | List (discover) providers |
| `GET`  | `/api/v1/providers/{id}` | Provider detail (manifest + schema) |
| `GET`  | `/api/v1/providers/{id}/schema` | Types + properties |

### Schema inspection

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/api/v1/providers/{id}/types`      | List types |
| `GET`  | `/api/v1/providers/{id}/properties`  | List properties (`?type=...`) |

### Search, lookup, reconciliation, extension

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/api/v1/providers/{id}/search?query=...` | Entity search / autocomplete |
| `GET`  | `/api/v1/providers/{id}/lookup/{entity_id}` | Look up one entity |
| `POST` | `/api/v1/providers/{id}/reconcile` | Reconcile a single query → `[Match]` |
| `POST` | `/api/v1/providers/{id}/reconcile/batch` | Reconcile `{"queries": {...}}` |
| `POST` | `/api/v1/providers/{id}/extend` | Data extension `{"ids": [...], "properties": [...]}` |

The REST reconcile endpoints return **rich matches**: the W3C `candidate`
plus the full `entity`, `matched_fields`, `source_uri` and `provenance`:

```json
[
  {
    "candidate": {"id": "tt1375666", "name": "Inception", "score": 1.0, "match": true},
    "entity": {"id": "tt1375666", "name": "Inception", "properties": {"year": [2010]}},
    "matched_fields": {"title": "Inception", "year": [2010]},
    "source": "movies",
    "source_uri": "https://www.imdb.com/title/tt1375666",
    "provenance": {"provider": "movies", "mechanism": "native", "datasource": "movies", "strategy": "movie"}
  }
]
```

### Error handling

| Status | Meaning |
|--------|---------|
| `400`  | Malformed query / missing form field |
| `404`  | Unknown provider or entity |
| `413`  | Batch exceeds `batchSize` |
| `422`  | Body failed Pydantic validation (REST) |
| `502`  | Upstream (federated/data API) error or unavailable |

## Interacting from OpenRefine

1. Start the service (see [Deployment](deployment.md)).
2. In OpenRefine, add a *Standard Reconciliation Service* with URL
   `http://HOST:8000/reconcile/movies` (or `/reconcile/wikidata`).
3. Reconcile a column as usual; suggest/preview/extend are advertised via the
   manifest and work automatically.
