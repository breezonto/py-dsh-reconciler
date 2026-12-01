# Configuration

Configuration is a single JSON document. Its location is resolved, in order:

1. `--config PATH` (CLI) or `create_app(settings=...)`,
2. the `DRECON_CONFIG` environment variable,
3. `config.json` in the current working directory,
4. the bundled `drecon/data/default_config.json`.

Secrets can be supplied via environment variables so they are never committed:
a TMDB adapter reads `TMDB_API_KEY` when no `api_key` is present.

## Structure

```json
{
  "name": "Reconciliation Service",
  "version": "0.1.0",
  "documentation": "https://...",
  "cache": { "enabled": true, "ttl": 300, "maxsize": 1000 },
  "providers": [ ... ]
}
```

| Key | Meaning |
|-----|---------|
| `cache.enabled` | enable the in-memory TTL cache (default `true`) |
| `cache.ttl`     | entry lifetime in seconds |
| `cache.maxsize` | maximum number of cached entries (LRU) |

## Providers

### Federated provider

Fronts an existing W3C-compatible service.

```json
{
  "type": "federated",
  "id": "wikidata",
  "name": "Wikidata",
  "endpoint": "https://wikidata.reconci.link/en/api",
  "timeout": 20,
  "headers": { "Authorization": "Bearer <token>" }
}
```

| Key | Meaning |
|-----|---------|
| `endpoint` | base URL of the remote reconciliation service |
| `timeout`  | HTTP timeout in seconds |
| `headers`  | optional auth/extra headers sent to the remote service |
| `identifier_space` / `schema_space` | optional fallbacks if the remote manifest is unreachable |

The remote `name`, `identifierSpace`, `schemaSpace`, `defaultTypes` and
`batchSize` are learned from its manifest and take precedence.

### Native provider

Matches against a data source with a matching strategy.

```json
{
  "type": "native",
  "id": "movies",
  "name": "Movies (sample dataset)",
  "identifier_space": "https://www.imdb.com/title/",
  "schema_space": "https://schema.org/Movie",
  "view_template": "https://www.imdb.com/title/{{id}}/",
  "default_types": [{ "id": "https://schema.org/Movie", "name": "Movie" }],
  "matching": { "strategy": "movie", "threshold": 0.8 },
  "batch_size": 50,
  "candidate_pool_size": 100,
  "datasource": { "type": "csv", "path": "movies.csv", "...": "..." }
}
```

| Key | Meaning |
|-----|---------|
| `identifier_space` | namespace for entity ids (canonical URI = space + id) |
| `schema_space`    | URI identifying the entity type |
| `view_template`   | optional `{{id}}` template for entity pages |
| `matching.strategy` | registered matching strategy name (`fuzzy_name`, `movie`, …) |
| `matching.threshold` | minimum score (0..1) for `match: true` |
| `matching.params` | strategy-specific parameters (e.g. weights) |
| `batch_size` | max W3C batch size |
| `candidate_pool_size` | how many candidates to retrieve before re-ranking |

## Data sources

### CSV / TSV (`"type": "csv"`)

Loads a local delimiter-separated file into memory.

```json
{
  "type": "csv",
  "path": "movies.csv",
  "id_column": "id",
  "name_column": "title",
  "description_column": null,
  "delimiter": ",",
  "encoding": "utf-8",
  "type_id": "https://schema.org/Movie",
  "type_name": "Movie",
  "columns": {
    "year":     { "column": "year", "kind": "int" },
    "director": { "column": "directors", "kind": "list", "separator": ";" },
    "rating":   { "column": "rating", "kind": "float" }
  }
}
```

`columns` maps property id → source column. `kind` is one of `str`, `int`,
`float`, `bool`, or `list` (split by `separator`).

### TMDB (`"type": "tmdb"`)

Uses The Movie Database API for movie reconciliation.

```json
{
  "type": "tmdb",
  "api_key": null,
  "base_url": "https://api.themoviedb.org/3",
  "language": "en-US",
  "timeout": 15,
  "type_id": "https://schema.org/Movie",
  "type_name": "Movie"
}
```

Set `api_key` here or via the `TMDB_API_KEY` environment variable. The adapter
honours the `year` query property and applies a small inter-request throttle
to respect rate limits.

## Example: a custom config

```json
{
  "cache": { "enabled": true, "ttl": 120, "maxsize": 500 },
  "providers": [
    { "type": "federated", "id": "wikidata",
      "endpoint": "https://wikidata.reconci.link/en/api" },
    { "type": "native", "id": "movies", "name": "Movies",
      "identifier_space": "https://www.imdb.com/title/",
      "schema_space": "https://schema.org/Movie",
      "matching": { "strategy": "movie", "threshold": 0.8 },
      "datasource": { "type": "csv", "path": "movies.csv",
                      "id_column": "id", "name_column": "title",
                      "type_id": "https://schema.org/Movie", "type_name": "Movie",
                      "columns": { "year": { "column": "year", "kind": "int" } } } }
  ]
}
```

Relative data-source paths are resolved against the config file location, and
fall back to the packaged `data/` directory.
